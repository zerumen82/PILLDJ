"""Motor local en otro proceso: Qt nunca comparte su intérprete con el DSP."""

import logging
import multiprocessing
import threading
import time
from collections import deque
from types import SimpleNamespace

import numpy as np

from utils.config import get_config

from .engine import AudioEngine
from .remote_protocol import ObjectChannel
from .remote_state import (
    apply_input,
    apply_snapshot,
    controls_signature,
    deck_controls,
    deck_snapshot,
    initialize_input,
)

logger = logging.getLogger(__name__)


def _drain(queue):
    return tuple(queue.popleft() for _ in range(len(queue)))


class _InputQueue(deque):
    """Solo cliente/UI. El callback del hijo usa sus deques normales sin locks."""

    def __init__(self, items, wake):
        super().__init__(items)
        self.wake = wake
        self.first_posted_at = None

    def append(self, item):
        if not self:
            self.first_posted_at = time.perf_counter()
        super().append(item)
        self.wake.set()

    def popleft(self):
        value = super().popleft()
        if not self:
            self.first_posted_at = None
        return value


def _worker(connection, arguments, settings):
    """El hilo principal del hijo hace IPC; PortAudio solo consume deques locales."""
    channel, engine = ObjectChannel(), None
    try:
        engine = AudioEngine(**arguments)
        initial = channel.unpack(connection.recv())
        initialize_input(engine, initial)
        opened = engine.start()
        diagnostics = engine.diagnostics()
        connection.send(channel.pack({"ready": opened, "error": engine.last_error}))
        if not opened:
            return
        published = measured = 0.0
        while True:
            if not connection.poll(settings["response_timeout_seconds"]):
                parent = multiprocessing.parent_process()
                if parent is not None and not parent.is_alive():
                    break
                continue  # Una UI ocupada no debe interrumpir la reproducción.
            packet = channel.unpack(connection.recv())
            if packet.get("control_sent_at") is not None:
                engine._pending_controls.append(
                    (packet["control_requested_at"], packet["control_sent_at"])
                )
            apply_input(engine, packet)
            stopping = packet.get("stop", False)
            if stopping:
                engine.stop()
                engine.deck_a._apply_commands()
                engine.deck_b._apply_commands()
            now = time.perf_counter()
            response = {"revision": packet["revision"]}
            if (
                now - measured >= get_config()["audio"]["diagnostic_refresh_ms"] / 1000
                or stopping
            ):
                diagnostics = engine.diagnostics()
                measured = now
            if now - published >= settings["state_publish_ms"] / 1000 or stopping:
                error = engine.poll_diagnostics()
                response.update(
                    running=engine._running,
                    error=error,
                    decks={
                        "A": deck_snapshot(engine.deck_a),
                        "B": deck_snapshot(engine.deck_b),
                    },
                    callbacks=engine.callback_count,
                    underflows=engine.underflows,
                    output=engine.get_last_output(),
                    diagnostics=diagnostics,
                    output_channels=engine.output_channels,
                    last_sync=engine.last_sync,
                    device=engine._device,
                )
                published = now
            connection.send(channel.pack(response))
            channel.collect()
            if stopping or not engine._running:
                break
    except (EOFError, BrokenPipeError):
        pass  # El cierre del pipe nunca deja un stream huérfano.
    except Exception as exc:
        logger.exception("Error del proceso de audio")
        try:
            connection.send(channel.pack({"error": str(exc), "running": False}))
        except (OSError, EOFError):
            pass
    finally:
        try:
            if engine is not None:
                engine.stop()
        finally:
            connection.close()
            channel.close()


