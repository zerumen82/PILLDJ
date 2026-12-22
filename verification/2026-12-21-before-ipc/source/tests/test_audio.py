"""Regresiones con señales conocidas; no requieren una tarjeta de sonido."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import sounddevice as sd
import soundfile as sf

from audio.deck import AudioTrack, Deck
from audio.effects import Delay, EffectsChain, ReverbConvolver
from audio.engine import AudioEngine
from audio.mixer import Mixer


class AudioRegressionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="pilldj-tests-")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "tone.wav"
        self.signal = (0.25 * np.sin(2 * np.pi * 440 * np.arange(4410) / 44100)).astype(
            np.float32
        )
        sf.write(self.path, self.signal, 44100, subtype="FLOAT")

    def test_effects_accept_callback_block_and_keep_silence(self):
        output = EffectsChain(44100, 2).process(np.zeros((2, 1024), np.float32))
        self.assertEqual(output.shape, (2, 1024))
        self.assertTrue(np.all(np.isfinite(output)))
        np.testing.assert_array_equal(output, 0)

    def test_file_with_nonfinite_samples_is_rejected_before_waveform_or_playback(self):
        invalid = Path(self.directory.name) / "invalid-float.wav"
        for value in (np.nan, np.inf):
            sf.write(invalid, np.full(1024, value, np.float32), 44100, subtype="FLOAT")
            with self.assertRaisesRegex(ValueError, "invalid-float.wav"):
                Deck(44100, 256).prepare(str(invalid))

    def test_reverb_preserves_tail_between_blocks(self):
        reverb = ReverbConvolver(44100, 2)
        signal = np.zeros((2, 4096), np.float32)
        signal[:, 1023] = 1
        output = np.concatenate(
            [reverb.process(signal[:, i : i + 1024]) for i in range(0, 4096, 1024)],
            axis=1,
        )
        expected = np.convolve(signal[0], reverb._ir)[:4096] * reverb.mix
        expected += signal[0] * (1 - reverb.mix)
        np.testing.assert_allclose(output[0], expected, atol=1e-6)
        self.assertGreater(float(np.max(np.abs(output[:, 1024:]))), 0)

    def test_filter_reset_restores_actual_coefficients(self):
        effects = EffectsChain(44100, 2)
        original_low = effects.lpf._filter.sos.copy()
        original_high = effects.hpf._filter.sos.copy()
        effects.lpf.set_cutoff(1000)
        effects.hpf.set_cutoff(500)
        effects.reset()
        np.testing.assert_allclose(effects.lpf._filter.sos, original_low)
        np.testing.assert_allclose(effects.hpf._filter.sos, original_high)

    def test_rms_is_real_and_pause_returns_silence(self):
        deck = Deck(44100, 1024)
        deck.load(str(self.path))
        deck.play()
        buffer = deck.get_buffer(1024)
        self.assertAlmostEqual(deck.get_rms(), float(np.sqrt(np.mean(buffer**2))))
        self.assertGreater(deck.get_rms(), 0)
        deck.pause()
        np.testing.assert_array_equal(deck.get_buffer(1024), 0)
        self.assertEqual(deck.get_rms(), 0)

    def test_pitch_round_trip_and_fractional_position(self):
        deck = Deck(44100, 1024)
        deck.load(str(self.path))
        deck.set_pitch(3)
        self.assertAlmostEqual(deck.get_pitch(), 3)
        deck.play()
        output = deck.get_buffer(1024)
        self.assertTrue(np.all(np.isfinite(output)))
        self.assertIsInstance(deck.get_position_frames(), int)
        self.assertGreater(deck.get_position_frames(), 1024)
        self.assertGreater(deck.get_rms(), 0)

    def test_resample_48khz_preserves_duration(self):
        signal = np.sin(2 * np.pi * 440 * np.arange(4800) / 48000)
        sf.write(self.path, signal, 48000, subtype="FLOAT")
        deck = Deck(44100, 1024)
        deck.load(str(self.path))
        self.assertEqual(deck.get_duration_frames(), 4410)
        self.assertEqual(deck.audio_data.shape, (2, 4410))

    def test_waveform_respects_maximum_points(self):
        deck = Deck(44100, 1024)
        deck.load(str(self.path))
        self.assertLessEqual(len(deck.get_waveform_data(1000)), 1000)

    def test_output_callback_and_mixer_keep_valid_shape(self):
        engine = AudioEngine()
        engine._running = True
        output = np.empty((1024, 2), np.float32)
        engine._callback(output, 1024, None, None)
        np.testing.assert_array_equal(output, 0)
        self.assertTrue(engine._running)
        self.assertEqual(engine.get_last_output().shape, (2, 1024))

    def test_crossfade_endpoints_and_center(self):
        a = np.ones((2, 64), np.float32)
        b = np.zeros_like(a)
        mixer = Mixer()
        for value, gain in ((0, 1), (0.5, np.sqrt(0.5)), (1, 0)):
            np.testing.assert_allclose(mixer.apply(a, b, value), gain, atol=1e-7)

    def test_end_of_file_replay_and_seek_commands(self):
        deck = Deck(44100, 1024)
        deck.load(str(self.path))
        deck.play()
        deck.get_buffer(5000)
        self.assertFalse(deck.playing)
        self.assertEqual(deck.get_position_frames(), len(self.signal))
        deck.play()
        self.assertTrue(deck.playing)
        np.testing.assert_allclose(deck.get_buffer(64)[0], self.signal[:64])
        deck.seek(100)
        np.testing.assert_allclose(deck.get_buffer(64)[0], self.signal[100:164])

    def test_audio_error_stops_stream_with_context_and_silence(self):
        engine = AudioEngine()
        data = np.full((2, 2048), np.nan, np.float32)
        engine.deck_a.load_track(AudioTrack(data, "invalid-test.wav"))
        engine.deck_a.play()
        engine._running = True
        output = np.ones((1024, 2), np.float32)
        with self.assertRaises(sd.CallbackAbort):
            engine._callback(output, 1024, None, None)
        self.assertFalse(engine._running)
        np.testing.assert_array_equal(output, 0)
        self.assertEqual(engine.deck_a.get_rms(), 0)
        with self.assertLogs("audio.engine", level="ERROR") as captured:
            self.assertTrue(engine.poll_diagnostics())
        self.assertIn("invalid-test.wav", captured.output[0])

    def test_delay_feedback_matches_sample_equation_at_short_delay(self):
        delay = Delay(44100, channels=2)
        delay.time = 3 / 44100
        delay.mix = 0.5
        delay.feedback = 0.25
        signal = np.zeros((2, 32), np.float32)
        signal[:, 0] = 1
        result = delay.process(signal)
        expected = np.zeros_like(signal)
        expected[:, 0] = 0.5
        for index in range(3, 32, 3):
            expected[:, index] = 0.5 * 0.25 ** (index // 3 - 1)
        np.testing.assert_allclose(result, expected)

    def test_reverb_continuity_for_irregular_blocks(self):
        reverb = ReverbConvolver(44100, 2)
        signal = np.zeros((2, 1400), np.float32)
        signal[:, 0] = 1
        sizes = (64, 1024, 312)
        start = 0
        parts = []
        for size in sizes:
            parts.append(reverb.process(signal[:, start : start + size]))
            start += size
        output = np.concatenate(parts, axis=1)
        expected = reverb._ir[:1400] * reverb.mix
        expected[0] += 1 - reverb.mix
        np.testing.assert_allclose(output[0], expected, atol=1e-6)


if __name__ == "__main__":
    unittest.main()
