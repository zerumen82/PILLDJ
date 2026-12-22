"""Gestos y sampler del backend: resultados reales sin event loop Qt."""

import tempfile
import time
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from audio.deck import AudioTrack
from audio.engine import AudioEngine
from backend.service import BackendService
from utils.hotcues import HotCueStore


class BackendPerformanceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pilldj-performance-service-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.backend = BackendService(AudioEngine(), HotCueStore(self.root / "cues"))
        self.addCleanup(self.backend.close)
        self.deck = self.backend.engine.deck_a
        samples = np.tile(
            0.1 * np.sin(2 * np.pi * 440 * np.arange(441000) / 44100), (2, 1)
        ).astype(np.float32)
        self.deck.load_track(AudioTrack(samples, "labeled-performance-fixture.wav"))
        self.deck.set_beat_times(np.arange(0, 10, 0.5))
        self.deck.get_buffer(0)
        self.performance = self.backend.decks["A"].performance

    def test_hotcue_owner_release_cannot_end_a_newer_gesture(self):
        self.deck.seek(500)
        self.performance.pad_press(0, "mouse")
        self.deck.get_buffer(0)
        self.performance.release_owner("mouse")
        self.deck.get_buffer(0)
        old = self.performance.pad_press(0, "rpc:one")["gesture_id"]
        self.deck.get_buffer(10)
        self.assertTrue(self.deck.auditioning)
        new = self.performance.pad_press(0, "rpc:one")["gesture_id"]
        self.performance.pad_release(0, "rpc:one", old)
        self.deck.get_buffer(10)
        self.assertTrue(self.deck.auditioning)
        self.performance.pad_release(0, "rpc:one", new)
        self.deck.get_buffer(0)
        self.assertFalse(self.deck.playing)

    def test_roll_and_slicer_release_restore_real_timeline(self):
        self.deck.play()
        self.deck.get_buffer(0)
        for bank, property_name in (("loop", "rolling"), ("slicer", "slicing")):
            self.performance.set_bank(bank)
            self.performance.pad_press(2, "mouse")
            self.deck.get_buffer(512)
            self.assertTrue(getattr(self.deck, property_name))
            self.performance.release_owner("mouse")
            self.deck.get_buffer(0)
            self.assertFalse(getattr(self.deck, property_name))
        self.assertEqual(self.deck.position, 1024)

    def test_jog_and_nudge_expire_without_qt_and_release_is_scoped(self):
        first = self.performance.jog_begin("rpc:one")
        self.performance.jog_move("rpc:one", -0.01, first)
        self.deck.get_buffer(256)
        self.assertTrue(self.deck.jogging)
        self.performance.release_owner("mouse")
        self.deck.get_buffer(256)
        self.assertTrue(self.deck.jogging)
        self.performance.release_owner("rpc:one")
        self.performance.controller_jog(
            "midi:test", dict(action="jog_move", delta=1, ticks_per_turn=100)
        )
        self.deck.get_buffer(256)
        self.assertTrue(self.deck.jogging)
        time.sleep(0.2)
        self.deck.get_buffer(256)
        self.assertFalse(self.deck.jogging)

    def test_sampler_load_and_clear_are_applied_without_qt_polling(self):
        path = self.root / "sample.wav"
        sf.write(path, 0.1 * np.sin(2 * np.pi * 440 * np.arange(4410) / 44100), 44100)
        self.performance.load_sample(0, str(path))
        deadline = time.perf_counter() + 5
        while self.deck.sampler.samples[0] is None and time.perf_counter() < deadline:
            time.sleep(0.01)
        self.assertIsNotNone(self.deck.sampler.samples[0])
        self.performance.set_bank("sampler")
        self.performance.pad_press(0, "rpc:one")
        self.backend.engine._running = True
        output = np.zeros((512, 2), np.float32)
        self.backend.engine._callback(output, 512, None, None)
        self.assertGreater(float(np.max(np.abs(output))), 0.01)
        self.performance.clear_sample(0)
        self.assertIsNone(self.deck.sampler.samples[0])
