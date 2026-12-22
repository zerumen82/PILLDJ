import unittest

import numpy as np

from audio.deck import AudioTrack, Deck
from audio.mixer import Mixer


class ManualMixerTests(unittest.TestCase):
    def test_curves_have_valid_gains_and_reach_the_correct_deck(self):
        mixer = Mixer()
        a = np.ones((2, 128), np.float32)
        silence = np.zeros_like(a)
        for curve in ("equal_power", "full", "cut", "scratch"):
            mixer.set_curve(curve)
            for position in np.linspace(0, 1, 21):
                result = mixer.apply(a, silence, float(position))
                self.assertTrue(np.all(np.isfinite(result)))
                self.assertGreaterEqual(float(result.min()), 0)
                self.assertLessEqual(float(result.max()), 1)
            np.testing.assert_allclose(mixer.apply(a, silence, 0), 1)
            np.testing.assert_allclose(mixer.apply(a, silence, 1), 0, atol=1e-7)
        mixer.set_curve("full")
        np.testing.assert_allclose(mixer.apply(a, a, 0.5), 2)

    def test_reverse_and_through_assignment_are_audible(self):
        mixer = Mixer()
        a = np.full((2, 32), 0.25, np.float32)
        b = np.full_like(a, 0.5)
        mixer.set_reverse(True)
        np.testing.assert_allclose(mixer.apply(a, b, 0), b)
        mixer.set_reverse(False)
        mixer.set_assignment("A", "thru")
        np.testing.assert_allclose(mixer.apply(a, b, 1), a + b)

    def test_gain_changes_are_ramped_without_instantaneous_jump(self):
        mixer = Mixer()
        a = np.ones((2, 256), np.float32)
        silence = np.zeros_like(a)
        mixer.set_crossfade(0)
        mixer.process(a, silence)
        mixer.set_crossfade(1)
        output = mixer.process(a, silence)
        self.assertAlmostEqual(float(output[0, 0]), 1)
        self.assertAlmostEqual(float(output[0, -1]), 0, places=6)
        self.assertLess(float(np.max(np.abs(np.diff(output[0])))), 0.1)

    def test_invalid_controls_are_rejected(self):
        mixer = Mixer()
        with self.assertRaises(ValueError):
            mixer.set_curve("does-not-exist")
        with self.assertRaises(ValueError):
            mixer.set_assignment("A", "unknown")
        with self.assertRaises(ValueError):
            mixer.set_crossfade(float("nan"))

    def test_deck_gain_is_separate_from_channel_fader(self):
        deck = Deck(44100, 1024)
        deck.load_track(AudioTrack(np.full((2, 4096), 0.1, np.float32), "fixture"))
        deck.set_gain_db(6)
        deck.set_volume(0.5)
        deck.play()
        np.testing.assert_allclose(
            deck.get_buffer(1024), 0.1 * 0.5 * 10 ** (6 / 20), rtol=1e-6
        )


if __name__ == "__main__":
    unittest.main()
