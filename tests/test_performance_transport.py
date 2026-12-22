"""Posición y muestras reales de loops y Slicer; sin dispositivo físico."""

import unittest

import numpy as np

from audio.deck import AudioTrack, Deck
from audio.engine import AudioEngine


class PerformanceTransportTests(unittest.TestCase):
    def setUp(self):
        self.deck = Deck(1000, 64)
        self.data = np.tile(np.linspace(-0.2, 0.2, 5000, dtype=np.float32), (2, 1))
        self.data.setflags(write=False)
        self.deck.load_track(AudioTrack(self.data, "performance-fixture.wav"))
        self.deck.set_beat_times(np.arange(0, 5, 0.25))
        self.deck.get_buffer(0)

    def test_auto_loop_wraps_many_times_inside_one_buffer(self):
        self.deck.seek(300)
        self.deck.get_buffer(0)
        self.deck.play()
        self.assertTrue(self.deck.loop_beats(1))
        output = self.deck.get_buffer(600)
        self.assertEqual(self.deck.loop_region, (250.0, 500.0))
        self.assertEqual(self.deck.get_position_frames(), 350)
        np.testing.assert_array_equal(output[:, 100:140], output[:, 350:390])
        self.assertTrue(self.deck.playing)

    def test_roll_repeats_audio_and_release_restores_the_running_timeline(self):
        self.deck.seek(300)
        self.deck.get_buffer(0)
        self.deck.play()
        token = self.deck.roll_press(3)
        output = self.deck.get_buffer(600)
        self.assertTrue(self.deck.rolling)
        self.assertEqual(self.deck.roll_slot, 3)
        self.assertIsNone(self.deck.loop_region)
        np.testing.assert_array_equal(output[:, 20:80], output[:, 270:330])
        self.deck.roll_release(token)
        self.deck.get_buffer(0)
        self.assertFalse(self.deck.rolling)
        self.assertEqual(self.deck.get_position_frames(), 900)
        self.assertTrue(self.deck.playing)

    def test_roll_changes_size_without_resetting_timeline_or_accepting_old_release(
        self,
    ):
        self.deck.seek(300)
        self.deck.get_buffer(0)
        self.deck.play()
        first = self.deck.roll_press(3)
        self.deck.get_buffer(60)
        second = self.deck.roll_press(2)
        self.deck.roll_release(first)
        self.deck.set_pitch(12)
        self.deck.get_buffer(80)
        self.assertTrue(self.deck.rolling)
        self.assertEqual(self.deck.roll_slot, 2)
        self.deck.roll_release(second)
        self.deck.get_buffer(0)
        self.assertEqual(self.deck.get_position_frames(), 520)

    def test_roll_and_slicer_replace_each_other_without_old_release_interference(self):
        self.deck.play()
        first = self.deck.roll_press(3)
        self.deck.get_buffer(100)
        second = self.deck.slicer_press(2)
        self.deck.roll_release(first)
        self.deck.get_buffer(100)
        self.assertTrue(self.deck.slicing)
        self.assertFalse(self.deck.rolling)
        third = self.deck.roll_press(1)
        self.deck.slicer_release(second)
        self.deck.get_buffer(100)
        self.assertTrue(self.deck.rolling)
        self.deck.roll_release(third)
        self.deck.get_buffer(0)
        self.assertEqual(self.deck.get_position_frames(), 300)

    def test_roll_requires_playback_and_detected_region(self):
        self.assertIsNone(self.deck.roll_press(3))
        self.deck.seek(4800)
        self.deck.play()
        self.deck.get_buffer(0)
        self.assertIsNone(self.deck.roll_press(3))

    def test_transport_changes_cancel_roll_without_leaking_old_track_audio(self):
        for action in ("pause", "seek", "jog", "load"):
            with self.subTest(action=action):
                self.setUp()
                self.deck.play()
                token = self.deck.roll_press(3)
                self.deck.get_buffer(64)
                if action == "pause":
                    self.deck.pause()
                elif action == "seek":
                    self.deck.seek(2000)
                elif action == "jog":
                    self.deck.jog_begin("vinyl")
                else:
                    self.deck.load_track(AudioTrack(self.data, "replacement.wav"))
                self.deck.roll_release(token)
                output = self.deck.get_buffer(64)
                self.assertFalse(self.deck.rolling)
                if action in ("pause", "load"):
                    np.testing.assert_array_equal(output, 0)

    def test_manual_in_out_uses_render_position_and_exit_continues(self):
        self.deck.seek(100)
        self.deck.loop_in()
        self.deck.play()
        self.deck.get_buffer(100)
        self.deck.loop_out()
        self.deck.get_buffer(150)
        self.assertEqual(self.deck.loop_region, (100.0, 200.0))
        self.assertEqual(self.deck.get_position_frames(), 150)
        self.deck.loop_exit()
        self.deck.get_buffer(100)
        self.assertIsNone(self.deck.loop_region)
        self.assertEqual(self.deck.get_position_frames(), 250)

    def test_auto_loop_does_not_extrapolate_outside_analyzed_beats(self):
        self.deck.seek(4800)
        self.deck.get_buffer(0)
        self.assertFalse(self.deck.loop_beats(4))
        self.deck.get_buffer(64)
        self.assertIsNone(self.deck.loop_region)

    def test_loop_uses_pitch_without_changing_loop_bounds(self):
        self.deck.seek(300)
        self.deck.get_buffer(0)
        self.deck.loop_beats(1)
        self.deck.set_pitch(12)
        self.deck.play()
        self.deck.get_buffer(150)
        self.assertEqual(self.deck.get_position_frames(), 300)
        self.assertEqual(self.deck.loop_region, (250.0, 500.0))

    def test_seek_and_new_track_cancel_loop(self):
        self.deck.loop_beats(1)
        self.deck.get_buffer(0)
        self.deck.seek(2000)
        self.deck.get_buffer(0)
        self.assertIsNone(self.deck.loop_region)
        self.deck.loop_beats(1)
        self.deck.get_buffer(0)
        self.deck.load_track(AudioTrack(self.data, "new-fixture.wav"))
        self.deck.get_buffer(0)
        self.assertIsNone(self.deck.loop_region)

    def test_same_loop_length_pad_toggles_the_loop_off(self):
        self.deck.loop_beats(2)
        self.deck.get_buffer(0)
        self.assertIsNotNone(self.deck.loop_region)
        self.deck.loop_beats(2)
        self.deck.get_buffer(0)
        self.assertIsNone(self.deck.loop_region)

    def test_slicer_plays_selected_beat_then_restores_underlying_timeline(self):
        self.deck.seek(100)
        self.deck.play()
        token = self.deck.slicer_press(3)
        output = self.deck.get_buffer(80)
        np.testing.assert_allclose(output[:, 10:20], self.data[:, 760:770])
        self.assertTrue(self.deck.slicing)
        self.deck.slicer_release(token)
        self.deck.get_buffer(0)
        self.assertFalse(self.deck.slicing)
        self.assertEqual(self.deck.get_position_frames(), 180)
        self.assertTrue(self.deck.playing)

    def test_slicer_repeats_a_slice_for_long_holds(self):
        self.deck.play()
        self.deck.slicer_press(2)
        output = self.deck.get_buffer(800)
        np.testing.assert_array_equal(output[:, 20:100], output[:, 520:600])
        self.assertLess(self.deck.get_position_frames(), 750)

    def test_old_slicer_release_cannot_cancel_new_gesture_or_new_track(self):
        self.deck.play()
        first = self.deck.slicer_press(0)
        self.deck.get_buffer(20)
        second = self.deck.slicer_press(1)
        self.deck.slicer_release(first)
        self.deck.get_buffer(20)
        self.assertTrue(self.deck.slicing)
        self.deck.seek(2000)
        self.deck.slicer_release(second)
        self.deck.get_buffer(0)
        self.assertFalse(self.deck.slicing)
        self.assertEqual(self.deck.get_position_frames(), 2000)

    def test_slicer_requires_playback_and_an_entire_detected_window(self):
        self.assertIsNone(self.deck.slicer_press(0))
        self.deck.seek(4800)
        self.deck.play()
        self.deck.get_buffer(0)
        self.assertIsNone(self.deck.slicer_press(0))

    def test_slicer_takes_over_loop_and_pause_cancels_temporary_playback(self):
        self.deck.loop_beats(1)
        self.deck.play()
        self.deck.get_buffer(10)
        self.deck.slicer_press(1)
        self.deck.get_buffer(10)
        self.assertIsNone(self.deck.loop_region)
        self.assertTrue(self.deck.slicing)
        self.deck.pause()
        np.testing.assert_array_equal(self.deck.get_buffer(64), 0)
        self.assertFalse(self.deck.slicing)

    def test_loading_a_new_track_during_slicer_never_leaks_old_audio(self):
        self.deck.play()
        self.deck.get_buffer(32)
        self.deck.slicer_press(3)
        self.deck.get_buffer(1)
        self.deck.load_track(AudioTrack(self.data, "replacement.wav"))
        np.testing.assert_array_equal(self.deck.get_buffer(64), 0)
        self.assertFalse(self.deck.slicing)

    def test_sync_of_subbeat_loop_reports_tempo_when_requested_phase_cannot_fit(self):
        engine = AudioEngine(sample_rate=1000)
        for deck in (engine.deck_a, engine.deck_b):
            deck.load_track(AudioTrack(self.data, "sync-loop-fixture.wav"))
            deck.set_beat_times(np.arange(0, 5, 0.25))
            deck.bpm = 240
            deck.get_buffer(0)
        engine.deck_a.loop_beats(0.125)
        engine.deck_a.get_buffer(0)
        engine.deck_b.seek(175)
        engine.deck_b.get_buffer(0)
        engine.request_sync("A")
        engine._apply_sync()
        self.assertEqual(engine.deck_a.sync_status, "tempo")
        self.assertIsNone(engine.last_sync)
        self.assertEqual(engine.deck_a.loop_region, (0.0, 31.25))
