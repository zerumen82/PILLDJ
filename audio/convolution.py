"""Convolución causal particionada, con respaldo correcto para bloques variables."""

import numpy as np
from scipy.fft import irfft, next_fast_len, rfft


class StreamingConvolver:
    def __init__(self, impulse: np.ndarray, channels: int, block_size: int):
        self.impulse = np.asarray(impulse, dtype=np.float32).copy()
        self.channels, self.block_size = channels, block_size
        self.parts = (len(impulse) + block_size - 1) // block_size
        self.fft_size = 2 * block_size
        padded = np.pad(self.impulse, (0, self.parts * block_size - len(impulse)))
        self.kernels = rfft(
            padded.reshape(self.parts, block_size), n=self.fft_size, axis=1
        )[:, None, :]
        self.spectra = np.zeros((self.parts, channels, block_size + 1), np.complex64)
        self.work = np.zeros_like(self.spectra)
        self.summed = np.zeros((channels, block_size + 1), np.complex64)
        self.order = np.arange(self.parts)
        self.overlap = np.zeros((channels, block_size), np.float32)
        self.memory = max(1, len(impulse) - 1)
        self.history = np.zeros((channels, self.memory * 2), np.float32)
        self._fallback_kernels = {}
        self.clear_state()

    def clear_state(self) -> None:
        self.spectra.fill(0)
        self.overlap.fill(0)
        self.history.fill(0)
        self.head = self.history_head = 0
        self.valid = True

    def _sum_spectra(self, head):
        np.take(
            self.spectra,
            (head - self.order) % self.parts,
            axis=0,
            out=self.work,
            mode="wrap",
        )
        np.multiply(self.work, self.kernels, out=self.work)
        np.sum(self.work, axis=0, out=self.summed)
        return irfft(self.summed, n=self.fft_size, axis=1)

    def _prime(self):
        past = self.history[:, self.history_head : self.history_head + self.memory]
        length = self.parts * self.block_size
        context = np.pad(past, ((0, 0), (max(0, length - past.shape[1]), 0)))[
            :, -length:
        ]
        blocks = context.reshape(self.channels, self.parts, self.block_size).transpose(
            1, 0, 2
        )
        self.spectra[:] = rfft(blocks, n=self.fft_size, axis=2)
        self.overlap[:] = self._sum_spectra(self.parts - 1)[:, self.block_size :]
        self.head = 0
        self.valid = True

    def _remember(self, data):
        count = data.shape[1]
        if count >= self.memory:
            self.history[:, : self.memory] = data[:, -self.memory :]
            self.history[:, self.memory :] = self.history[:, : self.memory]
            self.history_head = 0
            return
        first = min(count, self.memory - self.history_head)
        for start, amount, source in (
            (self.history_head, first, 0),
            (0, count - first, first),
        ):
            if amount:
                self.history[:, start : start + amount] = data[
                    :, source : source + amount
                ]
                self.history[:, start + self.memory : start + self.memory + amount] = (
                    data[:, source : source + amount]
                )
        self.history_head = (self.history_head + count) % self.memory

    def process(self, data: np.ndarray) -> np.ndarray:
        frames = data.shape[1]
        if not frames:
            return data.copy()
        if frames == self.block_size:
            if not self.valid:
                self._prime()
            self.spectra[self.head] = rfft(data, n=self.fft_size, axis=1)
            wet = self._sum_spectra(self.head)
            output = wet[:, :frames] + self.overlap
            self.overlap[:] = wet[:, frames:]
            self.head = (self.head + 1) % self.parts
        else:
            past = self.history[:, self.history_head : self.history_head + self.memory]
            combined = np.concatenate((past, data), axis=1)
            length = next_fast_len(combined.shape[1] + len(self.impulse) - 1)
            kernel = self._fallback_kernels.get(length)
            if kernel is None:
                kernel = self._fallback_kernels[length] = rfft(self.impulse, n=length)
            result = irfft(rfft(combined, n=length, axis=1) * kernel, n=length, axis=1)
            output = result[:, self.memory : self.memory + frames].copy()
            self.valid = False
        self._remember(data)
        return output
