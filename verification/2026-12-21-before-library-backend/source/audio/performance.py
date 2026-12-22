"""Regiones sobre beats detectados y sampler local: ningún I/O en render."""

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import uuid4

import numpy as np

from utils.config import get_config

from .beatgrid import BeatGrid

if TYPE_CHECKING:
    from .deck import AudioTrack


@dataclass(frozen=True)
class LoopRegion:
    start: float
    end: float
    beats: float | None = None


@dataclass
class PadGesture:
    token: object
    track: "AudioTrack"
    region: LoopRegion
    timeline: float
    slot: int
    regions: tuple[LoopRegion, ...] = ()
    kind: str = "slicer"


def beat_span(grid: BeatGrid | None, frame: float, beats: float) -> LoopRegion | None:
    if grid is None or grid.phase_at(frame) is None:
        return None
    index = int(np.searchsorted(grid.frames, frame, side="right")) - 1
    end_beat = index + beats
    whole = int(end_beat)
    fraction = end_beat - whole
    if whole >= len(grid.frames) or (fraction and whole + 1 >= len(grid.frames)):
        return None
    end = float(grid.frames[whole])
    if fraction:
        end += fraction * float(grid.frames[whole + 1] - grid.frames[whole])
    return LoopRegion(float(grid.frames[index]), end, beats)


def slicer_regions(
    grid: BeatGrid | None, frame: float, slots: int, beats_per_slice: int
) -> tuple[LoopRegion, ...]:
    if grid is None or grid.phase_at(frame) is None:
        return ()
    index = int(np.searchsorted(grid.frames, frame, side="right")) - 1
    window = slots * beats_per_slice
    start = index // window * window
    if start + window >= len(grid.frames):
        return ()
    return tuple(
        LoopRegion(
            float(grid.frames[start + slot * beats_per_slice]),
            float(grid.frames[start + (slot + 1) * beats_per_slice]),
        )
        for slot in range(slots)
    )


def edge_envelope(
    positions: np.ndarray, start: float, end: float, fade_frames: float
) -> np.ndarray:
    fade = min(fade_frames, (end - start) / 2)
    if fade <= 0:
        return np.ones(len(positions), dtype=np.float32)
    return (
        np.minimum(1, np.minimum(positions - start, end - positions) / fade)
        .clip(0, 1)
        .astype(np.float32)
    )


class SamplerBank:
    """Ocho voces one-shot independientes del transporte y del crossfader."""

    def __init__(self, sample_rate: int, channels: int, settings: dict | None = None):
        self.sample_rate = sample_rate
        self.channels = channels
        self.settings = (
            settings if settings is not None else get_config()["performance"]
        )
        self._samples = (None,) * self.settings["hotcue_slots"]
        self._commands = deque()
        self._voices = {}
        self.active_slots = frozenset()
        self.gain = self.settings["sample_gain"]

    @property
    def samples(self) -> tuple:
        return self._samples

    def _check_slot(self, slot: int) -> None:
        if type(slot) is not int or slot not in range(len(self._samples)):
            raise ValueError("Slot del sampler fuera de rango")

    def load(self, slot: int, track: "AudioTrack") -> None:
        self._check_slot(slot)
        data = track.data
        if (
            data.ndim != 2
            or data.shape[0] != self.channels
            or not data.shape[1]
            or data.dtype != np.float32
            or data.flags.writeable
            or not np.isfinite(data).all()
        ):
            raise ValueError("Muestra inválida: canales/float32/inmutabilidad/valores")
        if data.shape[1] > self.settings["sample_max_seconds"] * self.sample_rate:
            raise ValueError("Muestra demasiado larga para el sampler")
        memory = (
            sum(
                sample.data.nbytes
                for index, sample in enumerate(self._samples)
                if sample is not None and index != slot
            )
            + data.nbytes
        )
        if memory > self.settings["sample_bank_max_mb"] * 1024**2:
            raise ValueError("El banco del sampler supera el límite de memoria")
        updated = list(self._samples)
        updated[slot] = track
        self._samples = tuple(updated)
        self._commands.append(("load", slot, track))

    def unload(self, slot: int) -> None:
        self._check_slot(slot)
        updated = list(self._samples)
        updated[slot] = None
        self._samples = tuple(updated)
        self._commands.append(("load", slot, None))

    def trigger(self, slot: int) -> bool:
        self._check_slot(slot)
        track = self._samples[slot]
        if track is None:
            return False
        self._commands.append(("play", slot, track))
        return True

    def stop_all(self) -> None:
        self._commands.append(("stop_all", None, None))

    def get_buffer(self, frames: int) -> np.ndarray:
        for _ in range(len(self._commands)):
            command, slot, track = self._commands.popleft()
            if command == "stop_all":
                self._voices.clear()
            elif command == "load":
                self._voices.pop(slot, None)
            elif command == "play" and self._samples[slot] is track:
                self._voices[slot] = (track, 0)
        output = np.zeros((self.channels, frames), dtype=np.float32)
        fade = self.settings["sample_edge_ms"] * self.sample_rate / 1000
        for slot, (track, position) in tuple(self._voices.items()):
            count = min(frames, track.data.shape[1] - position)
            indices = np.arange(position, position + count)
            weights = edge_envelope(indices, 0, track.data.shape[1], fade)
            output[:, :count] += (
                track.data[:, position : position + count] * weights * self.gain
            )
            position += count
            if position >= track.data.shape[1]:
                del self._voices[slot]
            else:
                self._voices[slot] = (track, position)
        self.active_slots = frozenset(self._voices)
        return output


@dataclass(eq=False)
class GestureToken:
    identity: str = ""

    def __post_init__(self):
        if not self.identity:
            self.identity = uuid4().hex
