import unittest

import numpy as np

from audio.convolution import StreamingConvolver


class PartitionedConvolutionTests(unittest.TestCase):
    def test_fixed_and_variable_blocks_equal_causal_convolution(self):
        rng = np.random.default_rng(42)
        impulse = rng.standard_normal(1031).astype(np.float32) / 1031
        data = rng.standard_normal((2, 2048)).astype(np.float32) * 0.1
        data = np.pad(data, ((0, 0), (0, len(impulse))))
        expected = np.stack(
            [np.convolve(channel, impulse)[: data.shape[1]] for channel in data]
        )
        for blocks in ((64,), (17, 64, 130, 64, 1, 200)):
            with self.subTest(blocks=blocks):
                processor = StreamingConvolver(impulse, 2, 64)
                parts = []
                offset, index = 0, 0
                while offset < data.shape[1]:
                    count = min(blocks[index % len(blocks)], data.shape[1] - offset)
                    parts.append(processor.process(data[:, offset : offset + count]))
                    offset += count
                    index += 1
                np.testing.assert_allclose(
                    np.concatenate(parts, axis=1), expected, atol=2e-7
                )

    def test_reset_erases_delayed_audio_without_changing_impulse(self):
        impulse = np.zeros(601, np.float32)
        impulse[300] = 1
        processor = StreamingConvolver(impulse, 2, 64)
        signal = np.zeros((2, 64), np.float32)
        signal[:, 0] = 1
        processor.process(signal)
        processor.clear_state()
        for _ in range(12):
            np.testing.assert_allclose(
                processor.process(np.zeros_like(signal)), 0, atol=1e-8
            )
