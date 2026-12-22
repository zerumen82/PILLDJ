"""Efectos de modulación sobre buffers reales; estado continuo entre bloques."""

import numpy as np

from utils.config import get_config


class Tremolo:
    def __init__(self, sample_rate: int, channels: int):
        self.rate = sample_rate
        self.settings = get_config()["effects"]["modulation"]["tremolo"]
        self.clear_state()

    def clear_state(self) -> None:
        self.position = 0

    def process(self, data: np.ndarray) -> np.ndarray:
        indices = self.position + np.arange(data.shape[1])
        phase = indices * self.settings["rate_hz"] / self.rate
        envelope = 1 - self.settings["depth"] * (0.5 + 0.5 * np.cos(2 * np.pi * phase))
        self.position += data.shape[1]
        return (data * envelope).astype("float32")


class Gate(Tremolo):
    def __init__(self, sample_rate: int, channels: int):
        super().__init__(sample_rate, channels)
        self.settings = get_config()["effects"]["modulation"]["gate"]

    def process(self, data: np.ndarray) -> np.ndarray:
        phase = (
            (self.position + np.arange(data.shape[1]))
            * self.settings["rate_hz"]
            / self.rate
        ) % 1
        ramp = self.settings["edge_ms"] * self.settings["rate_hz"] / 1000
        envelope = np.clip(
            np.minimum(phase, self.settings["duty"] - phase) / ramp, 0, 1
        )
        self.position += data.shape[1]
        return (data * envelope).astype("float32")


class Crusher:
    def __init__(self, sample_rate: int, channels: int):
        self.channels = channels
        self.settings = get_config()["effects"]["modulation"]["crusher"]
        self.clear_state()

    def clear_state(self) -> None:
        self.position = 0
        self.held = np.zeros(self.channels, np.float32)

    def process(self, data: np.ndarray) -> np.ndarray:
        if not data.size:
            return data.copy()
        factor = self.settings["hold_samples"]
        indices = (
            (self.position + np.arange(data.shape[1])) // factor
        ) * factor - self.position
        held = data[:, np.maximum(indices, 0)].copy()
        held[:, indices < 0] = self.held[:, None]
        self.held = held[:, -1].copy()
        self.position += data.shape[1]
        scale = 2 ** (self.settings["bits"] - 1) - 1
        return np.round(held * scale) / scale


class Flanger:
    def __init__(self, sample_rate: int, channels: int):
        self.rate, self.channels = sample_rate, channels
        self.settings = get_config()["effects"]["modulation"]["flanger"]
        self.memory = (
            int(
                np.ceil(
                    (self.settings["delay_ms"] + self.settings["depth_ms"])
                    * sample_rate
                    / 1000
                )
            )
            + 2
        )
        self.clear_state()

    def clear_state(self) -> None:
        self.position = 0
        self.history = np.zeros((self.channels, self.memory), np.float32)

    def process(self, data: np.ndarray) -> np.ndarray:
        if not data.size:
            return data.copy()
        frames = data.shape[1]
        indices = self.position + np.arange(frames)
        phase = (
            indices * self.settings["rate_hz"] / self.rate
            + np.arange(self.channels)[:, None] * self.settings["stereo_phase"]
        )
        delay = (
            self.rate
            / 1000
            * (
                self.settings["delay_ms"]
                + self.settings["depth_ms"] * np.sin(2 * np.pi * phase)
            )
        )
        combined = np.concatenate((self.history, data), axis=1)
        positions = self.memory + np.arange(frames) - delay
        before = np.floor(positions).astype(np.intp)
        fractions = positions - before
        delayed = (
            np.take_along_axis(combined, before, axis=1) * (1 - fractions)
            + np.take_along_axis(combined, before + 1, axis=1) * fractions
        )
        self.history = combined[:, -self.memory :].copy()
        self.position += frames
        mix = self.settings["mix"]
        return (data * (1 - mix) + delayed * mix).astype("float32")
