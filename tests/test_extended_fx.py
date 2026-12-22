"""DSP sobre muestras reales: continuidad entre bloques y asignación a slots."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication

from audio.effects import EffectsChain
from audio.engine import AudioEngine
from ui.layout import LayoutManager
from ui.main_window import MainWindow


class ExtendedFxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_new_processors_are_finite_audible_and_partition_independent(self):
        time = np.arange(12000) / 44100
        data = np.tile((0.2 * np.sin(2 * np.pi * 997 * time)).astype("float32"), (2, 1))
        for name in ("flanger", "tremolo", "gate", "crusher"):
            with self.subTest(effect=name):
                a, b = EffectsChain(44100), EffectsChain(44100)
                self.assertIn(name, a.fx_names)
                whole = getattr(a, name).process(data)
                chunks = np.concatenate(
                    [
                        getattr(b, name).process(part)
                        for part in np.array_split(data, 7, axis=1)
                    ],
                    axis=1,
                )
                np.testing.assert_allclose(whole, chunks, atol=2e-6)
                self.assertTrue(np.all(np.isfinite(whole)))
                self.assertGreater(float(np.max(np.abs(whole - data))), 0.01)

    def test_all_new_fx_off_and_zero_amount_are_dry(self):
        chain = EffectsChain(44100)
        data = np.full((2, 1024), 0.1234, np.float32)
        chain.configure_fx(("flanger", "tremolo", "gate", "crusher"), 0)
        np.testing.assert_allclose(chain.process(data), data, atol=1e-6)

    def test_reassigning_a_slot_uses_new_effect_and_releases_old_holds(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        rack = window.mixer_widget.fx_rack
        rack.mode_combo.setCurrentIndex(rack.mode_combo.findData("hold"))
        rack.amount_knobs["A"].set_value(1)
        rack.handle_button(0, True, "hardware")
        self.assertIn("delay", rack.selected)
        rack.assign_effect(0, "flanger")
        rack.handle_button(0, False, "hardware")
        self.assertFalse(rack.selected)
        rack.amount_knobs["A"].set_value(1)
        rack.handle_button(0, True, "hardware")
        self.assertTrue(window.engine.deck_a.effects.is_fx_active("flanger"))
        self.assertEqual(window.engine.deck_b.effects.fx_depth, 0)
        rack.handle_button(0, False, "hardware")
        self.assertFalse(rack.selected)

    def test_duplicate_assignment_swaps_slots_and_invalid_assignment_is_rejected(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        rack = window.mixer_widget.fx_rack
        rack.assign_effect(0, "reverb")
        self.assertEqual(rack.assignments[:2], ["reverb", "delay"])
        self.assertEqual(len(set(rack.assignments)), 4)
        with self.assertRaises(ValueError):
            rack.assign_effect(0, "missing")
        with self.assertRaises(ValueError):
            rack.assign_effect(4, "flanger")

    def test_assignments_restore_from_real_qsettings_file(self):
        with tempfile.TemporaryDirectory(prefix="pilldj-fx-settings-") as temp:
            settings = QSettings(
                str(Path(temp) / "settings.ini"), QSettings.Format.IniFormat
            )
            layout = LayoutManager(settings=settings)
            a, b = MainWindow(AudioEngine()), MainWindow(AudioEngine())
            self.addCleanup(a.close)
            self.addCleanup(b.close)
            a.mixer_widget.fx_rack.assign_effect(2, "tremolo")
            layout.save(a)
            settings.sync()
            layout.restore(b)
            self.assertEqual(
                b.mixer_widget.fx_rack.assignments, a.mixer_widget.fx_rack.assignments
            )
            self.assertEqual(
                [box.currentData() for box in b.mixer_widget.fx_rack.assignment_combos],
                a.mixer_widget.fx_rack.assignments,
            )
