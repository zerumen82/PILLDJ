"""Cuatro bancos reales de pads; carga de muestras fuera de Qt/audio."""

import logging
import threading
import time
from pathlib import Path
from queue import Empty, SimpleQueue

import soundfile as sf
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from utils.config import get_config

from .hardware import HardwareButton as QPushButton
from .hardware import HardwarePanel as QFrame
from .library import audio_file_filter
from .theme import metrics

logger = logging.getLogger(__name__)


class PerformancePads(QFrame):
    def __init__(self, deck, deck_name, parent=None):
        super().__init__(parent)
        self.deck = deck
        self.deck_name = deck_name
        self.settings = get_config()["performance"]
        self.bank = "hotcue"
        self._held = {}
        self._controller_held = {}
        self._previous = None
        self._closed = threading.Event()
        self._sample_results = SimpleQueue()
        self._sample_workers = []
        self._sample_generations = [0] * len(deck.hotcues)
        self._sample_loading = set()
        self._sample_errors = {}
        self.shift_button = QPushButton("SHIFT")
        self.shift_button.setCheckable(True)
        self.shift_button.setToolTip(
            "SHIFT + pad: borrar Hot Cue o quitar muestra; LOOP: salir"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(metrics()["hotcue_gap"])
        bank_row = QHBoxLayout()
        bank_row.setSpacing(metrics()["hotcue_gap"])
        self.bank_buttons = {}
        self.bank_group = QButtonGroup(self)
        for bank, definition in self.settings["banks"].items():
            button = QPushButton(definition["label"])
            button.setProperty("hardwareRole", "bank")
            button.setProperty("accentKey", definition["color"])
            button.setProperty("ready", True)
            button.setCheckable(True)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda checked=False, bank=bank: self.set_bank(bank))
            self.bank_group.addButton(button)
            self.bank_buttons[bank] = button
            bank_row.addWidget(button, 1)
        layout.addLayout(bank_row)
        self.status_label = QLabel()
        self.status_label.setObjectName("Muted")
        layout.addWidget(self.status_label)
        self.controls_container = QStackedWidget()
        self.controls_container.setFixedHeight(metrics()["bank_controls_height"])
        self.context_label = QLabel()
        self.context_label.setObjectName("Muted")
        self.controls_container.addWidget(self.context_label)
        self.loop_controls = QWidget()
        loop_row = QHBoxLayout(self.loop_controls)
        loop_row.setContentsMargins(0, 0, 0, 0)
        self.loop_in_button = QPushButton("IN")
        self.loop_out_button = QPushButton("OUT")
        self.loop_exit_button = QPushButton("EXIT")
        for button, callback in (
            (self.loop_in_button, deck.loop_in),
            (self.loop_out_button, deck.loop_out),
            (self.loop_exit_button, deck.loop_exit),
        ):
            button.setProperty("accentKey", self.settings["banks"]["loop"]["color"])
            button.clicked.connect(callback)
            loop_row.addWidget(button)
        self.sampler_controls = QWidget()
        sampler_row = QHBoxLayout(self.sampler_controls)
        sampler_row.setContentsMargins(0, 0, 0, 0)
        self.sampler_stop_button = QPushButton("STOP SAMPLER")
        self.sampler_stop_button.setProperty("accentKey", "danger")
        self.sampler_stop_button.clicked.connect(deck.sampler.stop_all)
        sampler_row.addWidget(self.sampler_stop_button)
        sampler_row.addWidget(QLabel("Vacío: cargar · botón derecho: cambiar"))
        self.controls_container.addWidget(self.sampler_controls)
        layout.addWidget(self.controls_container)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(metrics()["hotcue_gap"])
        self.pads = []
        columns = self.settings["pad_columns"]
        for slot in range(len(deck.hotcues)):
            pad = QPushButton(str(slot + 1))
            pad.setProperty("hardwareRole", "pad")
            pad.setProperty("deckName", deck_name)
            pad.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            pad.setFixedHeight(metrics()["hotcue_pad_height"])
            pad.pressed.connect(lambda slot=slot: self._press(slot))
            pad.released.connect(lambda slot=slot: self._release(slot))
            pad.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            pad.customContextMenuRequested.connect(
                lambda point, slot=slot: self._sample_menu(slot, point)
            )
            grid.addWidget(pad, slot // columns, slot % columns)
            self.pads.append(pad)
        layout.addLayout(grid)
        self.bank_buttons[self.bank].setChecked(True)
        self.refresh()

    def set_bank(self, bank: str) -> None:
        if bank not in self.bank_buttons:
            raise ValueError("Banco de pads no implementado")
        if bank != self.bank:
            self.release_held()
            self.bank = bank
            self._previous = None
        self.bank_buttons[bank].setChecked(True)
        self.controls_container.setCurrentWidget(
            self.sampler_controls if bank == "sampler" else self.context_label
        )
        self.refresh()

    def _press(self, slot):
        self._release(slot)
        clear = (
            self.shift_button.isChecked()
            or self.shift_button.isDown()
            or bool(
                QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier
            )
        )
        self.shift_button.setChecked(False)
        if self.bank == "hotcue":
            self._held[slot] = ("hotcue", self.deck.hotcue_press(slot, clear=clear))
        elif self.bank == "loop":
            if clear:
                self.deck.loop_exit()
            else:
                self._held[slot] = ("roll", self.deck.roll_press(slot))
        elif self.bank == "slicer":
            self._held[slot] = ("slicer", self.deck.slicer_press(slot))
        elif clear:
            self._clear_sample(slot)
        elif self.deck.sampler.samples[slot] is None:
            self._choose_sample(slot)
        else:
            self.deck.sampler.trigger(slot)

    def _release_token(self, value):
        if value is not None:
            bank, token = value
            if bank == "hotcue":
                self.deck.hotcue_release(token)
            elif bank == "slicer":
                self.deck.slicer_release(token)
            elif bank == "roll":
                self.deck.roll_release(token)

    def _release(self, slot):
        self._release_token(self._held.pop(slot, None))

    def handle_controller(
        self, source: str, slot: int, pressed: bool, clear: bool = False
    ) -> None:
        # Las bindings físicas verificadas existentes pertenecen al modo Hot Cue.
        if slot not in range(len(self.pads)):
            raise ValueError("Pad fuera de rango")
        key = (source, slot)
        self._release_token(self._controller_held.pop(key, None))
        if pressed:
            self.set_bank("hotcue")
            self._controller_held[key] = (
                "hotcue",
                self.deck.hotcue_press(slot, clear=clear),
            )
        if self.bank == "hotcue":
            self.pads[slot].setDown(pressed)

    def release_held(self):
        for value in self._controller_held.values():
            self._release_token(value)
        self._controller_held.clear()
        self.release_mouse_held()
        self.shift_button.setDown(False)
        self.shift_button.setChecked(False)

    def release_mouse_held(self) -> None:
        for slot in tuple(self._held):
            self._release(slot)
        for slot, pad in enumerate(getattr(self, "pads", ())):
            pad.setDown(any(key[1] == slot for key in self._controller_held))

    def _choose_sample(self, slot):
        path, _ = QFileDialog.getOpenFileName(
            self,
            f"Sampler {self.deck_name} · slot {slot + 1}",
            "",
            audio_file_filter(),
        )
        if path:
            self.load_sample(slot, path)

    def _clear_sample(self, slot):
        self._sample_generations[slot] += 1
        self._sample_loading.discard(slot)
        self._sample_errors.pop(slot, None)
        self.deck.sampler.unload(slot)
        self._previous = None
        self.refresh()

    def _sample_menu(self, slot, point):
        if self.bank != "sampler":
            return
        menu = QMenu(self)
        menu.addAction("Cargar archivo…", lambda: self._choose_sample(slot))
        menu.addAction("Quitar muestra", lambda: self._clear_sample(slot))
        menu.addAction("Detener banco", self.deck.sampler.stop_all)
        menu.exec(self.pads[slot].mapToGlobal(point))

    def load_sample(self, slot: int, filepath: str) -> None:
        if slot not in range(len(self.pads)):
            raise ValueError("Slot del sampler fuera de rango")
        self._sample_generations[slot] += 1
        generation = self._sample_generations[slot]
        self._sample_loading.add(slot)
        self._sample_errors.pop(slot, None)
        self._previous = None
        results, closed, deck = self._sample_results, self._closed, self.deck
        settings = self.settings

        def load():
            track, error = None, None
            try:
                info = sf.info(filepath)
                if info.duration > settings["sample_max_seconds"]:
                    raise ValueError(
                        f"Máximo {settings['sample_max_seconds']:g} segundos por muestra"
                    )
                if (
                    info.frames * info.channels * 4
                    > settings["sample_bank_max_mb"] * 1024**2
                ):
                    raise ValueError("Archivo supera el límite de memoria del banco")
                if not closed.is_set():
                    track = deck.prepare(filepath)
            except Exception as exc:
                logger.exception(
                    "Error cargando sampler deck=%s slot=%s archivo=%s",
                    self.deck_name,
                    slot,
                    filepath,
                )
                error = str(exc)
            if not closed.is_set():
                results.put((slot, generation, track, error))

        self._sample_workers = [
            worker for worker in self._sample_workers if worker.is_alive()
        ]
        worker = threading.Thread(
            target=load, daemon=True, name=f"sample-{self.deck_name}-{slot}"
        )
        self._sample_workers.append(worker)
        worker.start()
        self.refresh()

    def _receive_samples(self):
        while True:
            try:
                slot, generation, track, error = self._sample_results.get_nowait()
            except Empty:
                break
            if generation != self._sample_generations[slot]:
                continue
            self._sample_loading.discard(slot)
            if error is None and track is not None:
                try:
                    self.deck.sampler.load(slot, track)
                except ValueError as exc:
                    error = str(exc)
            if error:
                self._sample_errors[slot] = error
            self._previous = None

    def refresh(self):
        self._receive_samples()
        points = self.deck.hotcues
        manual_out_available = (
            self.deck.loop_in_frame is not None
            and self.deck.position > self.deck.loop_in_frame
        )
        windows = self.deck.slicer_windows if self.bank == "slicer" else ()
        availability = (
            tuple(
                self.deck.can_roll(beats)
                for beats in self.settings["loop_lengths_beats"]
            )
            if self.bank == "loop"
            else ()
        )
        state = (
            self.bank,
            points,
            self.deck.loop_region,
            self.deck.loop_length_beats,
            self.deck.loop_in_frame,
            self.deck.playing,
            self.deck.jogging,
            self.deck.audio_data is not None,
            manual_out_available,
            self.deck.slicer_slot,
            self.deck.roll_slot,
            tuple((region.start, region.end) for region in windows),
            availability,
            tuple(id(sample) for sample in self.deck.sampler.samples),
            self.deck.sampler.active_slots,
            frozenset(self._sample_loading),
            tuple(self._sample_errors.items()),
        )
        if state == self._previous:
            return
        self._previous = state
        self.loop_in_button.setEnabled(self.deck.audio_data is not None)
        self.loop_out_button.setEnabled(manual_out_available)
        self.loop_exit_button.setEnabled(self.deck.loop_region is not None)
        self.loop_in_button.setProperty("ready", self.loop_in_button.isEnabled())
        self.loop_in_button.setProperty(
            "confirmed", self.deck.loop_in_frame is not None
        )
        self.loop_out_button.setProperty("ready", manual_out_available)
        self.loop_exit_button.setProperty(
            "confirmed", self.deck.loop_region is not None
        )
        for button in (
            self.loop_in_button,
            self.loop_out_button,
            self.loop_exit_button,
        ):
            button.update()
        if self.bank == "hotcue":
            status = "HOT CUE · SHIFT + pad para borrar"
            self.context_label.setText(
                f"{sum(point is not None for point in points)}/{len(self.pads)} puntos guardados · mantener desde pausa: escuchar"
            )
        elif self.bank == "loop":
            self.context_label.setText(
                "Pads: mantener/soltar · longitudes en beats · AUTOLOOP = loop fijo"
            )
            status = (
                f"LOOP ROLL · pad {self.deck.roll_slot + 1} · soltar vuelve al timeline"
                if self.deck.rolling
                else "LOOP ROLL · mantener pad; AUTOLOOP / IN / OUT: loop fijo"
            )
        elif self.bank == "slicer":
            status = (
                "SLICER · mantener pad; soltar vuelve al timeline"
                if windows and self.deck.playing
                else "SLICER · requiere reproducción y ventana de beats detectados"
            )
            self.context_label.setText(
                f"Ventana {windows[0].start/self.deck.sample_rate:.2f}–{windows[-1].end/self.deck.sample_rate:.2f} s"
                if windows
                else "Sin ventana completa disponible en esta posición"
            )
        else:
            status = "SAMPLER · " + (
                next(iter(self._sample_errors.values()))
                if self._sample_errors
                else f"{sum(sample is not None for sample in self.deck.sampler.samples)}/{len(self.pads)} muestras locales"
            )
        self.status_label.setText(status)
        for slot, pad in enumerate(self.pads):
            enabled, stored, confirmed, ready = True, False, False, False
            accent_key = (
                None
                if self.bank == "hotcue"
                else self.settings["banks"][self.bank]["color"]
            )
            if self.bank == "hotcue":
                accent_key = self.settings["hotcue_colors"][slot]
                frame = points[slot]
                stored = frame is not None
                seconds = frame / self.deck.sample_rate if stored else 0
                text = (
                    f"{slot + 1} · {int(seconds // 60)}:{int(seconds % 60):02d}"
                    if stored
                    else str(slot + 1)
                )
                hint = (
                    f"Hot Cue {slot + 1}: {seconds:.3f} s · SHIFT para borrar"
                    if stored
                    else "Vacío: guarda posición actual. SHIFT + pad borra."
                )
            elif self.bank == "loop":
                beats = self.settings["loop_lengths_beats"][slot]
                confirmed = self.deck.roll_slot == slot
                enabled = availability[slot] or confirmed
                ready = enabled
                text = f"{slot + 1} · {beats:g} beats"
                hint = "Mantener: Loop Roll. Soltar: volver al timeline. Requiere reproducción y beats detectados."
            elif self.bank == "slicer":
                enabled = bool(windows and self.deck.playing and not self.deck.jogging)
                ready = enabled
                confirmed = self.deck.slicer_slot == slot
                text = f"{slot + 1} · {self.settings['slicer_beats_per_slice']} beat"
                hint = status
            else:
                sample = self.deck.sampler.samples[slot]
                stored = sample is not None
                ready = stored
                confirmed = slot in self.deck.sampler.active_slots
                enabled = slot not in self._sample_loading
                text = (
                    f"{slot + 1} · {Path(sample.filename).stem}"
                    if stored
                    else f"{slot + 1} · CARGAR"
                )
                if not enabled:
                    text = f"{slot + 1} · LEYENDO"
                hint = (
                    sample.filename
                    if stored
                    else self._sample_errors.get(
                        slot, "Pulsa para cargar archivo local; SHIFT quita la muestra"
                    )
                )
            pad.setEnabled(enabled)
            pad.setProperty("stored", stored)
            pad.setProperty("confirmed", confirmed)
            pad.setProperty("ready", ready)
            pad.setProperty("bankBacklight", self.bank in ("loop", "slicer"))
            pad.setProperty(
                "activeAccentKey", self.settings["banks"][self.bank].get("active_color")
            )
            pad.setProperty("accentKey", accent_key)
            pad.setText(text)
            pad.setToolTip(hint)
            pad.update()

    def close_worker(self):
        if self._closed.is_set():
            return
        self._closed.set()
        self.release_held()
        self.deck.sampler.stop_all()
        deadline = time.monotonic() + get_config()["analysis"]["worker_stop_seconds"]
        for worker in self._sample_workers:
            worker.join(timeout=max(0.0, deadline - time.monotonic()))

    def event(self, event):
        if event.type() in (QEvent.Type.Hide, QEvent.Type.WindowDeactivate):
            self.release_held()
        return super().event(event)
