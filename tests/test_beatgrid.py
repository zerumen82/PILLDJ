import unittest

import numpy as np

from audio.beatgrid import BeatGrid
from audio.deck import AudioTrack
from audio.engine import AudioEngine


class BeatGridTests(unittest.TestCase):
    def test_seconds_are_converted_to_the_playback_rate(self):
        grid = BeatGrid.from_seconds((0.2, 0.7, 1.2), 48000, 96000)
        np.testing.assert_array_equal(grid.frames, (9600, 33600, 57600))
        self.assertAlmostEqual(grid.phase_at(21600), 0.5)
        self.assertIsNone(grid.phase_at(0))
        self.assertIsNone(grid.phase_at(60000))

    def test_phase_uses_detected_intervals_and_nearest_matching_beat(self):
        grid = BeatGrid.from_seconds((0, 0.5, 1.1, 1.65), 1000, 2000)
        self.assertAlmostEqual(grid.phase_at(800), 0.5)
        self.assertAlmostEqual(grid.nearest_phase(1050, 0.1), 1155)

    def test_empty_grid_and_invalid_beats_are_handled_explicitly(self):
        self.assertIsNone(BeatGrid.from_seconds((), 44100, 44100).phase_at(0))
        for beats in ((0.5, 0.1), (0, float("nan")), (-1, 0.5)):
            with self.assertRaises(ValueError):
                BeatGrid.from_seconds(beats, 44100, 44100)


class PhaseSyncTests(unittest.TestCase):
    def setUp(self):
        self.engine = AudioEngine(sample_rate=48000, block_size=256)
        self.a, self.b = self.engine.deck_a, self.engine.deck_b
        data = np.zeros((2, 48000 * 6), np.float32)
        for deck, name in ((self.a, "a"), (self.b, "b")):
            deck.load_track(AudioTrack(data, name))
        self.a.bpm, self.b.bpm = 120, 100
        self.a.set_beat_times((0.2, 0.7, 1.2, 1.7, 2.2, 2.7))
        self.b.set_beat_times((0.1, 0.7, 1.3, 1.9, 2.5, 3.1))
        self.a.seek(48000)
        self.b.seek(48000 * 1.56)
        self.a.play()
        self.b.play()
        self.engine._running = True

    def render(self):
        output = np.empty((256, 2), np.float32)
        self.engine._callback(output, 256, None, None)

    def test_sync_applies_phase_and_exact_pitch_in_the_same_audio_block(self):
        self.assertTrue(self.engine.request_sync("B"))
        self.render()
        self.assertAlmostEqual(self.b.pitch, 1.2)
        # A al inicio: (1.0-.7)/.5=.6; B se alinea a 1.3+.6*.6=1.66.
        self.assertAlmostEqual(self.b.position, 48000 * 1.66 + 256 * 1.2)
        self.assertAlmostEqual(
            self.a.beatgrid.phase_at(self.a.position),
            self.b.beatgrid.phase_at(self.b.position),
        )
        self.assertEqual(self.b.sync_status, "phase")

    def test_missing_grid_and_unanalyzed_tail_use_explicit_tempo_only(self):
        self.b.set_beat_times(())
        self.engine.request_sync("B")
        self.render()
        self.assertEqual(self.b.sync_status, "tempo")
        self.assertAlmostEqual(self.b.position, 48000 * 1.56 + 256 * 1.2)
        self.a.seek(48000 * 5)
        self.b.set_beat_times((0, 0.6, 1.2, 1.8))
        self.engine.request_sync("B")
        self.render()
        self.assertEqual(self.b.sync_status, "tempo")

    def test_queued_sync_cannot_move_a_newly_loaded_track(self):
        self.engine.request_sync("B")
        self.b.load_track(AudioTrack(self.b.audio_data, "replacement"))
        self.render()
        self.assertEqual(self.b.position, 0)
        self.assertFalse(self.b.playing)
        self.assertEqual(self.b.sync_status, "stale")

    def test_sync_rejects_unavailable_or_out_of_range_tempo(self):
        self.a.bpm = None
        self.assertFalse(self.engine.request_sync("B"))
        self.assertEqual(self.b.sync_status, "unavailable")
        self.a.bpm = 300
        self.engine.request_sync("B")
        self.render()
        self.assertEqual(self.b.sync_status, "range")
        self.assertEqual(self.b.pitch, 1)
