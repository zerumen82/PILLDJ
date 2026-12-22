"""Encoder de loop fijo independiente de los pads Loop Roll."""

import unittest

import numpy as np

from audio.deck import AudioTrack, Deck
from utils.config import get_config


class AutoloopTests(unittest.TestCase):
    def setUp(self):
        self.deck = Deck(1000, 64)
        data = np.tile(np.linspace(-0.2, 0.2, 40000, dtype=np.float32), (2, 1))
        data.setflags(write=False)
        self.track = AudioTrack(data, "autoloop-fixture.wav")
        self.deck.load_track(self.track)
        self.deck.set_beat_times(np.arange(0, 40, 0.25))
        self.deck.get_buffer(0)

    def test_push_toggles_last_size_and_rotation_halves_or_doubles(self):
        self.deck.set_autoloop_beats(4)
        self.deck.get_buffer(0)
        self.assertTrue(self.deck.autoloop_toggle())
        self.deck.play()
        self.deck.get_buffer(150)
        self.assertEqual(self.deck.loop_region, (0.0, 1000.0))
        self.deck.autoloop_step(1)
        self.deck.get_buffer(0)
        self.assertEqual(self.deck.loop_region, (0.0, 2000.0))
        self.assertEqual(self.deck.get_position_frames(), 150)
        self.deck.autoloop_toggle()
        self.deck.get_buffer(0)
        self.assertIsNone(self.deck.loop_region)
        self.assertEqual(self.deck.autoloop_beats, 8)
        self.deck.autoloop_toggle()
        self.deck.get_buffer(0)
        self.assertEqual(self.deck.loop_length_beats, 8)

    def test_size_selection_reaches_32_beats_and_clamps_at_both_ends(self):
        self.deck.autoloop_step(100)
        self.deck.get_buffer(0)
        self.assertEqual(self.deck.autoloop_beats, 32)
        self.deck.autoloop_toggle()
        self.deck.get_buffer(0)
        self.assertEqual(self.deck.loop_region, (0.0, 8000.0))
        self.deck.autoloop_step(-100)
        self.deck.get_buffer(0)
        self.assertEqual(
            self.deck.autoloop_beats,
            get_config()["performance"]["autoloop_sizes_beats"][0],
        )

    def test_last_fixed_size_survives_exit_and_track_change_but_roll_does_not_change_it(
        self,
    ):
        self.deck.loop_beats(2)
        self.deck.play()
        self.deck.get_buffer(64)
        self.assertEqual(self.deck.autoloop_beats, 2)
        token = self.deck.roll_press(0)
        self.deck.get_buffer(64)
        self.deck.roll_release(token)
        self.deck.get_buffer(0)
        self.assertEqual(self.deck.autoloop_beats, 2)
        self.deck.load_track(self.track)
        self.deck.get_buffer(0)
        self.assertIsNone(self.deck.loop_region)
        self.assertEqual(self.deck.autoloop_beats, 2)

    def test_auto_loop_replaces_roll_and_ignores_its_old_release(self):
        self.deck.play()
        token = self.deck.roll_press(3)
        self.deck.get_buffer(300)
        self.deck.autoloop_toggle()
        self.deck.roll_release(token)
        self.deck.get_buffer(0)
        self.assertFalse(self.deck.rolling)
        self.assertEqual(self.deck.loop_region[0], 250)

    def test_resize_outside_detected_coverage_preserves_actual_active_loop(self):
        self.deck.seek(38000)
        self.deck.get_buffer(0)
        self.deck.loop_beats(1)
        self.deck.get_buffer(0)
        region = self.deck.loop_region
        self.deck.autoloop_step(5)
        self.deck.get_buffer(0)
        self.assertEqual(self.deck.loop_region, region)
        self.assertEqual(self.deck.autoloop_beats, 1)

    def test_size_can_be_selected_without_track_but_push_never_invents_beats(self):
        empty = Deck(1000, 64)
        empty.set_autoloop_beats(32)
        empty.get_buffer(0)
        self.assertEqual(empty.autoloop_beats, 32)
        self.assertFalse(empty.autoloop_toggle())
        with self.assertRaises(ValueError):
            empty.set_autoloop_beats(float("nan"))
        with self.assertRaises(ValueError):
            empty.autoloop_step(0.5)


if __name__ == "__main__":
    unittest.main()
