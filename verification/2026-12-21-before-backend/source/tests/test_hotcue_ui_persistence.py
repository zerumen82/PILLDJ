"""Carga real por worker, pads Qt y cierre sin esperar al siguiente timer."""

import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import soundfile as sf
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from audio.engine import AudioEngine
from ui.main_window import MainWindow
from utils.hotcues import HotCueStore


class HotCueUiPersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_close_captures_last_callback_and_reopening_restores_pads(self):
        with tempfile.TemporaryDirectory(prefix="pilldj-cues-ui-") as temp:
            root = Path(temp)
            path = root / "input.wav"
            sf.write(path, np.linspace(-0.2, 0.2, 4410), 44100, subtype="FLOAT")
            for opening in range(2):
                window = MainWindow(AudioEngine(), HotCueStore(root / "cues"))
                self.addCleanup(window.close)
                a = window.deck_a_widget
                a.load_file(str(path))
                deadline = time.monotonic() + 10
                while a.deck.audio_data is None and time.monotonic() < deadline:
                    QTest.qWait(10)
                self.assertIsNotNone(a.deck.audio_data)
                a.deck.get_buffer(128)
                if opening == 0:
                    a.deck.seek(777)
                    a.performance_pads.pads[6].click()
                    a.deck.get_buffer(128)
                    # Cerrar antes de _poll: el último evento debe llegar a disco.
                    window.close()
                    self.assertTrue(
                        all(not thread.is_alive() for thread, _ in a._load_workers)
                    )
                else:
                    a._poll()
                    self.assertEqual(a.deck.hotcues[6], 777)
                    self.assertTrue(a.performance_pads.pads[6].property("stored"))
                    window.close()
