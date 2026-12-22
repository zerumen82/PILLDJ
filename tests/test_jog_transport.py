import unittest

import numpy as np

from audio.deck import AudioTrack, Deck


class JogTransportTests(unittest.TestCase):
    def setUp(self):
        self.deck = Deck(44100, 256)
        self.data = np.tile(np.linspace(-0.2, 0.2, 44100, dtype="float32"), (2, 1))
        self.deck.load_track(AudioTrack(self.data, "jog-fixture.wav"))
        self.deck.seek(22050)
        self.deck.get_buffer(256)

    def test_vinyl_reads_forward_and_reverse_and_does_not_change_pitch(self):
        token = self.deck.jog_begin("vinyl")
        self.deck.jog_move(token, 0.002)
        a = self.deck.get_buffer(256)
        self.assertGreater(self.deck.position, 22050)
        self.assertTrue(np.any(a))
        self.deck.jog_move(token, -0.004)
        b = self.deck.get_buffer(256)
        self.assertLess(self.deck.position, 22050)
        self.assertTrue(np.any(b))
        self.assertEqual(self.deck.get_pitch(), 0)
        self.deck.jog_release(token)
        self.deck.get_buffer(1024)
        np.testing.assert_array_equal(self.deck.get_buffer(256), 0)
        self.assertFalse(self.deck.playing)

    def test_slip_keeps_the_underlying_timeline_while_record_is_held(self):
        self.deck.play()
        token = self.deck.jog_begin("vinyl", slip=True)
        self.deck.jog_move(token, -0.05)
        for _ in range(10):
            self.deck.get_buffer(256)
        self.assertLess(self.deck.position, 22050)
        self.deck.jog_release(token)
        self.deck.get_buffer(256)
        self.assertAlmostEqual(self.deck.position, 22050 + 11 * 256)
        self.assertTrue(self.deck.playing)

    def test_cd_nudge_is_temporary_and_times_out_even_without_mouse_release(self):
        self.deck.play()
        token = self.deck.jog_begin("cd")
        self.deck.jog_move(token, 0.1)
        self.deck.get_buffer(256)
        self.assertGreater(self.deck.position, 22050 + 256)
        for _ in range(30):
            self.deck.get_buffer(256)
        before = self.deck.position
        self.deck.get_buffer(256)
        self.assertAlmostEqual(self.deck.position - before, 256)
        self.assertEqual(self.deck.get_pitch(), 0)

    def test_new_track_and_transport_commands_invalidate_old_gesture_tokens(self):
        token = self.deck.jog_begin("vinyl", slip=True)
        self.deck.jog_move(token, -0.2)
        self.deck.get_buffer(256)
        self.deck.load_track(AudioTrack(self.data, "replacement.wav"))
        self.deck.play()
        self.deck.jog_move(token, -0.3)
        self.deck.jog_release(token)
        self.deck.get_buffer(256)
        self.assertEqual(self.deck.position, 256)
        self.assertFalse(self.deck.jogging)
        self.assertTrue(self.deck.playing)

    def test_bounds_and_stationary_touch_do_not_wrap_or_repeat_a_dc_sample(self):
        token = self.deck.jog_begin("vinyl")
        self.deck.jog_move(token, -100)
        for _ in range(24):
            self.deck.get_buffer(1024)
        self.assertEqual(self.deck.position, 0)
        np.testing.assert_array_equal(self.deck.get_buffer(1024), 0)
        self.deck.jog_move(token, 100)
        for _ in range(24):
            self.deck.get_buffer(1024)
        self.assertEqual(self.deck.position, 44099)
        self.assertTrue(np.isfinite(self.deck.get_buffer(1024)).all())

    def test_fractional_reverse_samples_match_actual_track_interpolation(self):
        self.deck._jog_settings = dict(self.deck._jog_settings, transition_ms=0)
        token = self.deck.jog_begin("vinyl")
        turns = -0.003
        self.deck.jog_move(token, turns)
        output = self.deck.get_buffer(256)
        distance = turns * 60 / self.deck._jog_settings["vinyl_rpm"] * 44100
        positions = 22050 + np.arange(256) * distance / 256
        expected = np.interp(positions, np.arange(44100), self.data[0])
        np.testing.assert_allclose(output[0], expected, atol=1e-8)
        self.assertTrue(np.all(np.diff(output[0]) < 0))

    def test_still_and_reverse_work_with_modern_and_four_stem_modes(self):
        from audio.stems import StemBank

        samples = np.stack([self.data / 4] * 4)
        self.deck.attach_stems(StemBank(samples))
        for mode in ("modern", "stems"):
            self.deck.set_eq_mode(mode)
            token = self.deck.jog_begin("vinyl")
            self.assertTrue(np.isfinite(self.deck.get_buffer(256)).all())
            self.deck.jog_move(token, -0.01)
            result = self.deck.get_buffer(256)
            self.assertTrue(np.isfinite(result).all())
            self.assertTrue(self.deck.stem_rendering)
            self.assertTrue(np.any(result))
            self.deck.jog_release(token)
            self.deck.get_buffer(256)
