import logging
import threading
import time
from pathlib import Path
from queue import Empty, SimpleQueue

import numpy as np
from PyQt6.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QFont,
)
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMainWindow,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from audio.engine import AudioEngine
from utils.config import get_config
from utils.hotcues import HotCueStore
from utils.identity import APP_NAME, WINDOW_SUBTITLE

from .controls import Knob, PushEncoder
from .drag_drop import choose_file_copy
from .hardware import HardwareButton as QPushButton
from .hardware import HardwarePanel as QFrame
from .hardware import HardwareSlider as QSlider
from .jog_wheel import JogWheel
from .library import LibraryWidget, audio_file_filter
from .library_overlay import LibraryOverlay
from .mixer_widget import MixerWidget
from .performance_pads import PerformancePads
from .power_meters import PowerMeterWidget
from .theme import apply_theme, metrics, set_density
from .waveform import WaveformWidget

logger = logging.getLogger(__name__)


class DeckWidget(QFrame):
    file_loaded = pyqtSignal(str)
    metadata_ready = pyqtSignal(str, object, object)
    eq_modes_changed = pyqtSignal()

    def __init__(self, deck, engine, deck_name="A", parent=None, *, cue_store):
        super().__init__(parent)
        self.deck, self.engine, self.deck_name = deck, engine, deck_name
        self._cue_store = cue_store
        self.setObjectName("Deck" + deck_name)
        self.bpm = None
        self._settings = get_config()
        self._results = SimpleQueue()
        self._generation = 0
        self._cancel = threading.Event()
        self._load_workers = []
        self._closed = False
        self._displayed_data = None
        self._jog_active = False
        self._mouse_jog_token = None
        self._controller_jogs = {}
        self._jog_timeout = QTimer(self)
        self._jog_timeout.setSingleShot(True)
        self._jog_timeout.timeout.connect(self._release_nudges)
        self._stems_cancel = threading.Event()
        self._stems_worker = None
        from utils.stems import separation_available

        self._separation_available = separation_available()
        self.setAcceptDrops(True)
        self.jog = JogWheel(deck_name=deck_name)
        self.waveform = WaveformWidget(deck_name=deck_name)
        self.overview = WaveformWidget(deck_name=deck_name, compact=True)
        self.waveform.seek_requested.connect(
            lambda seconds: self.deck.seek(round(seconds * self.deck.sample_rate))
        )
        self.overview.seek_requested.connect(
            lambda seconds: self.deck.seek(round(seconds * self.deck.sample_rate))
        )
        self.meter = PowerMeterWidget(deck_name=deck_name)
        self.bpm_label = QLabel("BPM: —")
        self.bpm_label.setObjectName("Bpm")
        self.bpm_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.key_label = QLabel("Nota: —")
        self.key_label.setObjectName("Muted")
        self.key_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.key_label.setToolTip(
            "Clase de altura predominante; no determina mayor/menor"
        )
        self.file_label = QLabel("Sin pista cargada")
        self.file_label.setObjectName("TrackTitle")
        self.file_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setObjectName("Display")
        self.time_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.time_label.setWordWrap(True)
        self.play_btn = QPushButton("PLAY")
        self.play_btn.setObjectName("Play" + deck_name)
        self.cue_btn, self.sync_btn = QPushButton("CUE"), QPushButton("SYNC")
        self.cue_btn.setProperty("accentKey", "warning")
        for button in (self.play_btn, self.cue_btn):
            button.setProperty("hardwareRole", "transport")
            side = metrics()["transport_button_size"]
            button.setFixedSize(side, side)
        self.sync_btn.setEnabled(False)
        self.pitch_slider = QSlider(Qt.Orientation.Vertical)
        steps = self._settings["ui"]["pitch_steps_per_semitone"]
        self.pitch_slider.setRange(
            round(self._settings["deck"]["pitch_min"] * steps),
            round(self._settings["deck"]["pitch_max"] * steps),
        )
        self.pitch_slider.setValue(0)
        self.pitch_slider.setInvertedAppearance(True)
        self.pitch_slider.setProperty("deckName", deck_name)
        self.pitch_slider.setFixedHeight(metrics()["pitch_height"])
        self.pitch_slider.valueChanged.connect(self._on_pitch)
        self.pitch_label = QLabel("0.00 st")
        self.pitch_label.setObjectName("Muted")
        self.volume_slider = QSlider(Qt.Orientation.Vertical)
        self.volume_slider.setRange(
            0, round(self._settings["deck"]["volume_max"] * 100)
        )
        self.volume_slider.setValue(100)
        self.volume_slider.setProperty("deckName", deck_name)
        self.volume_slider.setFixedHeight(metrics()["channel_fader_height"])
        self.volume_slider.valueChanged.connect(self._on_volume)
        self.bass_knob = Knob(deck_name=deck_name)
        self.mid_knob = Knob(deck_name=deck_name)
        self.mid2_knob = Knob(deck_name=deck_name)
        self.high_knob = Knob(deck_name=deck_name)
        self.gain_knob = Knob(deck_name=deck_name)
        self.filter_knob = Knob(deck_name=deck_name)
        for control, callback in (
            (self.bass_knob, self._on_bass),
            (self.mid_knob, self._on_mid),
            (self.mid2_knob, self._on_mid2),
            (self.high_knob, self._on_high),
            (self.gain_knob, self._on_gain),
            (self.filter_knob, self._on_filter),
        ):
            control.set_on_change(callback)
            notify = getattr(engine, "notify_controls", None)
            if notify is not None:
                control.changed.connect(notify)
        self.jog.set_on_turn(self._on_jog_turn)
        self.jog.set_on_press(self._on_jog_press)
        self.jog.set_on_release(self._on_jog_release)
        self.play_btn.clicked.connect(self._on_play_pause)
        self.cue_btn.clicked.connect(self._on_cue)
        self.sync_btn.clicked.connect(self._on_sync)
        layout = QVBoxLayout(self)
        padding = metrics()["deck_padding"]
        layout.setContentsMargins(padding, padding, padding, padding)
        layout.setSpacing(metrics()["deck_spacing"])
        header = QHBoxLayout()
        mark = QLabel(deck_name)
        mark.setObjectName("DeckMark" + deck_name)
        header.addWidget(mark)
        header.addWidget(self.file_label, 1)
        self.load_button = QPushButton("Cargar")
        self.load_button.clicked.connect(self._choose_file)
        header.addWidget(self.load_button)
        self.stems_button = QPushButton("Stems")
        self.stems_button.setToolTip("Separar localmente voz, batería, bajo y otros")
        self.stems_button.clicked.connect(self._prepare_stems)
        header.addWidget(self.stems_button)
        layout.addLayout(header)
        layout.addWidget(self.overview)
        body = QHBoxLayout()
        display = QVBoxLayout()
        display.addStretch()
        display.addWidget(self.bpm_label)
        display.addWidget(self.time_label)
        display.addWidget(self.key_label)
        display.addWidget(self.pitch_label)
        jog_modes = QHBoxLayout()
        self.vinyl_button = QPushButton("VINYL")
        self.vinyl_button.setCheckable(True)
        self.vinyl_button.setChecked(
            self._settings["transport"]["default_mode"] == "vinyl"
        )
        self.vinyl_button.setToolTip(
            "VINYL: tocar el plato permite scratch. Desactivado: corrección temporal CD."
        )
        self.slip_button = QPushButton("SLIP")
        self.slip_button.setCheckable(True)
        self.slip_button.setChecked(self._settings["transport"]["slip_default"])
        self.slip_button.setToolTip(
            "Durante scratch en reproducción, la canción sigue avanzando por debajo; al soltar vuelve a esa posición."
        )
        for button in (self.vinyl_button, self.slip_button):
            button.toggled.connect(self.release_jogs)
            jog_modes.addWidget(button)
        display.addLayout(jog_modes)
        self.vinyl_button.toggled.connect(
            lambda checked: self.vinyl_button.setText("VINYL" if checked else "CD")
        )
        display.addStretch()
        pitch = QVBoxLayout()
        pitch.addWidget(QLabel("PITCH"))
        pitch.addWidget(self.pitch_slider, 0, Qt.AlignmentFlag.AlignHCenter)
        if deck_name == "A":
            body.addWidget(self.jog)
            body.addLayout(display, 1)
            body.addLayout(pitch)
        else:
            body.addLayout(pitch)
            body.addLayout(display, 1)
            body.addWidget(self.jog)
            for label in (
                self.bpm_label,
                self.time_label,
                self.key_label,
                self.pitch_label,
            ):
                label.setAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
        layout.addLayout(body, 1)
        self.performance_pads = PerformancePads(self.deck, self.deck_name)
        loop_unit = QHBoxLayout()
        encoder_group = QVBoxLayout()
        encoder_group.setSpacing(0)
        encoder_caption = QLabel("AUTOLOOP")
        encoder_caption.setObjectName("Muted")
        encoder_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        encoder_group.addWidget(encoder_caption)
        self.autoloop_encoder = PushEncoder(deck_name)
        self.autoloop_encoder.stepped.connect(self.deck.autoloop_step)
        self.autoloop_encoder.clicked.connect(self._on_autoloop)
        encoder_group.addWidget(self.autoloop_encoder, 0, Qt.AlignmentFlag.AlignHCenter)
        loop_unit.addLayout(encoder_group)
        loop_unit.addWidget(self.performance_pads.loop_controls, 1)
        display.insertLayout(display.count() - 1, loop_unit)
        layout.addWidget(self.performance_pads)
        controls = QHBoxLayout()
        if deck_name == "A":
            controls.addWidget(self.cue_btn)
            controls.addWidget(self.play_btn)
            controls.addWidget(self.performance_pads.shift_button)
            controls.addStretch(1)
            controls.addWidget(self.sync_btn)
        else:
            controls.addWidget(self.sync_btn)
            controls.addStretch(1)
            controls.addWidget(self.performance_pads.shift_button)
            controls.addWidget(self.play_btn)
            controls.addWidget(self.cue_btn)
        layout.addLayout(controls)
        for button in self.findChildren(QPushButton):
            button.setProperty("deckName", deck_name)
        self._timer = QTimer(self)
        notify = getattr(engine, "notify_controls", None)
        if notify is not None:
            self.pitch_slider.valueChanged.connect(notify)
            self.volume_slider.valueChanged.connect(notify)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(self._settings["ui"]["refresh_ms"])
        self._timer.timeout.connect(self._poll)
        self._timer.start()

    def _choose_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Cargar audio", "", audio_file_filter()
        )
        if path:
            self.load_file(path)

    def _on_gain(self, value):
        db = (value - 0.5) * 2 * self._settings["mixer"]["gain_limit_db"]
        self.deck.set_gain_db(db)
        self.gain_knob.setToolTip(f"Ganancia {db:+.1f} dB")

    def _on_autoloop(self):
        if not self.deck.autoloop_toggle():
            window = self.window()
            if isinstance(window, QMainWindow):
                window.statusBar().showMessage(
                    f"Deck {self.deck_name}: AUTOLOOP necesita beats detectados; IN/OUT permite un loop manual."
                )

    def _on_filter(self, value):
        settings = self._settings["effects"]
        low, high = (
            settings["hpf_hz"],
            min(settings["lpf_hz"], self.deck.sample_rate / 2),
        )
        if value < 0.5:
            self.deck.effects.set_fx_active("lpf", True)
            self.deck.effects.set_fx_active("hpf", False)
            self.deck.effects.hpf.set_cutoff(low)
            cutoff = low * (high / low) ** (value * 2)
            self.deck.effects.lpf.set_cutoff(cutoff)
            self.filter_knob.setToolTip(f"LPF {cutoff:.0f} Hz")
        else:
            self.deck.effects.set_fx_active("lpf", False)
            self.deck.effects.set_fx_active("hpf", value > 0.5)
            self.deck.effects.lpf.set_cutoff(high)
            cutoff = low * (high / low) ** ((value - 0.5) * 2)
            self.deck.effects.hpf.set_cutoff(cutoff)
            self.filter_knob.setToolTip(f"HPF {cutoff:.0f} Hz")

    def _display_track(self):
        data = self.deck.audio_data
        if data is None or data is self._displayed_data:
            return
        self._displayed_data = data
        for knob, callback in (
            (self.gain_knob, self._on_gain),
            (self.high_knob, self._on_high),
            (self.mid_knob, self._on_mid),
            (self.mid2_knob, self._on_mid2),
            (self.bass_knob, self._on_bass),
        ):
            callback(knob.get_value())
        self.eq_modes_changed.emit()
        self.file_label.setText(Path(self.deck.filename).name)
        self.file_label.setToolTip(self.deck.filename)
        duration = self.deck.get_duration_frames() / self.deck.sample_rate
        waveform = self.deck.get_waveform_data()
        self.waveform.set_data(waveform, duration)
        self.overview.set_data(waveform, duration)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and choose_file_copy(event):
            event.accept()

    def dropEvent(self, event):
        if not choose_file_copy(event):
            return
        paths = [
            url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()
        ]
        if paths:
            self.load_file(paths[0])
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def _on_pitch(self, value):
        semitones = value / self._settings["ui"]["pitch_steps_per_semitone"]
        self.deck.set_pitch(semitones)
        self.pitch_label.setText(f"{self.deck.get_pitch():+.2f} st")

    def _on_volume(self, value):
        self.deck.set_volume(value / 100.0)

    def _on_bass(self, value):
        if self.deck.eq_mode in self._settings["stems"]["modes"]:
            self.deck.set_stem_control(0, value)
            return
        db = (value - 0.5) * 2 * self._settings["effects"]["eq_limit_db"]
        self.deck.effects.eq.set_band("low", db)

    def _on_mid(self, value):
        if self.deck.eq_mode in self._settings["stems"]["modes"]:
            self.deck.set_stem_control(1, value)
            return
        db = (value - 0.5) * 2 * self._settings["effects"]["eq_limit_db"]
        band = "low_mid" if self.deck.effects.eq.mode == "four_band" else "mid"
        self.deck.effects.eq.set_band(band, db)

    def _on_mid2(self, value):
        if self.deck.eq_mode == "stems":
            self.deck.set_stem_control(3, value)
            return
        if self.deck.effects.eq.mode == "four_band":
            db = (value - 0.5) * 2 * self._settings["effects"]["eq_limit_db"]
            self.deck.effects.eq.set_band("high_mid", db)

    def _on_high(self, value):
        if self.deck.eq_mode in self._settings["stems"]["modes"]:
            self.deck.set_stem_control(2, value)
            return
        db = (value - 0.5) * 2 * self._settings["effects"]["eq_limit_db"]
        self.deck.effects.eq.set_band("high", db)

    def _on_cue(self):
        self.deck.stop()
        self.deck.seek(0)
        self.deck.play()

    def _on_play_pause(self):
        if self.deck.auditioning or not self.deck.playing:
            self.deck.play()
        else:
            self.deck.pause()

    def _on_sync(self):
        if self.engine is None:
            return
        self.engine.request_sync(self.deck_name)

    def _on_jog_press(self, platter=True):
        self._on_jog_release()
        self._jog_active = True
        mode = "vinyl" if platter and self.vinyl_button.isChecked() else "cd"
        self._mouse_jog_token = self.deck.jog_begin(mode, self.slip_button.isChecked())

    def _on_jog_release(self):
        self._jog_active = False
        self.deck.jog_release(self._mouse_jog_token)
        self._mouse_jog_token = None

    def _on_jog_turn(self, delta):
        if not self._jog_active:
            return
        self.deck.jog_move(self._mouse_jog_token, delta)

    def release_mouse_jog(self) -> None:
        self.jog.release_held()
        self._on_jog_release()

    def release_jogs(self):
        self.release_mouse_jog()
        for token, _ in self._controller_jogs.values():
            self.deck.jog_release(token)
        self._controller_jogs.clear()
        self._jog_timeout.stop()

    def _release_nudges(self):
        for source, (token, mode) in tuple(self._controller_jogs.items()):
            if mode == "cd":
                self.deck.jog_release(token)
                del self._controller_jogs[source]

    def handle_jog(self, source, action):
        name = action["action"]
        current = self._controller_jogs.get(source)
        if name == "jog_touch":
            if current:
                self.deck.jog_release(current[0])
            if action["pressed"]:
                mode = "vinyl" if self.vinyl_button.isChecked() else "cd"
                self._controller_jogs[source] = (
                    self.deck.jog_begin(mode, self.slip_button.isChecked()),
                    mode,
                )
            else:
                self._controller_jogs.pop(source, None)
            return
        if not current:
            current = (self.deck.jog_begin("cd"), "cd")
            self._controller_jogs[source] = current
        self.deck.jog_move(current[0], action["delta"] / action["ticks_per_turn"])
        if current[1] == "cd":
            self._jog_timeout.start(
                round(self._settings["transport"]["nudge_timeout_ms"])
            )

    def load_file(self, filepath: str) -> None:
        if self._closed:
            return
        self.collect_hotcues()
        self.release_jogs()
        self._stems_cancel.set()
        self._cancel.set()
        self._cancel = threading.Event()
        self._generation += 1
        generation, cancel = self._generation, self._cancel
        self.file_label.setText(f"Cargando {Path(filepath).name}...")
        deck, results = self.deck, self._results

        def work():
            try:
                track = self._cue_store.prepare_track(deck, filepath)
                if cancel.is_set():
                    return
                results.put((generation, "loaded", track))
                from utils.analysis import analyze_in_process

                features = analyze_in_process(filepath, cancel)
                if features is not None and not cancel.is_set():
                    results.put((generation, "analysis", features))
            except Exception as exc:
                if cancel.is_set():
                    return
                logger.exception(
                    "Error de carga/análisis: deck=%s archivo=%s",
                    self.deck_name,
                    filepath,
                )
                if not cancel.is_set():
                    results.put((generation, "error", str(exc)))

        thread = threading.Thread(
            target=work, daemon=True, name=f"analysis-{self.deck_name}"
        )
        self._load_workers = [
            (worker, signal)
            for worker, signal in self._load_workers
            if worker.is_alive()
        ]
        self._load_workers.append((thread, cancel))
        thread.start()

    def _prepare_stems(self) -> None:
        if self.deck.audio_data is None or self._closed:
            return
        from utils.stems import prepare_stems

        self._stems_cancel.set()
        self._stems_cancel = threading.Event()
        generation, cancel = self._generation, self._stems_cancel
        track, results, deck = self.deck._track, self._results, self.deck
        self.stems_button.setText("Stems…")
        self.stems_button.setEnabled(False)

        def work():
            try:
                bank = prepare_stems(track.filename, deck, cancel)
                if not cancel.is_set():
                    results.put((generation, "stems", (track, bank)))
            except InterruptedError:
                pass
            except Exception as exc:
                logger.exception(
                    "Separación fallida: deck=%s archivo=%s",
                    self.deck_name,
                    track.filename,
                )
                if not cancel.is_set():
                    results.put((generation, "stems_error", str(exc)))

        self._stems_worker = threading.Thread(
            target=work, daemon=True, name=f"stems-{self.deck_name}"
        )
        self._stems_worker.start()

    def _receive_results(self) -> None:
        while True:
            try:
                generation, phase, result = self._results.get_nowait()
            except Empty:
                break
            if self._closed or generation != self._generation:
                continue
            if phase == "stems":
                track, bank = result
                if self.deck._track is track:
                    self.deck.attach_stems(bank)
                    self.stems_button.setText("Stems ✓")
                    self.eq_modes_changed.emit()
            elif phase == "stems_error":
                self.stems_button.setText("Stems")
                self.stems_button.setToolTip(result)
                self.window().statusBar().showMessage(
                    f"Deck {self.deck_name}: {result}"
                )
            elif phase == "loaded":
                self.collect_hotcues()
                self.deck.load_track(
                    self._cue_store.refresh(result, self.deck.sample_rate)
                )
                self.bpm = self.deck.bpm = None
                self.file_label.setText(Path(result.filename).name)
                self.file_label.setToolTip(result.filename)
                self._display_track()
                self.file_loaded.emit(result.filename)
                self.bpm_label.setText("BPM: analizando...")
                self.key_label.setText("Nota: analizando...")
            elif phase == "analysis":
                self.bpm = self.deck.bpm = result.bpm
                self.deck.set_beat_times(result.beat_times)
                self.waveform.set_beats(result.beat_times)
                self.overview.set_beats(result.beat_times)
                self.metadata_ready.emit(self.deck.filename, result.bpm, result.key)
                self.bpm_label.setText(
                    f"BPM: {result.bpm:.1f}" if result.bpm else "BPM: no detectado"
                )
                self.key_label.setText(
                    f"Nota: {result.key}" if result.key else "Nota: no detectada"
                )
            else:
                self.file_label.setToolTip(result)
                self.bpm_label.setText("BPM: error")
                self.key_label.setText("Nota: error")
                parent = self.window()
                if isinstance(parent, QMainWindow):
                    parent.statusBar().showMessage(f"Deck {self.deck_name}: {result}")

    def close_worker(self) -> None:
        self.performance_pads.close_worker()
        self._closed = True
        self.performance_pads.release_held()
        self.release_jogs()
        self._cancel.set()
        self._stems_cancel.set()
        self._timer.stop()
        analysis = self._settings["analysis"]
        deadline = (
            time.monotonic()
            + 2 * analysis["worker_stop_seconds"]
            + analysis["worker_poll_seconds"]
        )
        for thread, cancel in self._load_workers:
            cancel.set()
        for thread, _ in self._load_workers:
            thread.join(timeout=max(0.0, deadline - time.monotonic()))
            if thread.is_alive():
                logger.warning(
                    "Carga aún cerrándose: deck=%s hilo=%s", self.deck_name, thread.name
                )
        if self._stems_worker:
            self._stems_worker.join(timeout=self._settings["stems"]["stop_seconds"])

    def _poll(self):
        beats = self.deck.autoloop_beats
        self.autoloop_encoder.set_readout(
            f"{beats:g}", self.deck.loop_region is not None
        )
        self.autoloop_encoder.setToolTip(
            f"AUTOLOOP · {beats:g} beats · girar: mitad/doble; pulsar: activar/salir del loop fijo"
        )
        self.collect_hotcues()
        self._receive_results()
        self._display_track()
        preparing = bool(self._stems_worker and self._stems_worker.is_alive())
        self.stems_button.setEnabled(
            bool(
                self.deck.audio_data is not None
                and not preparing
                and not self.deck.stems_ready
                and self._separation_available
            )
        )
        if not preparing and not self.deck.stems_ready:
            self.stems_button.setText("Stems")
        self.update_meter()
        self.performance_pads.refresh()
        self.play_btn.setText("PAUSA" if self.deck.playing else "PLAY")
        other = self.engine.deck_b if self.deck_name == "A" else self.engine.deck_a
        self.sync_btn.setEnabled(bool(self.bpm and other.bpm))
        sync_labels = {
            "idle": "SYNC",
            "pending": "SYNC…",
            "phase": "SYNC",
            "tempo": "TEMPO",
            "unavailable": "SIN BPM",
            "range": "LÍMITE",
            "stale": "SYNC",
            "jog": "JOG",
        }
        self.sync_btn.setText(sync_labels[self.deck.sync_status])
        confirmed = self.deck.sync_status in ("phase", "tempo")
        if self.sync_btn.property("confirmed") != confirmed:
            self.sync_btn.setProperty("confirmed", confirmed)
            self.sync_btn.update()
        self.sync_btn.setToolTip(
            "SYNC alinea tempo y fase una vez dentro de la rejilla detectada. "
            "TEMPO indica que no hay beats válidos en ambas posiciones. "
            "LÍMITE indica que el tempo requerido supera el rango de pitch."
        )
        steps = self._settings["ui"]["pitch_steps_per_semitone"]
        pitch = self.deck.get_pitch()
        self.pitch_slider.blockSignals(True)
        self.pitch_slider.setValue(round(pitch * steps))
        self.pitch_slider.blockSignals(False)
        self.pitch_label.setText(f"{pitch:+.2f} st")
        if self.deck.filename:
            pos = self.deck.get_position_frames()
            dur = self.deck.get_duration_frames()
            if dur > 0:
                current = pos / self.deck.sample_rate
                total = dur / self.deck.sample_rate
                self.waveform.set_position(current)
                self.overview.set_position(current)
                self.jog.set_readout(self.bpm, current, total)
                text = f"{int(current//60)}:{int(current%60):02d} / {int(total//60)}:{int(total%60):02d}"
                if self.deck.loop_region is not None:
                    text += " · LOOP"
                elif self.deck.rolling:
                    text += f" · ROLL {self.deck.roll_slot + 1}"
                elif self.deck.slicing:
                    text += f" · SLICE {self.deck.slicer_slot + 1}"
                self.time_label.setText(text)

    def update_meter(self) -> None:
        rms = self.deck.get_rms()
        self.meter.update_level(rms)

    def collect_hotcues(self) -> None:
        for deck in (self.engine.deck_a, self.engine.deck_b):
            self._cue_store.collect(deck)


