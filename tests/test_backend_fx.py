"""Reglas del rack ejecutadas sin Qt y sobre procesadores de audio reales."""

import tempfile
import unittest
from pathlib import Path

import numpy as np

from audio.engine import AudioEngine
from backend.service import BackendService
from utils.hotcues import HotCueStore


class BackendFxTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pilldj-fx-service-")
        self.addCleanup(folder.cleanup)
        self.backend = BackendService(AudioEngine(), HotCueStore(Path(folder.name)))
        self.addCleanup(self.backend.close)
        self.fx = self.backend.fx

    def test_select_and_amount_change_real_processing_without_touching_other_bypass(
        self,
    ):
        a, b = self.backend.engine.deck_a.effects, self.backend.engine.deck_b.effects
        b.bypass = True
        self.fx.set_amount("A", 1)
        self.assertTrue(b.bypass)
        self.fx.set_selected("lpf", True)
        source = np.tile(
            np.sin(2 * np.pi * 10000 * np.arange(8192) / 44100), (2, 1)
        ).astype(np.float32)
        wet = a.process(source)
        self.assertLess(float(np.sqrt(np.mean(wet[:, 4096:] ** 2))), 0.05)
        self.assertEqual(b.fx_depth, 0)
        self.fx.all_off()
        self.assertEqual(self.fx.snapshot()["amounts"], {"A": 0.5, "B": 0.5})
        self.assertFalse(any(a.is_fx_active(name) for name in a.fx_names))

    def test_hold_owners_and_stale_release_after_reassignment(self):
        self.fx.set_mode("hold")
        self.fx.set_amount("A", 1)
        first = self.fx.button(0, True, "midi:one")
        second = self.fx.button(0, True, "rpc:two")
        self.fx.button(0, False, "midi:one", first)
        self.assertIn("delay", self.fx.snapshot()["selected"])
        self.fx.release_owner("rpc:two")
        self.assertNotIn("delay", self.fx.snapshot()["selected"])
        self.fx.assign_effect(0, "flanger")
        newer = self.fx.button(0, True, "rpc:two")
        self.fx.button(0, False, "rpc:two", second)
        self.assertIn("flanger", self.fx.snapshot()["selected"])
        self.fx.button(0, False, "rpc:two", newer)
        self.assertNotIn("flanger", self.fx.snapshot()["selected"])

    def test_assignment_swap_and_invalid_input_preserve_real_state(self):
        self.fx.assign_effect(0, "reverb")
        self.assertEqual(self.fx.snapshot()["assignments"][:2], ["reverb", "delay"])
        before = self.fx.snapshot()
        for operation in (
            lambda: self.fx.assign_effect(True, "reverb"),
            lambda: self.fx.set_amount("A", float("nan")),
            lambda: self.fx.set_mode("fake"),
        ):
            with self.assertRaises(ValueError):
                operation()
        self.assertEqual(self.fx.snapshot(), before)
