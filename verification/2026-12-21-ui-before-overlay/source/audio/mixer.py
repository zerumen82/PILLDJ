"""Mezcla manual con estado inmutable y transiciones de ganancia sin locks."""

from dataclasses import dataclass, replace
from math import cos, isfinite, pi, sin

import numpy as np

from utils.config import get_config


@dataclass(frozen=True)
class MixerState:
    crossfade: float = 0.5
    curve: str = "equal_power"
    reverse: bool = False
    assignment_a: str = "left"
    assignment_b: str = "right"
    master_db: float = 0.0


class Mixer:
    def __init__(self, sample_rate: int | None = None):
        self.settings = get_config()["mixer"]
        self._state = MixerState(
            curve=self.settings["curve"],
            assignment_a=self.settings["assignments"]["A"],
            assignment_b=self.settings["assignments"]["B"],
        )
        rate = sample_rate or get_config()["audio"]["sample_rate"]
        self._ramp_frames = max(1, round(rate * self.settings["smoothing_ms"] / 1000))
        self._previous_gains: tuple[float, float] | None = None

    @property
    def crossfade(self) -> float:
        return self._state.crossfade

    @property
    def curve(self) -> str:
        return self._state.curve

    @property
    def reverse(self) -> bool:
        return self._state.reverse

    def set_crossfade(self, value: float) -> None:
        if not isfinite(value):
            raise ValueError("Posición de crossfader no finita")
        self._state = replace(self._state, crossfade=max(0.0, min(1.0, value)))

    def get_crossfade(self) -> float:
        return self.crossfade

    def set_curve(self, name: str) -> None:
        if name not in self.settings["curves"]:
            raise ValueError(f"Curva desconocida: {name}")
        self._state = replace(self._state, curve=name)

    def set_reverse(self, enabled: bool) -> None:
        self._state = replace(self._state, reverse=bool(enabled))

    def set_assignment(self, deck: str, side: str) -> None:
        if deck not in ("A", "B") or side not in ("left", "right", "thru"):
            raise ValueError("Asignación de crossfader inválida")
        field = "assignment_a" if deck == "A" else "assignment_b"
        self._state = replace(self._state, **{field: side})

    def set_master_db(self, value: float) -> None:
        if not isfinite(value):
            raise ValueError("Ganancia no finita")
        limit = self.settings["gain_limit_db"]
        self._state = replace(self._state, master_db=max(-limit, min(limit, value)))

    def _gains(self, state: MixerState, position: float) -> tuple[float, float]:
        x = 1 - position if state.reverse else position
        curve = self.settings["curves"][state.curve]
        if curve["kind"] == "equal_power":
            left, right = cos(x * pi / 2), sin(x * pi / 2)
        elif curve["kind"] == "full":
            left, right = min(1.0, 2 * (1 - x)), min(1.0, 2 * x)
        else:
            threshold = curve["threshold"]
            left, right = min(1.0, (1 - x) / threshold), min(1.0, x / threshold)
        sides = {"left": left, "right": right, "thru": 1.0}
        master = 10 ** (state.master_db / 20)
        return sides[state.assignment_a] * master, sides[state.assignment_b] * master

    def apply(
        self, buf_a: np.ndarray, buf_b: np.ndarray, crossfade: float
    ) -> np.ndarray:
        ga, gb = self._gains(self._state, max(0.0, min(1.0, crossfade)))
        return ga * buf_a + gb * buf_b

    def process(self, buf_a: np.ndarray, buf_b: np.ndarray) -> np.ndarray:
        state = self._state
        target = self._gains(state, state.crossfade)
        previous = self._previous_gains
        frames = buf_a.shape[1]
        if previous is None or target == previous or not frames:
            result = target[0] * buf_a + target[1] * buf_b
        else:
            count = min(frames, self._ramp_frames)
            result = np.empty_like(buf_a)
            ga = np.linspace(previous[0], target[0], count, dtype=np.float32)
            gb = np.linspace(previous[1], target[1], count, dtype=np.float32)
            result[:, :count] = buf_a[:, :count] * ga + buf_b[:, :count] * gb
            result[:, count:] = (
                target[0] * buf_a[:, count:] + target[1] * buf_b[:, count:]
            )
        self._previous_gains = target
        return result
