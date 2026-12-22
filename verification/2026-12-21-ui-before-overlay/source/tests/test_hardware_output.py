import unittest

import numpy as np

from audio.deck import AudioTrack
from audio.engine import AudioEngine


class HardwareOutputTests(unittest.TestCase):
    def test_stereo_master_in_four_channel_stream_silences_unused_outputs(self):
        engine = AudioEngine()
        data = np.full((2, 4096), 0.1, np.float32)
        engine.deck_a.load_track(AudioTrack(data, "output-fixture.wav"))
        engine.deck_a.play()
        engine._running = True
        output = np.ones((1024, 4), np.float32)
        engine._callback(output, 1024, None, None)
        self.assertTrue(np.any(output[:, :2]))
        np.testing.assert_array_equal(output[:, 2:], 0)
        self.assertEqual(engine.get_last_output().shape, (2, 1024))

    def test_explicit_master_route_preserves_channel_order(self):
        engine = AudioEngine()
        engine._output_map = (2, 3)
        data = np.stack(
            (np.full(4096, 0.1, np.float32), np.full(4096, 0.2, np.float32))
        )
        engine.deck_a.load_track(AudioTrack(data, "route-fixture.wav"))
        engine.deck_a.play()
        engine._running = True
        output = np.ones((1024, 4), np.float32)
        engine._callback(output, 1024, None, None)
        np.testing.assert_array_equal(output[:, :2], 0)
        np.testing.assert_allclose(output[512:, 3], output[512:, 2] * 2, atol=1e-6)
