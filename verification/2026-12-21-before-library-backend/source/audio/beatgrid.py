"""Posiciones detectadas; sin extrapolar beats fuera del análisis real."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class BeatGrid:
    frames: np.ndarray
    sample_rate: int

    @classmethod
    def from_seconds(cls, seconds, sample_rate: int, total_frames: int):
        values = np.asarray(seconds, dtype=np.float64)
        if (
            sample_rate <= 0
            or total_frames < 0
            or values.ndim != 1
            or not np.isfinite(values).all()
            or np.any(values < 0)
            or np.any(np.diff(values) <= 0)
        ):
            raise ValueError("Posiciones de beats inválidas")
        frames = np.unique(np.rint(values * sample_rate).astype(np.int64))
        frames = frames[frames < total_frames]
        frames.setflags(write=False)
        return cls(frames, sample_rate)

    def phase_at(self, frame: float) -> float | None:
        index = int(np.searchsorted(self.frames, frame, side="right")) - 1
        if index < 0 or index >= len(self.frames) - 1:
            return None
        start, end = self.frames[index : index + 2]
        return float((frame - start) / (end - start))

    def nearest_phase(
        self, frame: float, phase: float, bounds: tuple[float, float] | None = None
    ) -> float | None:
        if not np.isfinite(phase) or not 0 <= phase < 1:
            raise ValueError("Fase fuera de [0, 1)")
        if self.phase_at(frame) is None:
            return None
        if bounds is not None:
            starts, ends = self.frames[:-1], self.frames[1:]
            candidates = starts + phase * (ends - starts)
            candidates = candidates[
                (candidates >= bounds[0]) & (candidates < bounds[1])
            ]
            if not candidates.size:
                return None
            return float(candidates[np.argmin(np.abs(candidates - frame))])
        index = int(np.searchsorted(self.frames, frame, side="right")) - 1
        candidates = []
        for candidate in range(max(0, index - 1), min(len(self.frames) - 1, index + 2)):
            start, end = self.frames[candidate : candidate + 2]
            candidates.append(float(start + phase * (end - start)))
        return min(candidates, key=lambda value: abs(value - frame))
