"""Sampler de archivos decodificados reales, límites y comandos sin I/O."""

import unittest
from copy import deepcopy

import numpy as np

from audio.deck import AudioTrack
from audio.engine import AudioEngine
from audio.performance import SamplerBank
from utils.config import get_config


class SamplerTests(unittest.TestCase):
    def setUp(self):
        self.bank = SamplerBank(1000, 2)
        self.samples = np.tile(np.linspace(-0.1, 0.1, 100, dtype=np.float32), (2, 1))
        self.samples.setflags(write=False)
        self.track = AudioTrack(self.samples, "sample-fixture.wav")

    def test_trigger_renders_real_sample_and_stops_at_end(self):
        self.bank.load(0, self.track)
        self.bank.trigger(0)
        output = self.bank.get_buffer(128)
        self.assertGreater(float(np.max(np.abs(output[:, 20:80]))), 0)
        np.testing.assert_array_equal(output[:, 100:], 0)
        self.assertEqual(self.bank.active_slots, frozenset())
        np.testing.assert_array_equal(self.bank.get_buffer(128), 0)

    def test_trigger_restarts_a_voice_and_slots_mix_independently(self):
        self.bank.load(0, self.track)
        self.bank.load(1, self.track)
        self.bank.trigger(0)
        first = self.bank.get_buffer(40)
        self.bank.trigger(0)
        self.bank.trigger(1)
        doubled = self.bank.get_buffer(40)
        np.testing.assert_allclose(doubled, first * 2)
        self.assertEqual(self.bank.active_slots, frozenset({0, 1}))

    def test_unload_stops_the_old_voice_and_late_trigger_does_not_play_new_file(self):
        self.bank.load(0, self.track)
        self.bank.trigger(0)
        self.bank.unload(0)
        self.bank.get_buffer(10)
        self.assertEqual(self.bank.active_slots, frozenset())
        self.assertIsNone(self.bank.samples[0])
        np.testing.assert_array_equal(self.bank.get_buffer(10), 0)

    def test_stop_all_silences_every_voice_without_unloading(self):
        self.bank.load(7, self.track)
        self.bank.trigger(7)
        self.bank.get_buffer(10)
        self.bank.stop_all()
        np.testing.assert_array_equal(self.bank.get_buffer(10), 0)
        self.assertIs(self.bank.samples[7], self.track)

    def test_empty_slots_are_silent_and_invalid_slots_are_rejected(self):
        self.assertFalse(self.bank.trigger(3))
        for slot in (-1, 8):
            with self.assertRaises(ValueError):
                self.bank.load(slot, self.track)

    def test_nonfinite_or_mutable_or_wrong_channel_samples_are_rejected(self):
        for data in (
            np.ones((2, 20), np.float32),
            np.full((2, 20), np.nan, np.float32),
            np.ones((1, 20), np.float32),
        ):
            if not np.isfinite(data).all() or data.shape[0] != 2:
                data.setflags(write=False)
            with self.assertRaises(ValueError):
                self.bank.load(0, AudioTrack(data, "invalid.wav"))

    def test_duration_and_memory_limits_are_enforced_before_publication(self):
        settings = deepcopy(get_config()["performance"])
        settings["sample_max_seconds"] = 0.05
        bank = SamplerBank(1000, 2, settings)
        with self.assertRaises(ValueError):
            bank.load(0, self.track)
        settings["sample_max_seconds"] = 1
        settings["sample_bank_max_mb"] = 0.0001
        with self.assertRaises(ValueError):
            bank.load(0, self.track)
        self.assertIsNone(bank.samples[0])

    def test_sampler_reaches_master_independently_of_deck_and_crossfader(self):
        engine = AudioEngine(sample_rate=1000, block_size=128)
        engine.deck_b.set_volume(0)
        engine.mixer.set_crossfade(0)
        engine.deck_b.sampler.load(0, self.track)
        engine.deck_b.sampler.trigger(0)
        engine._running = True
        output = np.zeros((128, 2), np.float32)
        engine._callback(output, 128, None, None)
        self.assertGreater(float(np.max(np.abs(output))), 0.03)
        self.assertFalse(engine.deck_b.playing)
