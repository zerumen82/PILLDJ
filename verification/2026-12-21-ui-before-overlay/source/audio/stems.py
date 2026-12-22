"""Mezcla de fuentes previamente separadas; sin inferencia ni I/O en audio."""

from dataclasses import dataclass

import numpy as np

from utils.config import get_config

from .effects import StatefulBiquad, _biquad_sos

SOURCES = ("drums", "bass", "other", "vocals")


@dataclass(frozen=True)
class StemBank:
    samples: np.ndarray

    def __post_init__(self):
        data = np.asarray(self.samples, dtype="float32")
        if data.ndim != 3 or data.shape[0] != len(SOURCES) or not data.shape[-1]:
            raise ValueError("Se necesitan cuatro fuentes con igual forma y duración")
        if not np.isfinite(data).all():
            raise ValueError("Fuentes con muestras no finitas")
        data = np.ascontiguousarray(data)
        data.setflags(write=False)
        object.__setattr__(self, "samples", data)


class StemMixer:
    def __init__(self, sample_rate: int, channels: int):
        settings = get_config()
        self.settings = settings["stems"]
        self.filters = tuple(
            StatefulBiquad(
                _biquad_sos(
                    frequency,
                    settings["effects"]["filter_q"],
                    sample_rate,
                    ftype=kind,
                ),
                channels,
            )
            for frequency, kind in zip(
                self.settings["modern_crossover_hz"],
                ("lowpass", "highpass"),
                strict=True,
            )
        )

    def reset(self) -> None:
        for filter_ in self.filters:
            filter_.reset()

    def process(self, samples: np.ndarray, mode: str, values: tuple) -> np.ndarray:
        drums, bass, other, vocals = samples
        if mode == "ezremix":
            groups = (drums, vocals, bass + other)
        elif mode == "stems":
            groups = (bass, vocals, drums, other)
        elif mode == "modern":
            low = self.filters[0].process(drums)
            high = self.filters[1].process(drums)
            groups = (bass + low, vocals + other + drums - low - high, high)
        else:
            raise ValueError(f"Modo de fuentes desconocido: {mode}")
        output = np.zeros_like(drums)
        for samples_, value in zip(groups, values):
            gain = (
                value * 2
                if value <= 0.5
                else 10 ** ((value - 0.5) * 2 * self.settings["gain_max_db"] / 20)
            )
            output += samples_ * gain
        return output
