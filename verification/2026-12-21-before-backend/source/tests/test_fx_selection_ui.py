"""Selección directa visible de FX; conservar botones y estado DSP real."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtWidgets import QApplication

from audio.engine import AudioEngine
from ui.main_window import MainWindow
from utils.config import get_config


class FxSelectionUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow(AudioEngine())
        self.addCleanup(self.window.close)
        self.rack = self.window.mixer_widget.fx_rack

    def test_selecting_effect_in_its_slot_changes_the_real_processor(self):
        combo = self.rack.assignment_combos[0]
        combo.setCurrentIndex(combo.findData("flanger"))
        self.rack.slot_buttons[0].click()
        self.rack.amount_knobs["A"].set_value(1)
        self.assertEqual(self.rack.assignments[0], "flanger")
        self.assertTrue(self.window.engine.deck_a.effects.is_fx_active("flanger"))
        self.assertFalse(self.window.engine.deck_a.effects.is_fx_active("delay"))

    def test_duplicate_selection_updates_both_selectors_and_releases_old_holds(self):
        self.rack.mode_combo.setCurrentIndex(self.rack.mode_combo.findData("hold"))
        self.rack.handle_button(0, True, "hardware")
        combo = self.rack.assignment_combos[0]
        combo.setCurrentIndex(combo.findData("reverb"))
        self.assertEqual(self.rack.assignments[:2], ["reverb", "delay"])
        self.assertEqual(
            [box.currentData() for box in self.rack.assignment_combos],
            self.rack.assignments,
        )
        self.rack.handle_button(0, False, "hardware")
        self.assertFalse(self.rack.selected)
        self.assertEqual(self.rack.amount_knobs["A"].get_value(), 0.5)

    def test_wheel_over_closed_selector_does_not_change_live_assignment(self):
        combo = self.rack.assignment_combos[0]
        original = list(self.rack.assignments)
        event = QWheelEvent(
            QPointF(5, 5),
            QPointF(5, 5),
            QPoint(),
            QPoint(0, -120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        self.app.sendEvent(combo, event)
        self.assertEqual(self.rack.assignments, original)

    def test_cue_colors_follow_real_record_and_delete_state(self):
        widget = self.window.deck_a_widget
        import numpy as np

        from audio.deck import AudioTrack

        data = np.zeros((2, 4096), np.float32)
        data.setflags(write=False)
        widget.deck.load_track(AudioTrack(data, "cue-colors-fixture.wav"))
        widget.deck.get_buffer(0)
        widget.performance_pads.pads[0].click()
        widget.deck.get_buffer(0)
        widget.performance_pads.refresh()
        pad = widget.performance_pads.pads[0]
        self.assertTrue(pad.property("stored"))
        self.assertEqual(
            pad.property("accentKey"), get_config()["performance"]["hotcue_colors"][0]
        )
        widget.performance_pads.shift_button.click()
        pad.click()
        widget.deck.get_buffer(0)
        widget.performance_pads.refresh()
        self.assertFalse(pad.property("stored"))
