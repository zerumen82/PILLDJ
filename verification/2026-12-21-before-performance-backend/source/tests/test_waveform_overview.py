import unittest

import numpy as np

from audio.deck import AudioTrack, Deck


class WaveformOverviewTests(unittest.TestCase):
    def test_periodic_audio_does_not_disappear_when_overview_is_compressed(self):
        seconds = np.arange(44100 * 20) / 44100
        data = np.tile(np.sin(2 * np.pi * 550 * seconds).astype(np.float32), (2, 1))
        data.setflags(write=False)
        deck = Deck(44100, 256)
        deck.load_track(AudioTrack(data, "overview-fixture.wav"))
        overview = deck.get_waveform_data(1000)
        self.assertLessEqual(len(overview), 1000)
        self.assertGreater(float(np.max(overview)), 0.9)
        self.assertLess(float(np.min(overview)), -0.9)
