import unittest

import numpy as np
from scipy.signal import sosfilt

from audio.effects import EQ3Band


class EqualizerModeTests(unittest.TestCase):
    def test_equalizer_stream_matches_independent_full_filter_reference(self):
        rng = np.random.default_rng(42)
        samples = rng.standard_normal((2, 4096)).astype(np.float32) * 0.1
        for mode, bands in (
            ("traditional", ("low", "mid", "high")),
            ("four_band", ("low", "low_mid", "high_mid", "high")),
        ):
            eq = EQ3Band(44100)
            eq.set_mode(mode)
            for band, gain in zip(bands, (6, -9, 3, -6)):
                eq.set_band(band, gain)
            sos = np.concatenate([filter_.sos for filter_ in eq._filters])
            expected = sosfilt(sos, samples, axis=1)
            output = np.concatenate(
                [
                    eq.process(samples[:, start : start + 256])
                    for start in range(0, 4096, 256)
                ],
                axis=1,
            )
            np.testing.assert_allclose(output, expected, atol=1e-6)

    def test_isolator_neutral_reconstructs_and_all_kills_are_silent(self):
        samples = (
            np.random.default_rng(42).standard_normal((2, 4096)).astype(np.float32)
        )
        eq = EQ3Band(44100)
        eq.set_mode("isolator")
        np.testing.assert_allclose(eq.process(samples), samples, atol=1e-6)
        for band in ("low", "mid", "high"):
            eq.set_band(band, -24)
        np.testing.assert_array_equal(eq.process(samples), 0)

    def test_isolator_low_kill_attenuates_a_real_low_tone(self):
        samples = np.sin(2 * np.pi * 60 * np.arange(44100) / 44100).astype(np.float32)
        samples = np.tile(samples, (2, 1))
        eq = EQ3Band(44100)
        eq.set_mode("isolator")
        eq.set_band("low", -24)
        output = eq.process(samples)[:, 4096:]
        self.assertLess(float(np.sqrt(np.mean(output**2))), 0.3)

    def test_four_band_has_independent_mid_controls(self):
        eq = EQ3Band(44100)
        eq.set_mode("four_band")
        eq.set_band("low_mid", 12)
        eq.set_band("high_mid", -6)
        self.assertEqual(eq.low_mid_db, 12)
        self.assertEqual(eq.high_mid_db, -6)
        signal = np.tile(
            np.sin(2 * np.pi * 500 * np.arange(8192) / 44100), (2, 1)
        ).astype(np.float32)
        output = eq.process(signal)
        self.assertTrue(np.all(np.isfinite(output)))
        self.assertGreater(float(np.sqrt(np.mean(output[:, 2048:] ** 2))), 1)

    def test_unsupported_stems_mode_is_not_claimed_available(self):
        eq = EQ3Band(44100)
        with self.assertRaises(ValueError):
            eq.set_mode("stems")


if __name__ == "__main__":
    unittest.main()
