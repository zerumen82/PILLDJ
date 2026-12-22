"""El cierre retira gráficos de sus escenas antes de destruir wrappers Qt."""

import gc
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from audio.engine import AudioEngine
from ui.main_window import MainWindow


class WaveformLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_closing_console_detaches_playheads_and_closes_plot_items(self):
        for _ in range(3):
            window = MainWindow(AudioEngine())
            window.show()
            self.app.processEvents()
            waveforms = [
                wave
                for deck in (window.deck_a_widget, window.deck_b_widget)
                for wave in (deck.waveform, deck.overview)
            ]
            window.close()
            for waveform in waveforms:
                self.assertIsNone(waveform.playhead.scene())
                self.assertIsNone(waveform.plot.plotItem)
            window.close_workers()  # Cierre repetido sin operar sobre objetos retirados.
            del waveforms, window
            gc.collect()
            self.app.processEvents()