class MainWindow(QMainWindow):
    controller_action = pyqtSignal(str, dict)
    controller_feedback = pyqtSignal(dict)

    def resize(self, width, height=None):
        if height is None:
            width, height = width.width(), width.height()
        self._apply_hardware_density(width, height)
        if self.centralWidget() is not None:
            self.centralWidget().layout().activate()
            self.setMinimumHeight(0)
        super().resize(width, height)

    def resizeEvent(self, event):
        self._apply_hardware_density(event.size().width(), event.size().height())
        super().resizeEvent(event)
        if hasattr(self, "library_overlay"):
            self.library_overlay.reposition()

    def _apply_hardware_density(self, width, height):
        scale = set_density(width, height)
        if abs(scale - getattr(self, "_hardware_scale", 0)) < 0.015:
            return
        self._hardware_scale = scale
        font = QFont(self.font())
        font.setPointSize(metrics()["font_size"])
        self.setFont(font)
        if not hasattr(self, "deck_b_widget"):
            return
        for widget in (self.deck_a_widget, self.deck_b_widget):
            padding = metrics()["deck_padding"]
            widget.layout().setContentsMargins(padding, padding, padding, padding)
            widget.layout().setSpacing(metrics()["deck_spacing"])
            widget.performance_pads.controls_container.setFixedHeight(
                metrics()["bank_controls_height"]
            )
            for button in (widget.play_btn, widget.cue_btn):
                side = metrics()["transport_button_size"]
                button.setFixedSize(side, side)
            widget.jog.radius = metrics()["jog_radius"]
            widget.jog.setFixedSize(
                widget.jog.radius * 2 + 12, widget.jog.radius * 2 + 12
            )
            for name in (
                "bass_knob",
                "mid_knob",
                "mid2_knob",
                "high_knob",
                "gain_knob",
                "autoloop_encoder",
                "filter_knob",
            ):
                knob = getattr(widget, name)
                knob.radius = metrics()["knob_radius"]
                knob.setFixedSize(knob.radius * 2 + 12, knob.radius * 2 + 12)
            widget.pitch_slider.setFixedHeight(metrics()["pitch_height"])
            widget.volume_slider.setFixedHeight(metrics()["channel_fader_height"])
            for pad in widget.performance_pads.pads:
                pad.setStyleSheet("")
                pad.setFixedHeight(metrics()["hotcue_pad_height"])
            for waveform, metric in (
                (widget.waveform, "waveform_height"),
                (widget.overview, "overview_height"),
            ):
                waveform.plot.setMinimumHeight(metrics()[metric])
                waveform.plot.setMaximumHeight(metrics()[metric])
        if hasattr(self, "mixer_widget"):
            from .branding import application_icon

            side = metrics()["brand_icon_size"]
            self.mixer_widget.brand_icon.setFixedSize(side, side)
            self.mixer_widget.brand_icon.setPixmap(
                application_icon().pixmap(side, side)
            )
            self.mixer_widget.setFixedWidth(metrics()["mixer_width"])
            for button in self.mixer_widget.fx_rack.slot_buttons:
                button.setStyleSheet("")
                button.setFixedHeight(metrics()["fx_selector_height"])
            for combo in self.mixer_widget.fx_rack.assignment_combos:
                combo.setFixedHeight(metrics()["fx_assignment_height"])

    def __init__(self, engine: AudioEngine, cue_store: HotCueStore | None = None):
        super().__init__()
        apply_theme(QApplication.instance())
        self.engine = engine
        self.cue_store = cue_store if cue_store is not None else HotCueStore()
        self._workers_closed = False
        self._cue_error = ""
        self.statusBar()
        self.setWindowTitle(f"{APP_NAME} · {WINDOW_SUBTITLE}")
        self.resize(metrics()["width"], metrics()["height"])
        self.setMinimumWidth(metrics()["minimum_width"])
        self._dj_mode = "Manual"
        central = QFrame()
        central.setObjectName("Console")
        central.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        layout.setContentsMargins(10, 8, 10, 6)
        layout.setSpacing(6)
        self.mode_label = QLabel("MANUAL / CLUB")
        self.mode_label.setObjectName("Muted")
        self.statusBar().addPermanentWidget(self.mode_label)
        self.deck_a_widget = DeckWidget(
            engine.deck_a, engine, "A", cue_store=self.cue_store
        )
        self.deck_b_widget = DeckWidget(
            engine.deck_b, engine, "B", cue_store=self.cue_store
        )
        self.mixer_widget = MixerWidget(engine, self.deck_a_widget, self.deck_b_widget)
        self.crossfader = self.mixer_widget.crossfader
        top = QWidget()
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(5)
        for name, widget in (("A", self.deck_a_widget), ("B", self.deck_b_widget)):
            row = QHBoxLayout()
            mark = QLabel(name)
            mark.setObjectName("DeckMark" + name)
            row.addWidget(mark)
            row.addWidget(widget.waveform, 1)
            top_layout.addLayout(row)
        decks = QHBoxLayout()
        decks.setSpacing(6)
        decks.addWidget(self.deck_a_widget, 1)
        decks.addWidget(self.mixer_widget)
        decks.addWidget(self.deck_b_widget, 1)
        top_layout.addLayout(decks, 1)
        self.library = LibraryWidget(self._load_to_deck)
        self.playlist = self.library
        self.library.add_button.clicked.connect(self._add_files)
        self.library.folder_button.clicked.connect(self._add_folder)
        self.main_splitter = QSplitter(Qt.Orientation.Vertical)
        self.main_splitter.setObjectName("main_splitter")
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.addWidget(top)
        self.main_splitter.addWidget(self.library)
        self.main_splitter.setStretchFactor(0, 3)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setSizes(
            [
                metrics()["height"] - metrics()["library_height"],
                metrics()["library_height"],
            ]
        )
        layout.addWidget(self.main_splitter, 1)
        self.library_overlay = LibraryOverlay(self)
        self.library.expand_requested.connect(self.toggle_library)
        self.library.load_requested.connect(self._library_load_requested)
        for widget in (self.deck_a_widget, self.deck_b_widget):
            widget.file_loaded.connect(lambda path: self.library.add_files([path]))
            widget.metadata_ready.connect(self.library.update_analysis)
        menu = self.menuBar().addMenu("Archivo")
        self.file_actions = {}
        for name, label, shortcut, callback in (
            ("add_files", "Añadir archivos…", "Ctrl+O", self._add_files),
            ("add_folder", "Importar carpeta…", "Ctrl+Shift+O", self._add_folder),
            (
                "browse",
                "Explorar discos y carpetas",
                "Ctrl+E",
                lambda: self.show_library(0),
            ),
            (
                "analyze",
                "Analizar carpeta",
                "Ctrl+Shift+A",
                self.library.workspace.begin_folder_analysis,
            ),
            (
                "mix",
                "MIX",
                "Ctrl+M",
                lambda: self.show_library(2),
            ),
        ):
            action = QAction(label, self)
            action.setShortcut(shortcut)
            action.triggered.connect(callback)
            menu.addAction(action)
            self.file_actions[name] = action
        menu.addSeparator()
        for name in ("A", "B"):
            action = QAction("Cargar deck " + name, self)
            action.triggered.connect(
                lambda checked=False, name=name: self._load_file(name)
            )
            menu.addAction(action)
            self.file_actions["load_" + name] = action
        menu.addSeparator()
        exit_action = QAction("Salir", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        menu.addAction(exit_action)
        self.file_actions["exit"] = exit_action
        view_menu = self.menuBar().addMenu("Vista")
        self.library_action = QAction("Biblioteca ampliada", self)
        self.library_action.setCheckable(True)
        self.library_action.setShortcut(get_config()["library"]["overlay"]["shortcut"])
        self.library_action.triggered.connect(self.toggle_library)
        view_menu.addAction(self.library_action)
        global_controls = QWidget()
        commands = QHBoxLayout(global_controls)
        commands.setContentsMargins(0, 0, 0, 0)
        self.library_button = QPushButton("BIBLIOTECA")
        self.library_button.setCheckable(True)
        self.library_button.setToolTip(
            "Ampliar biblioteca · " + get_config()["library"]["overlay"]["shortcut"]
        )
        self.library_button.clicked.connect(self.toggle_library)
        for control in (
            self.library_button,
            self.mixer_widget.fx_rack.mode_combo,
            self.mixer_widget.fx_rack.assignment_button,
            self.mixer_widget.fx_rack.off_button,
            self.mixer_widget.setup_button,
        ):
            commands.addWidget(control)
        self.menuBar().setCornerWidget(global_controls)
        self.controller_action.connect(self.handle_controller_action)
        self._status_timer = QTimer(self)
        self._status_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._status_timer.setInterval(get_config()["ui"]["refresh_ms"])
        self._status_timer.timeout.connect(self._update_audio_status)
        self._status_timer.start()
        self._hardware_scale = 0
        self._apply_hardware_density(self.width(), self.height())

    def show_library(self, tab: int | None = None) -> None:
        if tab is not None:
            self.library.workspace.tabs.setCurrentIndex(tab)
        if not self.library_overlay.isVisible():
            for widget in (self.deck_a_widget, self.deck_b_widget):
                widget.performance_pads.release_mouse_held()
                widget.release_mouse_jog()
            self.mixer_widget.fx_rack.release_mouse_held()
            self.library_overlay.expand()
        self.library_action.setChecked(True)
        self.library_button.setChecked(True)

    def hide_library(self) -> None:
        self.library_overlay.collapse()
        self.library_action.setChecked(False)
        self.library_button.setChecked(False)

    def toggle_library(self) -> None:
        if self.library_overlay.isVisible():
            self.hide_library()
        else:
            self.show_library()

    def _library_load_requested(self, path: str, deck: str | None) -> None:
        if self.library_overlay.close_after_load.isChecked():
            self.hide_library()

    def _on_crossfade(self, value):
        self.engine.mixer.set_crossfade(value / 1000.0)

    def _on_mode_changed(self, mode):
        self._dj_mode = mode

    def _load_file(self, deck):
        path, _ = QFileDialog.getOpenFileName(
            self, "Cargar audio", "", audio_file_filter()
        )
        if not path:
            return
        if deck == "A":
            self.deck_a_widget.load_file(path)
        else:
            self.deck_b_widget.load_file(path)

    def _load_to_deck(self, path, deck=None):
        if deck == "A" or (deck is None and self.engine.deck_a.audio_data is None):
            self.deck_a_widget.load_file(path)
        else:
            self.deck_b_widget.load_file(path)

    def _add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Agregar audio", "", audio_file_filter()
        )
        self.library.add_files(paths)

    def _add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Importar carpeta de audio")
        if folder:
            try:
                self.library.import_folder(folder)
            except (OSError, ValueError) as exc:
                logger.exception("No se pudo importar carpeta %s", folder)
                self.statusBar().showMessage(str(exc))

    def handle_controller_action(self, source: str, action: dict) -> None:
        try:
            self._apply_controller_action(source, action)
        finally:
            notify = getattr(self.engine, "notify_controls", None)
            if notify is not None:
                notify()

    def _apply_controller_action(self, source: str, action: dict) -> None:
        name = action.get("action")
        if name == "fx_button":
            self.mixer_widget.fx_rack.handle_button(
                action["slot"], action["pressed"], source
            )
            return
        if name == "browse":
            view = self.library.view
            count = self.library.proxy.rowCount()
            if count:
                row = max(
                    0, min(count - 1, view.currentIndex().row() + action["delta"])
                )
                view.setCurrentIndex(self.library.proxy.index(row, 0))
            return
        if name == "crossfade":
            self.crossfader.setValue(
                round(float(action["value"]) * self.crossfader.maximum())
            )
            return
        widget = {"A": self.deck_a_widget, "B": self.deck_b_widget}.get(
            action.get("deck")
        )
        if widget is None:
            logger.warning(
                "Acción sin deck válido: fuente=%s acción=%s", source, action
            )
            return
        if name == "play_pause":
            widget._on_play_pause()
        elif name == "cue":
            widget._on_cue()
        elif name == "sync":
            widget._on_sync()
        elif name in ("jog_touch", "jog_move"):
            widget.handle_jog(source, action)
        elif name == "vinyl":
            widget.vinyl_button.toggle()
        elif name == "slip":
            widget.slip_button.toggle()
        elif name == "autoloop_step":
            widget.autoloop_encoder.step_by(action["delta"])
        elif name == "autoloop_toggle" and action.get("pressed", True):
            widget._on_autoloop()
        elif name == "volume":
            maximum = action.get("volume_max", get_config()["deck"]["volume_max"])
            widget.volume_slider.setValue(
                round(
                    float(action["value"])
                    * maximum
                    / get_config()["deck"]["volume_max"]
                    * widget.volume_slider.maximum()
                )
            )
        elif name == "filter_fx":
            widget.filter_knob.set_value(action["value"])
        elif name in ("eq_low", "eq_mid", "eq_high", "gain"):
            control = {
                "eq_low": widget.bass_knob,
                "eq_mid": widget.mid_knob,
                "eq_high": widget.high_knob,
                "gain": widget.gain_knob,
            }[name]
            control.set_value(action["value"])
        elif name == "hotcue":
            widget.performance_pads.handle_controller(
                source, action["slot"], action["pressed"], action.get("clear", False)
            )
        elif name == "load":
            self.library.load_selected(action["deck"])
        elif name == "pitch":
            low, high = widget.pitch_slider.minimum(), widget.pitch_slider.maximum()
            widget.pitch_slider.setValue(
                round(low + float(action["value"]) * (high - low))
            )
        else:
            logger.warning("Acción desconocida: fuente=%s acción=%s", source, action)

    def _update_audio_status(self) -> None:
        if self.library_overlay.isVisible():
            self.library_overlay.refresh()
        self.controller_feedback.emit(self.controller_state())
        cue_errors = self.cue_store.pop_errors()
        if cue_errors:
            self._cue_error = cue_errors[-1]
        self.mixer_widget.fx_rack.refresh()
        for name, deck in (("A", self.engine.deck_a), ("B", self.engine.deck_b)):
            checkbox = self.mixer_widget.bypass_controls[name]
            checkbox.blockSignals(True)
            checkbox.setChecked(deck.effects.bypass)
            checkbox.blockSignals(False)
        output = self.engine.get_last_output()
        self.mixer_widget.master_meter.update_level(float(np.sqrt(np.mean(output**2))))
        error = self.engine.poll_diagnostics()
        if error:
            self.statusBar().showMessage(f"Audio detenido: {error}")
        elif self._cue_error:
            self.statusBar().showMessage(self._cue_error)
        elif self.engine._running:
            self.statusBar().showMessage(
                f"Audio activo · {self.engine.sample_rate} Hz · {self.engine.block_size} muestras"
            )
        else:
            self.statusBar().showMessage("Audio detenido")

    def controller_state(self) -> dict:
        state = {}
        for name, deck in (("A", self.engine.deck_a), ("B", self.engine.deck_b)):
            state[f"play_{name}"] = deck.playing
            state[f"sync_{name}"] = deck.sync_status in ("phase", "tempo")
            widget = self.deck_a_widget if name == "A" else self.deck_b_widget
            state[f"vinyl_{name}"] = widget.vinyl_button.isChecked()
            state[f"slip_{name}"] = widget.slip_button.isChecked()
            for slot, point in enumerate(deck.hotcues):
                state[f"pad_{name}_{slot}"] = point is not None
        rack = self.mixer_widget.fx_rack
        for slot, effect in enumerate(rack.assignments):
            state[f"fx_{slot}"] = effect in rack.selected
        return state

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.WindowDeactivate:
            for name in ("deck_a_widget", "deck_b_widget"):
                widget = getattr(self, name, None)
                if widget is not None:
                    widget.performance_pads.release_held()
                    widget.release_jogs()
            if hasattr(self, "mixer_widget"):
                self.mixer_widget.fx_rack.release_held()
        return super().event(event)

    def close_workers(self) -> None:
        self.mixer_widget._diagnostic_timer.stop()
        if self._workers_closed:
            return
        # Silenciar primero: la cancelación de análisis puede necesitar espera.
        self.engine.stop()
        self.mixer_widget.fx_rack.release_held()
        self.deck_a_widget.close_worker()
        self.deck_b_widget.close_worker()
        self._status_timer.stop()
        self.library.close_worker()
        # Detener el único productor antes de recoger y confirmar el último cue.
        self.deck_a_widget.collect_hotcues()
        self.cue_store.close()
        self._workers_closed = True

    def closeEvent(self, event) -> None:
        self.close_workers()
        super().closeEvent(event)
