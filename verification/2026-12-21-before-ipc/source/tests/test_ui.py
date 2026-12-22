"""Pruebas de widgets reales y análisis local; Qt no abre ventanas visibles."""

import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import soundfile as sf
from PyQt6.QtWidgets import QApplication

from audio.engine import AudioEngine
from ui.main_window import MainWindow


class UIRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow(AudioEngine())
        self.addCleanup(self.window.close)
        self.directory = tempfile.TemporaryDirectory(prefix="pilldj-ui-")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "rhythm.wav"
        seconds = np.arange(44100 * 8) / 44100
        envelope = 0.1 + np.exp(-((seconds % 0.5) * 40))
        signal = (0.1 * np.sin(2 * np.pi * 440 * seconds) * envelope).astype(np.float32)
        sf.write(self.path, signal, 44100, subtype="FLOAT")

    def test_audio_status_does_not_keep_stale_active_message_after_stop(self):
        self.window.engine._running = True
        self.window._update_audio_status()
        self.assertIn("Audio activo", self.window.statusBar().currentMessage())
        self.window.engine.stop()
        self.window._update_audio_status()
        self.assertEqual(self.window.statusBar().currentMessage(), "Audio detenido")

    def test_jog_and_meter_after_playback(self):
        widget = self.window.deck_a_widget
        widget.deck.load(str(self.path))
        widget._on_jog_press()
        widget._on_jog_turn(100)
        widget._on_jog_release()
        self.assertAlmostEqual(widget.deck.get_pitch(), 0)
        widget.deck.play()
        widget.deck.get_buffer(1024)
        widget._poll()
        self.assertAlmostEqual(
            widget.meter.dbfs, 20 * np.log10(widget.deck.get_rms()), places=5
        )
        self.assertIn("/", widget.time_label.text())

    def test_background_load_populates_real_metadata(self):
        widget = self.window.deck_a_widget
        started = time.monotonic()
        widget.load_file(str(self.path))
        self.assertLess(time.monotonic() - started, 0.5)
        deadline = time.monotonic() + 90
        while widget.bpm is None and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
            if widget.bpm_label.text() == "BPM: error":
                self.fail(widget.file_label.toolTip())
        self.assertIsNotNone(widget.bpm)
        self.assertGreater(widget.bpm, 110)
        self.assertLess(widget.bpm, 130)
        self.assertEqual(widget.key_label.text(), "Nota: A")
        self.assertEqual(widget.file_label.text(), self.path.name)
        self.assertGreater(len(widget.waveform.curve.getData()[1]), 0)
        self.assertGreater(len(widget.deck.beatgrid.frames), 4)
        self.assertTrue(np.all(np.diff(widget.deck.beatgrid.frames) > 0))
        self.assertLessEqual(
            widget.deck.beatgrid.frames[-1], widget.deck.get_duration_frames()
        )
        self.assertAlmostEqual(
            float(np.median(np.diff(widget.waveform.beat_times))), 0.5, delta=0.03
        )

    def test_controller_action_updates_deck_and_ui(self):
        widget = self.window.deck_a_widget
        widget.deck.load(str(self.path))
        self.window.controller_action.emit(
            "test", {"action": "play_pause", "deck": "A"}
        )
        self.app.processEvents()
        self.assertTrue(widget.deck.playing)
        self.window.controller_action.emit(
            "test", {"action": "volume", "deck": "A", "value": 0.25}
        )
        self.app.processEvents()
        self.assertAlmostEqual(widget.deck.volume, 0.5)
        self.assertEqual(widget.volume_slider.value(), 50)

    def test_only_the_implemented_manual_mode_is_presented(self):
        self.assertEqual(self.window.mode_label.text(), "MANUAL / CLUB")
        self.assertFalse(hasattr(self.window, "mode_combo"))


if __name__ == "__main__":
    unittest.main()