class ProcessAudioEngine(AudioEngine):
    """Misma API de controles; posición/medidas vienen del motor propietario."""

    def __init__(self, sample_rate=None, block_size=None, channels=None):
        super().__init__(sample_rate, block_size, channels)
        self._remote_settings = get_config()["audio"]["process"]
        self._process = self._bridge = self._connection = self._channel = None
        self._bridge_stop = threading.Event()
        self._bridge_wake = threading.Event()
        for deck in (self.deck_a, self.deck_b):
            deck._commands = _InputQueue(deck._commands, self._bridge_wake)
            deck.sampler._commands = _InputQueue(
                deck.sampler._commands, self._bridge_wake
            )
        self._sync_requests = _InputQueue(self._sync_requests, self._bridge_wake)
        self._last_controls = {}
        self._last_mixer = None
        self._revision = 0
        self._remote_diagnostics = None
        self.worker_pid = self.last_worker_exitcode = None
        self._bridge_intervals = deque(
            maxlen=get_config()["audio"]["diagnostic_blocks"]
        )

    def _take_input(self, initial=False):
        captured_at = time.perf_counter()
        controls, commands, samples = {}, {}, {}
        queues = (
            self._sync_requests,
            self.deck_a._commands,
            self.deck_b._commands,
            self.deck_a.sampler._commands,
            self.deck_b.sampler._commands,
        )
        posted = [
            queue.first_posted_at
            for queue in queues
            if queue.first_posted_at is not None
        ]
        for name, deck in (("A", self.deck_a), ("B", self.deck_b)):
            state = deck_controls(deck)
            signature = controls_signature(state)
            if initial or signature != self._last_controls.get(name):
                previous = self._last_controls.get(name)
                state["pitch_changed"] = (
                    initial or previous is None or signature[3] != previous[3]
                )
                controls[name] = state
                self._last_controls[name] = signature
            pending = list(_drain(deck._commands))
            if (
                initial
                and deck._track is not None
                and not any(command == "load" for command, _ in pending)
            ):
                pending = [("load", deck._track)] + pending
                if deck._render_playing and not any(
                    command in ("play", "stop", "pause") for command, _ in pending
                ):
                    pending.append(("play", None))
            commands[name], samples[name] = (
                tuple(pending),
                _drain(deck.sampler._commands),
            )
        sync = tuple(
            ("A" if target is self.deck_a else "B", track, reference)
            for target, master, track, reference in _drain(self._sync_requests)
        )
        mixer = self.mixer._state
        changed_mixer = mixer if initial or mixer != self._last_mixer else None
        self._last_mixer = mixer
        self._revision += 1
        has_command = bool(sync) or any(commands.values()) or any(samples.values())
        return dict(
            revision=self._revision,
            controls=controls,
            commands=commands,
            sampler=samples,
            sync=sync,
            mixer=changed_mixer,
            control_sent_at=time.perf_counter()
            if has_command and not initial
            else None,
            control_requested_at=min(posted, default=captured_at)
            if has_command and not initial
            else None,
        )

    def notify_controls(self) -> None:
        self._bridge_wake.set()

    def _receive(self, response):
        error = response.get("error")
        if error and error != self.last_error:
            self.last_error = error
            context = [
                (
                    name,
                    state["track"].filename if state["track"] else "",
                    state["position"],
                )
                for name, state in response.get("decks", {}).items()
            ]
            logger.error("Motor de audio remoto: %s; decks=%s", error, context)
        if "running" not in response:
            return
        self._running = response["running"]
        if "decks" not in response:
            return
        for name, deck in (("A", self.deck_a), ("B", self.deck_b)):
            previous = self._last_controls.get(name)
            allow_pitch = previous is not None and deck.pitch == previous[3]
            apply_snapshot(deck, response["decks"][name], allow_pitch)
            if allow_pitch:
                self._last_controls[name] = previous[:3] + (deck.pitch,) + previous[4:]
        self.callback_count, self.underflows = (
            response["callbacks"],
            response["underflows"],
        )
        self._last_output = response["output"]
        self.last_sync = response["last_sync"]
        self.output_channels, self._device = (
            response["output_channels"],
            response["device"],
        )
        self._remote_diagnostics = response["diagnostics"]
        self.stream = SimpleNamespace(
            latency=(response["diagnostics"]["reported_output_ms"] or 0) / 1000,
            cpu_load=response["diagnostics"]["cpu_load"],
        )

    def start(self) -> bool:
        self.stop()
        self.last_error = ""
        self.callback_count = self.underflows = 0
        self._bridge_intervals.clear()
        self._last_controls, self._last_mixer = {}, None
        self._remote_diagnostics = None
        self._bridge_stop = threading.Event()
        self._bridge_wake.clear()
        self._timer_resolution.start()
        self._channel = ObjectChannel()
        context = multiprocessing.get_context("spawn")
        self._connection, child = context.Pipe()
        self._process = context.Process(
            target=_worker,
            args=(
                child,
                dict(
                    sample_rate=self.sample_rate,
                    block_size=self.block_size,
                    channels=self.channels,
                ),
                self._remote_settings,
            ),
            name="pilldj-audio",
        )
        try:
            self._process.start()
            self.worker_pid = self._process.pid
            child.close()
            self._connection.send(self._channel.pack(self._take_input(initial=True)))
            if not self._connection.poll(
                self._remote_settings["start_timeout_seconds"]
            ):
                raise TimeoutError("El proceso de audio no abrió la salida a tiempo")
            ready = self._channel.unpack(self._connection.recv())
            if not ready.get("ready"):
                raise RuntimeError(ready.get("error") or "No se pudo abrir la salida")
            self._running = True
            self._bridge = threading.Thread(
                target=self._exchange, daemon=True, name="audio-process-bridge"
            )
            self._bridge.start()
            return True
        except Exception as exc:
            self.last_error = str(exc)
            logger.exception("No se pudo iniciar el proceso de audio")
            self.stop()
            return False

    def _exchange(self):
        previous = None
        try:
            while True:
                self._bridge_wake.clear()
                now = time.perf_counter()
                if previous is not None:
                    self._bridge_intervals.append(now - previous)
                previous = now
                packet = self._take_input()
                stopping = self._bridge_stop.is_set()
                packet["stop"] = stopping
                self._connection.send(self._channel.pack(packet))
                if not self._connection.poll(
                    self._remote_settings["response_timeout_seconds"]
                ):
                    raise TimeoutError("El motor de audio dejó de responder")
                response = self._channel.unpack(self._connection.recv())
                if (
                    "revision" in response
                    and response["revision"] != packet["revision"]
                ):
                    raise ValueError("Respuesta de audio fuera de secuencia")
                self._receive(response)
                if stopping or not self._running:
                    break
                self._bridge_wake.wait(self._remote_settings["bridge_period_seconds"])
        except Exception as exc:
            if not self._bridge_stop.is_set():
                self.last_error = f"Comunicación con audio interrumpida: {exc}"
                logger.exception(
                    "%s; últimos decks=%s",
                    self.last_error,
                    [
                        (name, deck.filename, deck.get_position_frames())
                        for name, deck in (("A", self.deck_a), ("B", self.deck_b))
                    ],
                )
        finally:
            self._running = False
            self._last_output = None
            self.deck_a._rms = self.deck_b._rms = 0.0
            if not self._bridge_stop.is_set():
                self._connection.close()

    def stop(self) -> None:
        try:
            self._stop_remote()
        finally:
            self._timer_resolution.close()

    def _stop_remote(self) -> None:
        self._bridge_stop.set()
        self._bridge_wake.set()
        limit = self._remote_settings["stop_timeout_seconds"]
        if self._bridge is not None:
            self._bridge.join(timeout=limit)
        if self._process is not None:
            if self._process.pid is not None:
                self._process.join(timeout=limit)
                if self._process.is_alive():
                    logger.warning("Cierre forzado del proceso de audio sin respuesta")
                    self._process.terminate()
                    self._process.join(timeout=limit)
                self.last_worker_exitcode = self._process.exitcode
            self._process.close()
            self._process = None
        if self._connection is not None:
            self._connection.close()
            self._connection = None
        if self._bridge is not None:
            self._bridge.join(timeout=limit)
            if self._bridge.is_alive():
                raise RuntimeError("El puente de audio no terminó")
            self._bridge = None
        if self._channel is not None:
            self._channel.close()
            self._channel = None
        self.stream, self._running = None, False
        self._last_output = None
        self.deck_a._rms = self.deck_b._rms = 0.0

    def diagnostics(self) -> dict:
        value = (
            dict(self._remote_diagnostics)
            if self._remote_diagnostics
            else super().diagnostics()
        )
        value["execution_mode"] = "process"
        value["worker_pid"] = self.worker_pid
        intervals = tuple(self._bridge_intervals)
        value["bridge_cycle_p95_ms"] = (
            float(np.percentile(intervals, 95) * 1000) if intervals else None
        )
        if not self._running:
            value["reported_output_ms"] = value["cpu_load"] = None
        return value
