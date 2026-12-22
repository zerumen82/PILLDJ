import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from audio.deck import AudioTrack
from audio.engine import AudioEngine
from ui.main_window import MainWindow


class InpulseUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow(AudioEngine())
        self.addCleanup(self.window.close)
        self.window.show()
        self.a = self.window.deck_a_widget
        data = np.tile(np.linspace(-0.2, 0.2, 4096, dtype="float32"), (2, 1))
        self.a.deck.load_track(AudioTrack(data, "cue-ui.wav"))
        self.a._poll()
        self.panel = self.a.performance_pads

    def test_sixteen_performance_pads_are_separate_from_four_central_fx(self):
        self.assertEqual(len(self.panel.pads), 8)
        self.assertEqual(len(self.window.deck_b_widget.performance_pads.pads), 8)
        rack = self.window.mixer_widget.fx_rack
        self.assertEqual(len(rack.pads), 4)
        self.assertTrue(self.window.mixer_widget.isAncestorOf(rack))
        self.assertFalse(self.a.isAncestorOf(rack))

    def test_mouse_records_cue_and_shift_really_deletes_it(self):
        self.a.deck.seek(700)
        QTest.mouseClick(self.panel.pads[0], Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(128)
        self.a._poll()
        self.assertEqual(self.a.deck.hotcues[0], 700)
        self.assertTrue(self.panel.pads[0].property("stored"))
        self.assertEqual(self.window.engine.deck_b.hotcues, (None,) * 8)
        QTest.mouseClick(self.panel.shift_button, Qt.MouseButton.LeftButton)
        self.assertTrue(self.panel.shift_button.isChecked())
        QTest.mouseClick(self.panel.pads[0], Qt.MouseButton.LeftButton)
        self.assertFalse(self.panel.shift_button.isChecked())
        self.a.deck.get_buffer(128)
        self.a._poll()
        self.assertIsNone(self.a.deck.hotcues[0])
        self.assertFalse(self.panel.pads[0].property("stored"))

    def test_deactivation_releases_paused_hotcue_audition(self):
        QTest.mouseClick(self.panel.pads[1], Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(128)
        QTest.mousePress(self.panel.pads[1], Qt.MouseButton.LeftButton)
        output = self.a.deck.get_buffer(128)
        self.assertTrue(np.any(output))
        self.assertTrue(self.a.deck.playing)
        self.app.sendEvent(self.window, QEvent(QEvent.Type.WindowDeactivate))
        np.testing.assert_array_equal(self.a.deck.get_buffer(128), 0)
        self.assertFalse(self.a.deck.playing)

    def test_central_selector_has_independent_audio_amount_for_each_deck(self):
        rack = self.window.mixer_widget.fx_rack
        rack.amount_knobs["A"].set_value(1)
        rack.pads["lpf"].click()
        a, b = self.window.engine.deck_a.effects, self.window.engine.deck_b.effects
        self.assertTrue(a.is_fx_active("lpf"))
        self.assertEqual(a.fx_depth, 1)
        self.assertEqual(b.fx_depth, 0)
        source = np.full((2, 1024), 0.1, np.float32)
        np.testing.assert_allclose(b.process(source), source, atol=1e-6)
        rack.off_button.click()
        self.assertEqual(rack.selected, frozenset())
        self.assertEqual(rack.amount_knobs["A"].get_value(), 0.5)
        self.assertFalse(any(a.is_fx_active(name) for name in a.fx_names))

    def test_turning_a_knob_does_not_remove_bypass_from_the_other_deck(self):
        rack = self.window.mixer_widget.fx_rack
        self.window.engine.deck_b.effects.bypass = True
        rack.amount_knobs["A"].set_value(0.9)
        self.assertTrue(self.window.engine.deck_b.effects.bypass)

    def test_play_pause_button_toggles_and_latches_hotcue_audition(self):
        self.a.play_btn.click()
        self.a.deck.get_buffer(128)
        self.assertTrue(self.a.deck.playing)
        self.a.play_btn.click()
        self.a.deck.get_buffer(128)
        self.assertFalse(self.a.deck.playing)
        self.a.deck.seek(700)
        self.panel.pads[0].click()
        self.a.deck.get_buffer(128)
        QTest.mousePress(self.panel.pads[0], Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(128)
        self.assertTrue(self.a.deck.auditioning)
        self.a.play_btn.click()
        QTest.mouseRelease(self.panel.pads[0], Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(128)
        self.assertTrue(self.a.deck.playing)
        self.assertFalse(self.a.deck.auditioning)

    def test_window_deactivation_clears_the_mouse_shift_modifier(self):
        QTest.mouseClick(self.panel.shift_button, Qt.MouseButton.LeftButton)
        self.assertTrue(self.panel.shift_button.isChecked())
        self.app.sendEvent(self.window, QEvent(QEvent.Type.WindowDeactivate))
        self.assertFalse(self.panel.shift_button.isChecked())
        self.panel.pads[1].click()
        self.a.deck.get_buffer(128)
        self.assertIsNotNone(self.a.deck.hotcues[1])
