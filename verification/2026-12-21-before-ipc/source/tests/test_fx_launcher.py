import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from audio.effects import EffectsChain
from audio.engine import AudioEngine
from ui.main_window import MainWindow


class FxLauncherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_inactive_fx_are_dry_and_lpf_pad_changes_actual_samples(self):
        chain = EffectsChain(44100, 2)
        seconds = np.arange(4096) / 44100
        data = np.tile(np.sin(2 * np.pi * 10000 * seconds).astype("float32"), (2, 1))
        dry = chain.process(data)
        np.testing.assert_allclose(dry, data, atol=1e-6)
        chain.lpf.set_cutoff(800)
        chain.set_fx_active("lpf", True)
        wet = chain.process(data)
        self.assertLess(float(np.sqrt(np.mean(wet[:, 1024:] ** 2))), 0.02)
        chain.set_fx_active("lpf", False)
        dry_again = chain.process(data)
        np.testing.assert_allclose(dry_again[:, 1024:], data[:, 1024:], atol=1e-6)

    def test_toggle_affects_only_its_deck_and_hold_releases_on_mouse_up(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        panel = window.mixer_widget.fx_rack
        panel.amount_knobs["A"].set_value(1)
        pad = panel.pads["delay"]
        pad.click()
        self.assertTrue(window.engine.deck_a.effects.is_fx_active("delay"))
        self.assertEqual(window.engine.deck_b.effects.fx_depth, 0)
        self.assertTrue(pad.isChecked())
        pad.click()
        self.assertFalse(window.engine.deck_a.effects.is_fx_active("delay"))
        panel.mode_combo.setCurrentIndex(panel.mode_combo.findData("hold"))
        pad.pressed.emit()
        self.assertTrue(window.engine.deck_a.effects.is_fx_active("delay"))
        pad.released.emit()
        self.assertFalse(window.engine.deck_a.effects.is_fx_active("delay"))

    def test_depth_zero_is_dry_and_emergency_off_releases_every_effect(self):
        chain = EffectsChain(44100, 2)
        for effect in ("delay", "reverb", "lpf", "hpf"):
            chain.set_fx_active(effect, True)
        chain.set_fx_depth(0)
        data = np.full((2, 1024), 0.1, np.float32)
        np.testing.assert_allclose(chain.process(data), data, atol=1e-6)
        chain.all_fx_off()
        self.assertFalse(any(chain.is_fx_active(effect) for effect in chain.fx_names))

    def test_delay_pad_produces_an_actual_delayed_impulse(self):
        chain = EffectsChain(44100, 2)
        chain.delay.mix = 1
        chain.delay.time = 512 / 44100
        chain.delay.feedback = 0
        chain.set_fx_active("delay", True)
        chain.process(np.zeros((2, 1024), np.float32))
        impulse = np.zeros((2, 1024), np.float32)
        impulse[:, 0] = 1
        output = chain.process(impulse)
        self.assertAlmostEqual(float(output[0, 0]), 0)
        self.assertAlmostEqual(float(output[0, 512]), 1)

    def test_unknown_effect_and_nonfinite_depth_are_rejected(self):
        chain = EffectsChain(44100, 2)
        with self.assertRaises(ValueError):
            chain.set_fx_active("nonexistent", True)
        with self.assertRaises(ValueError):
            chain.set_fx_depth(float("nan"))

    def test_real_mouse_hold_and_window_deactivation_release_the_pad(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        window.show()
        panel = window.mixer_widget.fx_rack
        panel.mode_combo.setCurrentIndex(panel.mode_combo.findData("hold"))
        panel.amount_knobs["A"].set_value(1)
        pad = panel.pads["reverb"]
        QTest.mousePress(pad, Qt.MouseButton.LeftButton)
        self.assertTrue(window.engine.deck_a.effects.is_fx_active("reverb"))
        QTest.mouseRelease(pad, Qt.MouseButton.LeftButton)
        self.assertFalse(window.engine.deck_a.effects.is_fx_active("reverb"))
        QTest.mousePress(pad, Qt.MouseButton.LeftButton)
        self.app.sendEvent(window, QEvent(QEvent.Type.WindowDeactivate))
        self.assertFalse(window.engine.deck_a.effects.is_fx_active("reverb"))
