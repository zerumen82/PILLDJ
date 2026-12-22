import unittest

import numpy as np

from audio.deck import AudioTrack, Deck
from audio.stems import SOURCES, StemBank, StemMixer


class StemMixTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(42)
        self.samples = rng.normal(0, 0.01, (4, 2, 1024)).astype("float32")
        self.mixer = StemMixer(44100, 2)

    def test_every_neutral_mode_reconstructs_the_real_sources(self):
        expected = self.samples.sum(axis=0)
        for mode in ("ezremix", "modern", "stems"):
            np.testing.assert_allclose(
                self.mixer.process(self.samples, mode, (0.5,) * 4),
                expected,
                atol=1e-8,
            )

    def test_ezremix_can_kill_vocals_without_removing_instruments(self):
        output = self.mixer.process(self.samples, "ezremix", (0.5, 0, 0.5, 0.5))
        expected = sum(self.samples[SOURCES.index(s)] for s in SOURCES if s != "vocals")
        np.testing.assert_allclose(output, expected, atol=1e-8)

    def test_four_stem_controls_kill_sources_independently(self):
        # Controles de abajo arriba: bajo, voz, batería y otros.
        values = (0, 0.5, 0, 0)
        output = self.mixer.process(self.samples, "stems", values)
        np.testing.assert_array_equal(output, self.samples[SOURCES.index("vocals")])

    def test_all_controls_at_minimum_produce_silence(self):
        for mode in ("ezremix", "modern", "stems"):
            self.assertEqual(
                np.count_nonzero(self.mixer.process(self.samples, mode, (0,) * 4)), 0
            )

    def test_bank_rejects_mismatched_nonfinite_or_mutable_data(self):
        with self.assertRaises(ValueError):
            StemBank(self.samples[:3])
        data = self.samples.copy()
        data[0, 0, 0] = np.nan
        with self.assertRaises(ValueError):
            StemBank(data)
        bank = StemBank(self.samples)
        self.assertFalse(bank.samples.flags.writeable)

    def test_deck_preserves_transport_and_resets_availability_when_loading(self):
        deck = Deck(44100, 256)
        track = AudioTrack(self.samples.sum(axis=0), "test.wav")
        deck.load_track(track)
        with self.assertRaises(ValueError):
            deck.set_eq_mode("stems")
        deck.play()
        deck.get_buffer(256)
        deck.attach_stems(StemBank(self.samples))
        deck.set_eq_mode("stems")
        deck.set_stem_control(0, 0)
        actual = deck.get_buffer(256)
        expected = (
            self.samples[:, :, 256:512].sum(axis=0)
            - self.samples[SOURCES.index("bass"), :, 256:512]
        )
        np.testing.assert_allclose(actual, expected, atol=1e-8)
        self.assertEqual(deck.get_position_frames(), 512)
        self.assertTrue(deck.playing)
        deck.load_track(AudioTrack(track.data.copy(), "other.wav"))
        self.assertFalse(deck.stems_ready)
        self.assertEqual(deck.eq_mode, "traditional")

    def test_stem_sources_share_the_same_pitch_and_seek_position(self):
        deck = Deck(44100, 128)
        deck.load_track(AudioTrack(self.samples.sum(0), "test.wav"))
        deck.attach_stems(StemBank(self.samples))
        deck.set_eq_mode("stems")
        for index in (0, 2, 3):
            deck.set_stem_control(index, 0)
        deck.play()
        deck.seek(100)
        deck.set_pitch(12)
        actual = deck.get_buffer(128)
        np.testing.assert_allclose(
            actual, self.samples[SOURCES.index("vocals"), :, 100:356:2], atol=1e-8
        )
