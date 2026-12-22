"""El API y los mandos Qt comparten el mismo estado, incluso durante una carga."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import soundfile as sf
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from audio.engine import AudioEngine
from backend.api import BackendAPI
from ui.main_window import MainWindow
from utils.hotcues import HotCueStore


class BackendApiUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pilldj-api-ui-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        environment = patch.dict(
            os.environ, {"PILLDJ_LIBRARY_DB": str(self.root / "library.sqlite3")}
        )
        environment.start()
        self.addCleanup(environment.stop)
        self.window = MainWindow(AudioEngine(), HotCueStore(self.root / "cues"))
        self.addCleanup(self.window.close)
        self.api = BackendAPI(self.window.backend, "ui-client")
        self.sequence = 0
        self.call("hello")

    def call(self, action, **values):
        self.sequence += 1
        return self.api.handle(
            {
                "version": 1,
                "session_id": "ui-client",
                "request_id": str(self.sequence),
                "kind": "command",
                "payload": {"action": action, **values},
            }
        )

    def test_api_control_updates_are_reflected_without_signals_overwriting_them(self):
        a = self.window.deck_a_widget
        for name, value in (
            ("gain", 0.73),
            ("high", 0.8),
            ("mid", 0.2),
            ("low", 0.1),
            ("volume", 0.67),
            ("pitch", 2),
        ):
            self.assertEqual(
                self.call("set_control", deck="A", control=name, value=value)["kind"],
                "accepted",
            )
        a._poll()
        self.assertAlmostEqual(a.gain_knob.get_value(), 0.73)
        self.assertAlmostEqual(a.high_knob.get_value(), 0.8)
        self.assertAlmostEqual(a.mid_knob.get_value(), 0.2)
        self.assertAlmostEqual(a.bass_knob.get_value(), 0.1)
        self.assertEqual(a.volume_slider.value(), 67)
        self.assertEqual(a.pitch_slider.value(), 200)
        self.assertAlmostEqual(a.deck.get_pitch(), 2)

    def test_api_load_shows_progress_and_latest_gain_wins_when_audio_is_published(self):
        path = self.root / "track.wav"
        sf.write(path, np.zeros(44100, np.float32), 44100)
        self.call("set_control", deck="A", control="gain", value=0.2)
        self.assertEqual(
            self.call("load_track", deck="A", path=str(path))["kind"], "accepted"
        )
        a = self.window.deck_a_widget
        # La notificación llega por una señal Qt encolada desde el coordinador.
        self.app.processEvents()
        self.assertIn(path.name, a.file_label.text())
        self.call("set_control", deck="A", control="gain", value=0.8)
        deadline = time.perf_counter() + 10
        while (
            a.deck.filename != str(path)
            or a.file_label.toolTip() != str(path)
            or a.gain_knob.get_value() != 0.8
        ) and time.perf_counter() < deadline:
            QTest.qWait(10)
        self.assertEqual(a.deck.filename, str(path))
        self.assertAlmostEqual(a.gain_knob.get_value(), 0.8)
        self.assertAlmostEqual(a.deck.gain_db, 7.2)


if __name__ == "__main__":
    unittest.main()
