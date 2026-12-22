"""Stream de salida y puente de diagnóstico fuera del hilo de audio."""

import logging
import sys
from collections import deque
from math import isfinite, log2
from time import perf_counter

import numpy as np
import sounddevice as sd

from utils.config import get_config

from .deck import Deck
from .mixer import Mixer
from .timing import WindowsTimerResolution

logger = logging.getLogger(__name__)


def create_audio_engine():
    if get_config()["audio"]["execution_mode"] == "process":
        from .remote_engine import ProcessAudioEngine

        return ProcessAudioEngine()
    return AudioEngine()


class AudioEngine:
    def __init__(
        self,
        sample_rate: int | None = None,
        block_size: int | None = None,
        channels: int | None = None,
    ):
        settings = get_config()["audio"]
        self.sample_rate = (
            sample_rate if sample_rate is not None else settings["sample_rate"]
        )
        self.block_size = (
            block_size if block_size is not None else settings["block_size"]
        )
        self.channels = channels if channels is not None else settings["channels"]
        self.latency_request = settings["latency"]
        self._switch_interval = settings["python_switch_interval_seconds"]
        self._previous_switch_interval = None
        self._timer_resolution = WindowsTimerResolution(settings["timer_resolution_ms"])
        self._callback_times = deque(maxlen=settings["diagnostic_blocks"])
        self._pending_controls = deque()
        self._control_times = deque(maxlen=settings["diagnostic_blocks"])
        self._ipc_times = deque(maxlen=settings["diagnostic_blocks"])
        routing = settings.get("master_channels")
        self._output_map = (
            tuple(range(self.channels)) if routing is None else tuple(routing)
        )
        if (
            len(self._output_map) != self.channels
            or len(set(self._output_map)) != self.channels
            or any(
                type(channel) is not int or channel < 0 for channel in self._output_map
            )
        ):
            raise ValueError("Ruta de canales master inválida")
        self.output_channels = settings.get("output_channels")
        self.deck_a = Deck(self.sample_rate, self.block_size, self.channels)
        self.deck_b = Deck(self.sample_rate, self.block_size, self.channels)
        self.mixer = Mixer(self.sample_rate)
        self.stream: sd.OutputStream | None = None
        self._last_output: np.ndarray | None = None
        self._running = False
        self._callback_failure: tuple | None = None
        self._status = ""
        self.underflows = 0
        self.callback_count = 0
        self._device = self._find_output_device(settings["output_device"])
        self._extra_settings = None
        if settings["wasapi_auto_convert"]:
            try:
                device_info = sd.query_devices(self._device, "output")
                if (
                    "wasapi"
                    in sd.query_hostapis(device_info["hostapi"])["name"].casefold()
                ):
                    self._extra_settings = sd.WasapiSettings(auto_convert=True)
            except (sd.PortAudioError, ValueError):
                pass  # start() informa el fallo de dispositivo con su contexto.
        self.last_error = ""
        self._sync_requests = deque()
        self.last_sync = None

    def request_sync(self, deck_name: str) -> bool:
        if deck_name not in ("A", "B"):
            raise ValueError(f"Deck desconocido: {deck_name}")
        target, master = (
            (self.deck_a, self.deck_b)
            if deck_name == "A"
            else (self.deck_b, self.deck_a)
        )
        if not all(
            value is not None and isfinite(value) and value > 0
            for value in (target.bpm, master.bpm)
        ):
            target.sync_status = "unavailable"
            return False
        target.sync_status = "pending"
        self._sync_requests.append((target, master, target._track, master._track))
        return True

    def _apply_sync(self) -> None:
        for _ in range(len(self._sync_requests)):
            target, master, track, reference = self._sync_requests.popleft()
            if (
                track is None
                or reference is None
                or target._render_track is not track
                or master._render_track is not reference
                or target._track is not track
                or master._track is not reference
            ):
                target.sync_status = "stale"
                continue
            if target.jogging or master.jogging:
                target.sync_status = "jog"
                continue
            if not all(
                value is not None and isfinite(value) and value > 0
                for value in (target.bpm, master.bpm)
            ):
                target.sync_status = "unavailable"
                continue
            ratio = master.bpm * master.pitch / target.bpm
            if not isfinite(ratio) or ratio <= 0:
                target.sync_status = "range"
                continue
            semitones = 12 * log2(ratio)
            limits = get_config()["deck"]
            if not limits["pitch_min"] <= semitones <= limits["pitch_max"]:
                target.sync_status = "range"
                continue
            target.set_pitch(semitones)
            target.sync_status = "tempo"
            if target.slicing or master.slicing or target.rolling or master.rolling:
                continue
            grid, master_grid = target.beatgrid, master.beatgrid
            if grid is None or master_grid is None:
                continue
            phase = master_grid.phase_at(master.position)
            if phase is None:
                continue
            position = grid.nearest_phase(target.position, phase, target.loop_region)
            if position is not None:
                target.position = position
                target.stem_mixer.reset()
                target.sync_status = "phase"
                self.last_sync = {
                    "target": "A" if target is self.deck_a else "B",
                    "target_position": float(position),
                    "master_position": float(master.position),
                    "target_phase": grid.phase_at(position),
                    "master_phase": phase,
                    "target_pitch": target.pitch,
                    "target_bpm": target.bpm,
                    "master_pitch": master.pitch,
                    "master_bpm": master.bpm,
                }

    def _find_output_device(self, configured: int | str | None) -> int | str | None:
        if configured is not None:
            return configured
        try:
            preferences = get_config()["audio"]["preferred_outputs"]
            devices = sd.query_devices()
            for preference in preferences:
                for index, device in enumerate(devices):
                    host = sd.query_hostapis(device["hostapi"])["name"]
                    if (
                        device["max_output_channels"] >= self.channels
                        and preference["device_contains"].casefold()
                        in device["name"].casefold()
                        and preference["hostapi_contains"].casefold() in host.casefold()
                    ):
                        return index
            default = int(sd.default.device[1])
            if (
                default >= 0
                and sd.query_devices(default)["max_output_channels"] >= self.channels
            ):
                if get_config()["audio"]["prefer_default_wasapi"]:
                    current_name = sd.query_devices(default)["name"].casefold()
                    for index, device in enumerate(devices):
                        if (
                            device["name"].casefold() == current_name
                            and "wasapi"
                            in sd.query_hostapis(device["hostapi"])["name"].casefold()
                        ):
                            try:
                                sd.check_output_settings(
                                    device=index,
                                    channels=self.channels,
                                    samplerate=self.sample_rate,
                                    dtype="float32",
                                    extra_settings=sd.WasapiSettings(
                                        auto_convert=get_config()["audio"][
                                            "wasapi_auto_convert"
                                        ]
                                    ),
                                )
                            except sd.PortAudioError:
                                continue
                            return index
                return default
            for index, device in enumerate(sd.query_devices()):
                if device["max_output_channels"] >= self.channels:
                    return index
        except sd.PortAudioError:
            logger.exception("No se pudieron consultar los dispositivos de audio")
        return None

    def start(self) -> bool:
        if self.stream is not None:
            self.stop()
        try:
            required = max(self._output_map) + 1
            physical = self.output_channels or required
            if physical < required:
                raise ValueError("El stream no contiene todos los canales master")
            try:
                sd.check_output_settings(
                    device=self._device,
                    channels=physical,
                    samplerate=self.sample_rate,
                    dtype="float32",
                    extra_settings=self._extra_settings,
                )
            except sd.PortAudioError:
                if self.output_channels is not None:
                    raise
                physical = int(
                    sd.query_devices(self._device, "output")["max_output_channels"]
                )
                sd.check_output_settings(
                    device=self._device,
                    channels=physical,
                    samplerate=self.sample_rate,
                    dtype="float32",
                    extra_settings=self._extra_settings,
                )
            self.output_channels = physical
            self.stream = sd.OutputStream(
                samplerate=self.sample_rate,
                blocksize=self.block_size,
                latency=self.latency_request,
                extra_settings=self._extra_settings,
                channels=physical,
                device=self._device,
                dtype="float32",
                callback=self._callback,
                finished_callback=self._finished,
            )
            self._running = True
            self._previous_switch_interval = sys.getswitchinterval()
            self._timer_resolution.start()
            sys.setswitchinterval(self._switch_interval)
            self.last_error = ""
            self._callback_failure = None
            self.stream.start()
            logger.info(
                "Salida abierta: dispositivo=%s, Hz=%s, bloque=%s, canales=%s",
                self._device,
                self.sample_rate,
                self.block_size,
                physical,
            )
            return True
        except Exception as exc:
            self._running = False
            self.last_error = str(exc)
            logger.exception("Error al abrir salida: dispositivo=%s", self._device)
            if self.stream is not None:
                self.stream.close()
                self.stream = None
            self._restore_switch_interval()
            self._timer_resolution.close()
            return False

    def _restore_switch_interval(self) -> None:
        if self._previous_switch_interval is not None:
            if sys.getswitchinterval() == self._switch_interval:
                sys.setswitchinterval(self._previous_switch_interval)
            self._previous_switch_interval = None

    def stop(self) -> None:
        self._running = False
        try:
            if self.stream is not None:
                try:
                    self.stream.stop()
                finally:
                    self.stream.close()
                    self.stream = None
        finally:
            self._restore_switch_interval()
            self._timer_resolution.close()

    def _callback(self, outdata, frames, time_info, status) -> None:
        started = perf_counter()
        outdata.fill(0)
        if status:
            self._status = str(status)
            if status.output_underflow:
                self.underflows += 1
        if not self._running:
            return
        try:
            for _ in range(len(self._pending_controls)):
                requested, sent = self._pending_controls.popleft()
                self._control_times.append(started - requested)
                self._ipc_times.append(started - sent)
            self.deck_a._apply_commands()
            self.deck_b._apply_commands()
            self._apply_sync()
            a = self.deck_a.get_buffer(frames, apply_commands=False)
            a = self.deck_a.effects.process(
                a, include_eq=not self.deck_a.stem_rendering
            )
            b = self.deck_b.get_buffer(frames, apply_commands=False)
            b = self.deck_b.effects.process(
                b, include_eq=not self.deck_b.stem_rendering
            )
            self.deck_a.update_rms(a)
            self.deck_b.update_rms(b)
            mixed = self.mixer.process(a, b)
            mixed += self.deck_a.sampler.get_buffer(frames)
            mixed += self.deck_b.sampler.get_buffer(frames)
            if not np.all(np.isfinite(mixed)):
                raise ValueError("La cadena de audio produjo muestras no finitas")
            np.clip(mixed, -1.0, 1.0, out=mixed)
            outdata[:, self._output_map] = mixed.T
            self._last_output = mixed.copy()
            self.callback_count += 1
        except Exception as exc:
            # No I/O ni logging en el callback. La UI recoge el error y su
            # contexto; PortAudio detiene este stream sin cerrar la aplicación.
            self._callback_failure = (
                exc,
                tuple(
                    (name, deck.filename, deck.get_position_frames())
                    for name, deck in (("A", self.deck_a), ("B", self.deck_b))
                ),
            )
            outdata.fill(0)
            self._last_output = np.zeros((self.channels, frames), np.float32)
            self.deck_a.update_rms(self._last_output)
            self.deck_b.update_rms(self._last_output)
            self._running = False
            raise sd.CallbackAbort from exc
        finally:
            self._callback_times.append(perf_counter() - started)

    def diagnostics(self) -> dict:
        times = tuple(self._callback_times)
        controls = tuple(self._control_times)
        ipc = tuple(self._ipc_times)
        return {
            "block_ms": self.block_size / self.sample_rate * 1000,
            "requested_latency": self.latency_request,
            "timer_resolution_request_ms": self._timer_resolution.active,
            "reported_output_ms": self.stream.latency * 1000
            if self.stream is not None
            else None,
            "cpu_load": self.stream.cpu_load if self.stream is not None else None,
            "callback_p95_ms": float(np.percentile(times, 95) * 1000)
            if times
            else None,
            "callback_max_ms": max(times) * 1000 if times else None,
            "control_to_callback_p95_ms": float(np.percentile(controls, 95) * 1000)
            if controls
            else None,
            "ipc_to_callback_p95_ms": float(np.percentile(ipc, 95) * 1000)
            if ipc
            else None,
            "underflows": self.underflows,
        }

    def _finished(self) -> None:
        self._running = False

    def poll_diagnostics(self) -> str:
        failure, self._callback_failure = self._callback_failure, None
        status, self._status = self._status, ""
        if failure is not None:
            error, context = failure
            self.last_error = str(error)
            logger.error(
                "Callback detenido: %s; decks=%s",
                error,
                context,
                exc_info=(type(error), error, error.__traceback__),
            )
        if status:
            logger.warning("Estado PortAudio: %s", status)
        return self.last_error

    def get_last_output(self) -> np.ndarray:
        output = self._last_output
        if output is None:
            return np.zeros((self.channels, self.block_size), dtype="float32")
        return output.copy()
