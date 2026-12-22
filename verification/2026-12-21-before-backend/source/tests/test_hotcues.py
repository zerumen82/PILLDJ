import unittest

import numpy as np

from audio.deck import AudioTrack, Deck


class HotCueTests(unittest.TestCase):
    def setUp(self):
        self.deck = Deck(44100, 128)
        samples = np.linspace(-0.2, 0.2, 4096, dtype="float32")
        self.data = np.tile(samples, (2, 1))
        self.deck.load_track(AudioTrack(self.data, "cue-test.wav"))

    def mark(self, slot, frame):
        self.deck.seek(frame)
        token = self.deck.hotcue_press(slot)
        self.deck.hotcue_release(token)
        self.deck.get_buffer(128)

    def test_empty_pad_records_render_position_without_starting_playback(self):
        self.mark(7, 321)
        self.assertEqual(len(self.deck.hotcues), 8)
        self.assertEqual(self.deck.hotcues[7], 321)
        self.assertFalse(self.deck.playing)

    def test_saved_pad_jumps_and_keeps_playing_after_release(self):
        self.mark(0, 100)
        self.deck.play()
        self.deck.seek(2000)
        token = self.deck.hotcue_press(0)
        np.testing.assert_array_equal(self.deck.get_buffer(128), self.data[:, 100:228])
        self.deck.hotcue_release(token)
        self.deck.get_buffer(128)
        self.assertTrue(self.deck.playing)
        self.assertEqual(self.deck.get_position_frames(), 356)

    def test_paused_pad_auditions_only_while_held_and_returns_to_cue(self):
        self.mark(2, 700)
        self.deck.seek(2000)
        token = self.deck.hotcue_press(2)
        np.testing.assert_array_equal(self.deck.get_buffer(128), self.data[:, 700:828])
        self.deck.hotcue_release(token)
        np.testing.assert_array_equal(self.deck.get_buffer(128), 0)
        self.assertEqual(self.deck.get_position_frames(), 700)

    def test_play_takes_over_audition_and_old_releases_do_not_stop_it(self):
        self.mark(1, 200)
        token = self.deck.hotcue_press(1)
        self.deck.get_buffer(128)
        self.deck.play()
        self.deck.hotcue_release(token)
        self.deck.get_buffer(128)
        self.assertTrue(self.deck.playing)

    def test_old_pad_release_cannot_stop_a_newer_audition_or_track(self):
        self.mark(0, 100)
        self.mark(1, 500)
        first = self.deck.hotcue_press(0)
        self.deck.get_buffer(128)
        second = self.deck.hotcue_press(1)
        self.deck.hotcue_release(first)
        self.deck.get_buffer(128)
        self.assertTrue(self.deck.playing)
        self.deck.load_track(AudioTrack(self.data, "new.wav"))
        self.deck.play()
        self.deck.hotcue_release(second)
        self.deck.get_buffer(128)
        self.assertTrue(self.deck.playing)
        self.assertEqual(self.deck.hotcues, (None,) * 8)

    def test_shift_clear_preserves_playing_and_rejects_invalid_slot(self):
        self.mark(3, 500)
        self.deck.play()
        self.deck.hotcue_press(3, clear=True)
        self.deck.get_buffer(128)
        self.assertIsNone(self.deck.hotcues[3])
        self.assertTrue(self.deck.playing)
        for slot in (-1, 8):
            with self.assertRaises(ValueError):
                self.deck.hotcue_press(slot)

    def test_seek_cancels_temporary_playback_without_latching_it(self):
        self.mark(0, 100)
        token = self.deck.hotcue_press(0)
        self.deck.get_buffer(128)
        self.deck.seek(2000)
        self.deck.hotcue_release(token)
        np.testing.assert_array_equal(self.deck.get_buffer(128), 0)
        self.assertEqual(self.deck.get_position_frames(), 2000)

    def test_clearing_an_auditioned_point_does_not_leave_audio_running(self):
        self.mark(0, 100)
        token = self.deck.hotcue_press(0)
        self.deck.get_buffer(128)
        self.deck.hotcue_press(0, clear=True)
        self.deck.hotcue_release(token)
        np.testing.assert_array_equal(self.deck.get_buffer(128), 0)
        self.assertIsNone(self.deck.hotcues[0])
