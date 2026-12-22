"""Bancos, jogs y muestras: reglas sin Qt; el callback conserva el render."""

import logging
import math
import threading
import time
from pathlib import Path
from queue import Empty, SimpleQueue
from uuid import uuid4

import soundfile as sf

from utils.config import get_config

from .coordinator import coordinated

logger = logging.getLogger(__name__)


class PerformanceService:
    def __init__(self, deck, name):
        self.deck, self.name = deck, name
        self.settings = get_config()["performance"]
        self.transport = get_config()["transport"]
        self.coordinator = None
        self.bank = "hotcue"
        self.vinyl = self.transport["default_mode"] == "vinyl"
        self.slip = self.transport["slip_default"]
        self.closed = False
        self._closed_event = threading.Event()
        self._held, self._jogs = {}, {}
        self._nudge_owners = set()
        self._nudge_deadline = None
        self._sample_results = SimpleQueue()
        self._sample_workers = []
        self._sample_running, self._sample_pending = set(), {}
        self._sample_generations = [0] * len(deck.hotcues)
        self.sample_loading, self.sample_errors = set(), {}

    def _slot(self, slot):
        if type(slot) is not int or slot not in range(len(self._sample_generations)):
            raise ValueError("Pad fuera de rango")

    @staticmethod
    def _owner(owner):
        if not isinstance(owner, str) or not owner:
            raise ValueError("Fuente de gesto inválida")

    def _release_token(self, value):
        _, kind, token = value
        if kind == "hotcue":
            self.deck.hotcue_release(token)
        elif kind == "roll":
            self.deck.roll_release(token)
        elif kind == "slicer":
            self.deck.slicer_release(token)

    @coordinated
    def set_bank(self, bank: str):
        if bank not in self.settings["banks"]:
            raise ValueError("Banco de pads no implementado")
        if bank != self.bank:
            self.release_pads()
            self.bank = bank

    @coordinated
    def pad_press(self, slot: int, owner: str, *, clear=False):
        self._slot(slot)
        self._owner(owner)
        if type(clear) is not bool or self.closed:
            raise ValueError("Gesto de pad inválido o servicio cerrado")
        self.pad_release(slot, owner)
        kind, token, needs_sample = self.bank, None, False
        if self.bank == "hotcue":
            token = self.deck.hotcue_press(slot, clear=clear)
        elif self.bank == "loop":
            kind = "roll"
            if clear:
                self.deck.loop_exit()
            else:
                token = self.deck.roll_press(slot)
        elif self.bank == "slicer":
            token = self.deck.slicer_press(slot)
        elif clear:
            self.clear_sample(slot)
        elif self.deck.sampler.samples[slot] is None:
            needs_sample = True
        else:
            self.deck.sampler.trigger(slot)
        gesture_id = uuid4().hex if token is not None else None
        if token is not None:
            self._held[(owner, slot)] = (gesture_id, kind, token)
        return {"gesture_id": gesture_id, "needs_sample": needs_sample}

    @coordinated
    def pad_release(self, slot: int, owner: str, gesture_id=None):
        self._slot(slot)
        previous = self._held.get((owner, slot))
        if previous is not None and (gesture_id is None or gesture_id == previous[0]):
            self._release_token(self._held.pop((owner, slot)))

    @coordinated
    def controller_pad(self, owner: str, slot: int, pressed: bool, clear=False):
        self._slot(slot)
        if type(pressed) is not bool:
            raise ValueError("Flanco de pad inválido")
        if pressed:
            # El perfil físico verificado es Hot Cue, sin inventar bancos MIDI.
            self.set_bank("hotcue")
            return self.pad_press(slot, owner, clear=clear)
        self.pad_release(slot, owner)

    @coordinated
    def release_pads(self, owner=None):
        for key in list(self._held):
            if owner is None or owner == key[0]:
                self._release_token(self._held.pop(key))

    @coordinated
    def set_modes(self, *, vinyl=None, slip=None):
        if any(
            value is not None and type(value) is not bool for value in (vinyl, slip)
        ):
            raise ValueError("Modo de jog inválido")
        if (vinyl is not None and vinyl != self.vinyl) or (
            slip is not None and slip != self.slip
        ):
            self.release_jogs()
        if vinyl is not None:
            self.vinyl = vinyl
        if slip is not None:
            self.slip = slip

    @coordinated
    def jog_begin(self, owner: str, platter=True, gesture_id=None):
        self._owner(owner)
        if type(platter) is not bool or self.closed:
            raise ValueError("Gesto jog inválido o servicio cerrado")
        if gesture_id is not None and (not isinstance(gesture_id, str) or not gesture_id):
            raise ValueError("Gesto jog inv�lido")
        self.jog_release(owner)
        mode = "vinyl" if platter and self.vinyl else "cd"
        token = self.deck.jog_begin(mode, self.slip)
        if token is None:
            return None
        if gesture_id is None:
            gesture_id = uuid4().hex
        self._jogs[owner] = (gesture_id, token, mode)
        return gesture_id

    @coordinated
    def jog_move(self, owner: str, turns: float, gesture_id=None):
        if type(turns) not in (int, float) or not math.isfinite(turns):
            raise ValueError("Movimiento jog no finito")
        previous = self._jogs.get(owner)
        if previous is not None and (gesture_id is None or gesture_id == previous[0]):
            self.deck.jog_move(previous[1], turns)

    @coordinated
    def jog_release(self, owner: str, gesture_id=None):
        previous = self._jogs.get(owner)
        if previous is not None and (gesture_id is None or gesture_id == previous[0]):
            self.deck.jog_release(self._jogs.pop(owner)[1])
            self._nudge_owners.discard(owner)

    @coordinated
    def release_jogs(self, owner=None):
        for source in list(self._jogs):
            if owner is None or owner == source:
                self.jog_release(source)

    @coordinated
    def controller_jog(self, owner: str, action: dict):
        if action["action"] == "jog_touch":
            if type(action["pressed"]) is not bool:
                raise ValueError("Flanco de jog inválido")
            if action["pressed"]:
                self.jog_begin(owner)
            else:
                self.jog_release(owner)
            return
        delta, ticks = action["delta"], action["ticks_per_turn"]
        if (
            any(
                type(value) not in (int, float) or not math.isfinite(value)
                for value in (delta, ticks)
            )
            or ticks <= 0
        ):
            raise ValueError("Movimiento/resolución de jog inválidos")
        if owner not in self._jogs:
            self.jog_begin(owner, platter=False)
        self.jog_move(owner, delta / ticks)
        current = self._jogs.get(owner)
        if current is not None and current[2] == "cd":
            self._nudge_owners.add(owner)
            self._nudge_deadline = (
                time.perf_counter() + self.transport["nudge_timeout_ms"] / 1000
            )

    @coordinated
    def release_owner(self, owner=None):
        self.release_pads(owner)
        self.release_jogs(owner)

    @coordinated
    def clear_sample(self, slot: int):
        self._slot(slot)
        self._sample_generations[slot] += 1
        self._sample_pending.pop(slot, None)
        self.sample_loading.discard(slot)
        self.sample_errors.pop(slot, None)
        self.deck.sampler.unload(slot)

    @coordinated
    def stop_sampler(self):
        self.deck.sampler.stop_all()

    @coordinated
    def loop(self, operation: str, delta=None):
        if operation == "step":
            if type(delta) is not int:
                raise ValueError("Paso de AUTOLOOP inválido")
            return self.deck.autoloop_step(delta)
        actions = {
            "in": self.deck.loop_in,
            "out": self.deck.loop_out,
            "exit": self.deck.loop_exit,
            "toggle": self.deck.autoloop_toggle,
        }
        if operation not in actions:
            raise ValueError("Operación de loop inválida")
        return actions[operation]()

    @coordinated
    def load_sample(self, slot: int, filepath: str):
        self._slot(slot)
        if (
            self.closed
            or not isinstance(filepath, str)
            or not Path(filepath).is_absolute()
        ):
            raise ValueError("Ruta de muestra inválida o servicio cerrado")
        self._sample_generations[slot] += 1
        generation = self._sample_generations[slot]
        self._sample_pending[slot] = (generation, filepath)
        self.sample_loading.add(slot)
        self.sample_errors.pop(slot, None)
        self._start_samples()
        return generation

    def _start_samples(self):
        # Como máximo un worker y una petición pendiente por slot; gana la última.
        self._sample_workers = [
            worker for worker in self._sample_workers if worker.is_alive()
        ]
        for slot in list(self._sample_pending):
            if slot in self._sample_running or self.closed:
                continue
            generation, filepath = self._sample_pending.pop(slot)
            self._sample_running.add(slot)

            def work(slot=slot, generation=generation, filepath=filepath):
                track, error = None, None
                try:
                    info = sf.info(filepath)
                    if info.duration > self.settings["sample_max_seconds"]:
                        raise ValueError(
                            f"Máximo {self.settings['sample_max_seconds']:g} segundos por muestra"
                        )
                    if (
                        info.frames * info.channels * 4
                        > self.settings["sample_bank_max_mb"] * 1024**2
                    ):
                        raise ValueError(
                            "Archivo supera el límite de memoria del banco"
                        )
                    if not self._closed_event.is_set():
                        track = self.deck.prepare(filepath)
                except Exception as exc:
                    logger.exception(
                        "Error cargando sampler deck=%s slot=%s archivo=%s",
                        self.name,
                        slot,
                        filepath,
                    )
                    error = str(exc)
                if not self._closed_event.is_set():
                    self._sample_results.put((slot, generation, track, error))

            worker = threading.Thread(
                target=work, daemon=True, name=f"sample-{self.name}-{slot}"
            )
            self._sample_workers.append(worker)
            worker.start()

    @coordinated
    def tick(self):
        if self.closed:
            return
        if (
            self._nudge_deadline is not None
            and time.perf_counter() >= self._nudge_deadline
        ):
            for owner in list(self._nudge_owners):
                self.jog_release(owner)
            self._nudge_deadline = None
        while True:
            try:
                slot, generation, track, error = self._sample_results.get_nowait()
            except Empty:
                break
            self._sample_running.discard(slot)
            if generation != self._sample_generations[slot]:
                continue
            self.sample_loading.discard(slot)
            if error is None and track is not None:
                try:
                    self.deck.sampler.load(slot, track)
                except ValueError as exc:
                    error = str(exc)
            if error:
                self.sample_errors[slot] = error
        self._start_samples()

    @coordinated(allow_closed=True)
    def snapshot(self):
        return dict(
            bank=self.bank,
            vinyl=self.vinyl,
            slip=self.slip,
            pressed_slots=sorted({slot for _, slot in self._held}),
            sample_loading=sorted(self.sample_loading),
            sample_errors={
                str(slot): error for slot, error in self.sample_errors.items()
            },
            sample_generations=list(self._sample_generations),
            sample_files=[
                sample.filename if sample is not None else None
                for sample in self.deck.sampler.samples
            ],
            sample_active=sorted(self.deck.sampler.active_slots),
        )

    @coordinated(allow_closed=True)
    def close(self):
        if self.closed:
            return
        self.release_owner()
        self.closed = True
        self._closed_event.set()
        self._sample_pending.clear()
        self.deck.sampler.stop_all()
        deadline = time.perf_counter() + get_config()["analysis"]["worker_stop_seconds"]
        for worker in self._sample_workers:
            worker.join(timeout=max(0.0, deadline - time.perf_counter()))
