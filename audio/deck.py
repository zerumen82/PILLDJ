"""Decodificación fuera del callback y reproducción vectorizada sin locks."""

from collections import deque
from dataclasses import dataclass
from math import ceil, gcd, log2

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from utils.config import get_config

from .beatgrid import BeatGrid
from .effects import EffectsChain
from .performance import (
    GestureToken,
    LoopRegion,
    PadGesture,
    SamplerBank,
    beat_span,
    edge_envelope,
    slicer_regions,
)
from .stems import StemBank, StemMixer


@dataclass(frozen=True)
class AudioTrack:
    data: np.ndarray
    filename: str
    cue_key: str | None = None
    hotcues: tuple[int | None, ...] = ()
    waveform: np.ndarray | None = None


def peak_overview(data: np.ndarray, max_points: int) -> np.ndarray:
    mono = data.mean(axis=0)
    if len(mono) <= max_points:
        return mono
    if max_points == 1:
        return mono[np.array([int(np.argmax(np.abs(mono)))])]
    step = ceil(len(mono) / (max_points // 2))
    starts = np.arange(0, len(mono), step)
    result = np.empty(len(starts) * 2, np.float32)
    result[0::2] = np.minimum.reduceat(mono, starts)
    result[1::2] = np.maximum.reduceat(mono, starts)
    result.setflags(write=False)
    return result


@dataclass
class JogGesture:
    token: object
    track: AudioTrack
    mode: str
    target: float
    slip_position: float | None
    nudge: float = 1.0
    remaining: int = 0


class Deck:
    def __init__(self, sample_rate: int, block_size: int, channels: int = 2):
        self.sample_rate = sample_rate
        self.block_size = block_size
        self.channels = channels
        self._track: AudioTrack | None = None
        self._render_track: AudioTrack | None = None
        self.position = 0.0
        self.bpm: float | None = None
        self._grid_assignment = None
        self.sync_status = "idle"
        self._render_playing = False
        self.pitch = 1.0
        self.volume = 1.0
        self.gain_db = 0.0
        self._gain = 1.0
        self._rms = 0.0
        # append/popleft son atómicos bajo CPython. El callback es el único
        # consumidor y dueño de la posición y del estado de los efectos.
        self._commands: deque[tuple[str, object]] = deque()
        self.effects = EffectsChain(sample_rate, channels, block_size)
        self.stem_mixer = StemMixer(sample_rate, channels)
        self._stem_bank: tuple[AudioTrack, StemBank] | None = None
        self._stem_controls = ("original", (0.5,) * 4)
        self.stem_rendering = False
        self._settings = get_config()["deck"]
        self._empty_cues = (None,) * get_config()["performance"]["hotcue_slots"]
        self._cue_assignment = (None, self._empty_cues)
        self._cue_changes: deque[tuple[str, int, float | None]] = deque()
        self._cue_audition = None
        self._jog_settings = get_config()["transport"]
        self._jog: JogGesture | None = None
        self._scratch_audible = False
        self._jog_fade_remaining = 0
        self._jog_anchor = np.zeros(channels, np.float32)
        self._last_sample = self._jog_anchor
        self.last_jog_render = None
        self.last_jog_release = None
        self._performance_settings = get_config()["performance"]
        self._autoloop_beats = self._performance_settings["autoloop_default_beats"]
        self._loop: LoopRegion | None = None
        self._loop_in: float | None = None
        self._pad_gesture: PadGesture | None = None
        self.sampler = SamplerBank(sample_rate, channels)

    @property
    def loop_region(self) -> tuple[float, float] | None:
        region = self._loop if self._render_track is self._track else None
        return (region.start, region.end) if region else None

    @property
    def loop_length_beats(self) -> float | None:
        return self._loop.beats if self.loop_region else None

    @property
    def loop_in_frame(self) -> float | None:
        return self._loop_in if self._render_track is self._track else None

    @property
    def slicing(self) -> bool:
        return (
            self._pad_gesture is not None
            and self._pad_gesture.track is self._track
            and self._pad_gesture.kind == "slicer"
        )

    @property
    def rolling(self) -> bool:
        return (
            self._pad_gesture is not None
            and self._pad_gesture.track is self._track
            and self._pad_gesture.kind == "roll"
        )

    @property
    def roll_slot(self) -> int | None:
        return self._pad_gesture.slot if self.rolling else None

    @property
    def roll_region(self) -> tuple[float, float] | None:
        gesture = self._pad_gesture
        return (gesture.region.start, gesture.region.end) if self.rolling else None

    @property
    def gesture_timeline(self) -> float:
        return (
            self._pad_gesture.timeline
            if self._pad_gesture is not None
            else self.position
        )

    def can_roll(self, beats: float) -> bool:
        anchor = (
            self._pad_gesture.region.start if self.rolling else self.gesture_timeline
        )
        return bool(
            self.playing
            and not self.jogging
            and beat_span(self.beatgrid, anchor, beats)
        )

    def roll_press(self, slot: int) -> object | None:
        if slot not in range(len(self._empty_cues)):
            raise ValueError("Pad Roll fuera de rango")
        beats = self._performance_settings["loop_lengths_beats"][slot]
        if not self.can_roll(beats):
            return None
        token = GestureToken()
        self._commands.append(("roll_press", (self._track, self.beatgrid, token, slot)))
        return token

    def roll_release(self, token: object | None) -> None:
        if token is not None:
            self._commands.append(("roll_release", token))

    @property
    def slicer_slot(self) -> int | None:
        return self._pad_gesture.slot if self.slicing else None

    @property
    def slicer_windows(self) -> tuple[LoopRegion, ...]:
        if self.slicing:
            return self._pad_gesture.regions
        position = self.gesture_timeline
        return slicer_regions(
            self.beatgrid,
            position,
            len(self._empty_cues),
            self._performance_settings["slicer_beats_per_slice"],
        )

    def can_loop(self, beats: float) -> bool:
        return beat_span(self.beatgrid, self.gesture_timeline, beats) is not None

    @property
    def autoloop_beats(self) -> float:
        return self._autoloop_beats

    def set_autoloop_beats(self, beats: float) -> None:
        if (
            not np.isfinite(beats)
            or beats not in self._performance_settings["autoloop_sizes_beats"]
        ):
            raise ValueError("Longitud AUTOLOOP no configurada")
        self._commands.append(("autoloop_size", float(beats)))

    def autoloop_step(self, delta: int) -> None:
        if type(delta) is not int:
            raise ValueError("El encoder requiere pasos enteros")
        self._commands.append(("autoloop_step", delta))

    def autoloop_toggle(self) -> bool:
        if self._track is None or (
            self.loop_region is None and not self.can_loop(self.autoloop_beats)
        ):
            return False
        self._commands.append(("autoloop_toggle", (self._track, self.beatgrid)))
        return True

    def _resize_autoloop(self, beats: float) -> None:
        if self._loop is None or self._loop.beats is None:
            self._autoloop_beats = beats
            return
        region = beat_span(self.beatgrid, self._loop.start, beats)
        if region is not None:
            self._autoloop_beats = beats
            self._loop = region
            if not region.start <= self.position < region.end:
                self.position = region.start + (self.position - region.start) % (
                    region.end - region.start
                )

    def loop_beats(self, beats: float) -> bool:
        if (
            not np.isfinite(beats)
            or beats not in self._performance_settings["autoloop_sizes_beats"]
        ):
            raise ValueError("Longitud de loop no configurada")
        if not self.can_loop(beats):
            return False
        self._commands.append(("loop_beats", (self._track, self.beatgrid, beats)))
        return True

    def loop_in(self) -> None:
        if self._track is not None:
            self._commands.append(("loop_in", self._track))

    def loop_out(self) -> None:
        if self._track is not None:
            self._commands.append(("loop_out", self._track))

    def loop_exit(self) -> None:
        if self._track is not None:
            self._commands.append(("loop_exit", self._track))

    def slicer_press(self, slot: int) -> object | None:
        if slot not in range(len(self._empty_cues)):
            raise ValueError("Slice fuera de rango")
        regions = self.slicer_windows
        if not self.playing or self.jogging or not regions:
            return None
        token = GestureToken()
        self._commands.append(
            ("slice_press", (self._track, self.beatgrid, token, slot))
        )
        return token

    def slicer_release(self, token: object | None) -> None:
        if token is not None:
            self._commands.append(("slice_release", token))

    def _cancel_pad_gesture(
        self, restore: bool = True, transition: bool = True
    ) -> None:
        gesture = self._pad_gesture
        if gesture is None:
            return
        if restore:
            self.position = min(float(gesture.track.data.shape[1]), gesture.timeline)
        self._pad_gesture = None
        self.stem_mixer.reset()
        if transition:
            self._jog_transition()

    def _apply_performance_command(self, command: str, value) -> None:
        if command in ("autoloop_size", "autoloop_step"):
            sizes = self._performance_settings["autoloop_sizes_beats"]
            if command == "autoloop_step":
                index = sizes.index(self._autoloop_beats)
                value = sizes[max(0, min(len(sizes) - 1, index + value))]
            self._resize_autoloop(value)
            return
        if command in ("slice_release", "roll_release"):
            kind = "roll" if command == "roll_release" else "slicer"
            if (
                self._pad_gesture is not None
                and self._pad_gesture.token is value
                and self._pad_gesture.kind == kind
            ):
                self._cancel_pad_gesture()
            return
        track = value[0] if isinstance(value, tuple) else value
        if track is not self._track or track is not self._render_track:
            return
        if command == "loop_exit":
            self._loop = None
            return
        if command == "autoloop_toggle":
            if self._loop is not None:
                self._loop = None
                return
            if value[1] is not self.beatgrid:
                return
            self._cancel_pad_gesture()
            self._cancel_jog(restore_slip=True)
            region = beat_span(self.beatgrid, self.position, self._autoloop_beats)
            if region is not None:
                self._loop = region
                self._loop_in = region.start
                self.position = region.start
                self.stem_mixer.reset()
            return
        if command == "loop_in":
            self._cancel_pad_gesture()
            self._cancel_jog(restore_slip=True)
            self._loop = None
            self._loop_in = min(self.position, track.data.shape[1] - 1)
        elif command == "loop_out":
            if self._loop_in is not None and self.position > self._loop_in:
                self._loop = LoopRegion(
                    self._loop_in, min(self.position, float(track.data.shape[1]))
                )
        elif command == "loop_beats":
            _, grid, beats = value
            if grid is not self.beatgrid:
                return
            if self._loop is not None and self._loop.beats == beats:
                self._loop = None
                return
            self._cancel_pad_gesture()
            self._cancel_jog(restore_slip=True)
            region = beat_span(grid, self.position, beats)
            if region is not None:
                self._loop = region
                self._autoloop_beats = beats
                self._loop_in = region.start
                self.position = region.start
                self.stem_mixer.reset()
        elif command in ("slice_press", "roll_press"):
            _, grid, token, slot = value
            if grid is not self.beatgrid or not self._render_playing or self.jogging:
                return
            timeline = (
                self._pad_gesture.timeline
                if self._pad_gesture is not None
                else self.position
            )
            if command == "roll_press":
                anchor = self._pad_gesture.region.start if self.rolling else timeline
                region = beat_span(
                    grid, anchor, self._performance_settings["loop_lengths_beats"][slot]
                )
                regions = ()
                kind = "roll"
            else:
                regions = (
                    self._pad_gesture.regions
                    if self.slicing
                    else slicer_regions(
                        grid,
                        timeline,
                        len(self._empty_cues),
                        self._performance_settings["slicer_beats_per_slice"],
                    )
                )
                region = regions[slot] if regions else None
                kind = "slicer"
            if region is not None:
                self._cancel_jog(restore_slip=True)
                self._loop = None
                self._pad_gesture = PadGesture(
                    token, track, region, timeline, slot, regions, kind
                )
                self.position = region.start
                self._jog_transition()
                self.stem_mixer.reset()

    @property
    def jogging(self) -> bool:
        return self._jog is not None and self._jog.track is self._track

    def jog_begin(self, mode: str, slip: bool = False) -> object | None:
        if mode not in ("vinyl", "cd"):
            raise ValueError("Modo jog inválido")
        if self._track is None:
            return None
        token = GestureToken()
        self._commands.append(("jog_begin", (self._track, token, mode, slip)))
        return token

    def jog_move(self, token: object | None, turns: float) -> None:
        if not np.isfinite(turns):
            raise ValueError("Movimiento jog no finito")
        if token is not None:
            self._commands.append(("jog_move", (token, turns)))

    def jog_release(self, token: object | None) -> None:
        if token is not None:
            self._commands.append(("jog_release", token))

    def _jog_transition(self) -> None:
        self._jog_fade_remaining = round(
            self.sample_rate * self._jog_settings["transition_ms"] / 1000
        )
        self._jog_anchor = self._last_sample

    def _cancel_jog(self, restore_slip: bool = False) -> None:
        jog = self._jog
        if jog is None:
            return
        if restore_slip and jog.slip_position is not None:
            self.position = min(float(jog.track.data.shape[1]), jog.slip_position)
        self.last_jog_release = {
            "mode": jog.mode,
            "slip_position": jog.slip_position,
            "restored_position": float(self.position),
            "restore_requested": restore_slip,
        }
        self._jog = None
        self._scratch_audible = False
        self._jog_transition()
        self.stem_mixer.reset()

    def _apply_jog_command(self, command: str, value) -> None:
        if command == "jog_begin":
            track, token, mode, slip = value
            if track is not self._render_track or track is not self._track:
                return
            self._cancel_pad_gesture()
            self._loop = None
            self._cancel_jog(restore_slip=True)
            if self._cue_audition is not None:
                self._render_playing = False
                self._cue_audition = None
            self.position = min(self.position, track.data.shape[1] - 1)
            timeline = (
                self.position
                if mode == "vinyl" and slip and self._render_playing
                else None
            )
            self._jog = JogGesture(token, track, mode, self.position, timeline)
            self.last_jog_render = None
            self.sync_status = "idle"
            self._jog_transition()
        elif self._jog is not None:
            jog = self._jog
            if command == "jog_release" and jog.token is value:
                self._cancel_jog(restore_slip=True)
            elif (
                command == "jog_move"
                and jog.token is value[0]
                and jog.track is self._track
            ):
                turns = value[1]
                if jog.mode == "vinyl":
                    jog.target = max(
                        0.0,
                        min(
                            jog.track.data.shape[1] - 1,
                            jog.target
                            + turns
                            * 60
                            / self._jog_settings["vinyl_rpm"]
                            * self.sample_rate,
                        ),
                    )
                else:
                    limit = self._jog_settings["nudge_limit"]
                    jog.nudge = 1 + max(
                        -limit, min(limit, turns * self._jog_settings["nudge_per_turn"])
                    )
                    jog.remaining = round(
                        self.sample_rate * self._jog_settings["nudge_timeout_ms"] / 1000
                    )

    @property
    def playing(self) -> bool:
        # La UI consulta intención pendiente sin escribir estado del callback.
        for command, _ in reversed(tuple(self._commands)):
            if command in ("load", "pause", "stop"):
                return False
            if command == "play":
                return True
        return self._render_playing

    @property
    def audio_data(self) -> np.ndarray | None:
        track = self._track
        return track.data if track is not None else None

    @property
    def filename(self) -> str:
        track = self._track
        return track.filename if track is not None else ""

    def prepare(self, filepath: str) -> AudioTrack:
        """Leer y remuestrear en el hilo de carga, nunca desde el callback."""
        data, sample_rate = sf.read(filepath, dtype="float32", always_2d=True)
        if not len(data):
            raise ValueError(f"Archivo de audio vacío: {filepath}")
        if not np.isfinite(data).all():
            raise ValueError(f"Archivo con muestras no finitas: {filepath}")
        if sample_rate != self.sample_rate:
            divisor = gcd(sample_rate, self.sample_rate)
            data = resample_poly(
                data, self.sample_rate // divisor, sample_rate // divisor, axis=0
            )
        if data.shape[1] < self.channels:
            data = np.tile(data, (1, ceil(self.channels / data.shape[1])))
        data = np.ascontiguousarray(data[:, : self.channels].T, dtype="float32")
        data.setflags(write=False)
        waveform = peak_overview(data, self._settings["waveform_points"])
        return AudioTrack(data, filepath, waveform=waveform)

    def load(self, filepath: str) -> None:
        self.load_track(self.prepare(filepath))

    def load_track(self, track: AudioTrack) -> None:
        if track.hotcues and (
            len(track.hotcues) != len(self._empty_cues)
            or any(
                point is not None
                and (type(point) is not int or not 0 <= point < track.data.shape[1])
                for point in track.hotcues
            )
        ):
            raise ValueError("Hot Cues incompatibles con la pista")
        self._stem_bank = None
        self._stem_controls = ("original", (0.5,) * 4)
        self._track = track
        self.bpm = None
        self._grid_assignment = None
        self.sync_status = "idle"
        self._commands.append(("load", track))

    @property
    def beatgrid(self) -> BeatGrid | None:
        assignment = self._grid_assignment
        return assignment[1] if assignment and assignment[0] is self._track else None

    def set_beat_times(self, seconds) -> None:
        if self._track is None:
            raise ValueError("No hay una pista cargada para asociar beats")
        grid = BeatGrid.from_seconds(
            seconds, self.sample_rate, self.get_duration_frames()
        )
        self._grid_assignment = (self._track, grid)

    @property
    def stems_ready(self) -> bool:
        return self._stem_bank is not None and self._stem_bank[0] is self._track

    @property
    def eq_mode(self) -> str:
        mode = self._stem_controls[0]
        return self.effects.eq.mode if mode == "original" else mode

    def attach_stems(self, bank: StemBank) -> None:
        track = self._track
        if track is None or bank.samples.shape[1:] != track.data.shape:
            raise ValueError("Fuentes incompatibles con la pista cargada")
        self._stem_bank = (track, bank)

    def set_eq_mode(self, mode: str) -> None:
        if mode in get_config()["stems"]["modes"]:
            if not self.stems_ready:
                raise ValueError("Preparar las fuentes antes de usar este modo")
            self._stem_controls = (mode, (0.5,) * 4)
        else:
            self.effects.eq.set_mode(mode)
            self._stem_controls = ("original", (0.5,) * 4)
        self._commands.append(("stem_reset", None))

    def set_stem_control(self, index: int, value: float) -> None:
        if not np.isfinite(value) or index not in range(4):
            raise ValueError("Control de fuentes inválido")
        mode, values = self._stem_controls
        updated = list(values)
        updated[index] = max(0.0, min(1.0, value))
        self._stem_controls = (mode, tuple(updated))

    @property
    def hotcues(self) -> tuple[int | None, ...]:
        track, points = self._cue_assignment
        if track is self._track:
            return points
        current = self._track
        return (current.hotcues or self._empty_cues) if current else self._empty_cues

    def take_hotcue_changes(self):
        """Consumir fuera del callback; conserva ediciones al cambiar de pista."""
        for _ in range(len(self._cue_changes)):
            yield self._cue_changes.popleft()

    @property
    def auditioning(self) -> bool:
        return self._cue_audition is not None

    def hotcue_press(self, slot: int, clear: bool = False) -> object | None:
        if not 0 <= slot < len(self._empty_cues):
            raise ValueError(f"Hot Cue fuera de rango: {slot}")
        if self._track is None:
            return None
        token = GestureToken()
        self._commands.append(("hotcue_press", (self._track, slot, token, clear)))
        return token

    def hotcue_release(self, token: object | None) -> None:
        if token is not None:
            self._commands.append(("hotcue_release", token))

    def _apply_hotcue(self, value) -> None:
        track, slot, token, clear = value
        if track is not self._render_track or track is not self._track:
            return
        assigned, saved = self._cue_assignment
        points = list(saved if assigned is track else track.hotcues or self._empty_cues)
        frame = points[slot]
        if clear:
            if self._cue_audition is not None and self._cue_audition[2] == slot:
                self.position = float(self._cue_audition[1])
                self._render_playing = False
                self._cue_audition = None
            points[slot] = None
        elif frame is None:
            points[slot] = min(int(self.position), track.data.shape[1] - 1)
        else:
            self._cancel_pad_gesture(restore=False)
            self._loop = None
            self._cancel_jog()
            if not self._render_playing or self._cue_audition is not None:
                self._cue_audition = (token, frame, slot)
            self.position = float(frame)
            self._render_playing = True
            self.sync_status = "idle"
            self.stem_mixer.reset()
        updated = tuple(points)
        self._cue_assignment = (track, updated)
        if track.cue_key is not None and updated[slot] != frame:
            seconds = (
                None if updated[slot] is None else updated[slot] / self.sample_rate
            )
            self._cue_changes.append((track.cue_key, slot, seconds))

    def play(self) -> None:
        if self._track is not None:
            self._commands.append(("play", None))

    def pause(self) -> None:
        self._commands.append(("pause", None))

    def stop(self) -> None:
        self._commands.append(("stop", None))

    def seek(self, frames: int) -> None:
        self.sync_status = "idle"
        self._commands.append(("seek", max(0, int(frames))))

    def set_pitch(self, semitones: float) -> None:
        self.sync_status = "idle"
        semitones = max(
            self._settings["pitch_min"], min(self._settings["pitch_max"], semitones)
        )
        self.pitch = 2.0 ** (semitones / 12.0)

    def get_pitch(self) -> float:
        """La API pública expresa pitch en semitonos, no como ratio."""
        return 12.0 * log2(self.pitch)

    def set_volume(self, value: float) -> None:
        self.volume = max(0.0, min(self._settings["volume_max"], value))

    def set_gain_db(self, value: float) -> None:
        limit = get_config()["mixer"]["gain_limit_db"]
        self.gain_db = max(-limit, min(limit, value))
        self._gain = 10 ** (self.gain_db / 20)

    def _apply_commands(self) -> None:
        for _ in range(len(self._commands)):
            command, value = self._commands.popleft()
            if command == "seek" and self._cue_audition is not None:
                self._render_playing = False
            if command in ("load", "play", "stop", "pause", "seek"):
                self._cue_audition = None
                self._cancel_jog()
                self._cancel_pad_gesture(
                    restore=command in ("play", "pause"), transition=False
                )
            if command in ("load", "stop", "seek"):
                self._loop = None
                self._loop_in = None
            if command in ("load", "stop", "pause"):
                self._jog_fade_remaining = 0
                self._last_sample = np.zeros(self.channels, np.float32)
                self._jog_anchor = self._last_sample
            if command == "load":
                self._render_track = value
                self._cue_assignment = (value, value.hotcues or self._empty_cues)
                self.position = 0.0
                self._render_playing = False
                self.effects.clear_state()
                self.stem_mixer.reset()
            elif command == "play":
                if self._render_track is not None:
                    if self.position >= self._render_track.data.shape[1]:
                        self.position = 0.0
                    self._render_playing = True
            elif command in ("stop", "pause"):
                self._render_playing = False
                if command == "stop":
                    self.position = 0.0
            elif command == "seek" and self._render_track is not None:
                self.position = float(min(value, self._render_track.data.shape[1]))
                self.stem_mixer.reset()
            elif command == "stem_reset":
                self.stem_mixer.reset()
            elif command == "hotcue_press":
                self._apply_hotcue(value)
            elif command == "hotcue_release" and self._cue_audition is not None:
                token, frame, _ = self._cue_audition
                if token is value:
                    self.position = float(frame)
                    self._render_playing = False
                    self._cue_audition = None
            elif command.startswith("jog_"):
                self._apply_jog_command(command, value)
            elif command.startswith(("loop_", "slice_", "roll_", "autoloop_")):
                self._apply_performance_command(command, value)

    def get_buffer(self, frames: int, apply_commands: bool = True) -> np.ndarray:
        if apply_commands:
            self._apply_commands()
        output = np.zeros((self.channels, frames), dtype="float32")
        track = self._render_track
        bank = self._stem_bank
        mode, values = self._stem_controls
        self.stem_rendering = (
            mode != "original" and bank is not None and bank[0] is track
        )
        jog = self._jog
        scratch = jog is not None and jog.track is track and jog.mode == "vinyl"
        if self._render_playing and jog is not None and jog.slip_position is not None:
            jog.slip_position += frames * self.pitch
        if (self._render_playing or scratch) and track is not None:
            total = track.data.shape[1]
            pitch, volume = self.pitch, self.volume * self._gain
            start_position = self.position
            record_motion = scratch or (jog is not None and jog.remaining > 0)
            audible = True
            if scratch:
                distance = jog.target - self.position
                audible = abs(distance) >= self._jog_settings["settle_frames"]
                if not audible:
                    self.position = jog.target
                    distance = 0.0
                pitch = max(
                    -self._jog_settings["scratch_max_rate"],
                    min(self._jog_settings["scratch_max_rate"], distance / frames),
                )
                if audible != self._scratch_audible:
                    self._jog_transition()
                self._scratch_audible = audible
            elif jog is not None:
                pitch *= jog.nudge if jog.remaining > 0 else 1
                jog.remaining = max(0, jog.remaining - frames)
            positions = self.position + pitch * np.arange(frames)
            region = (
                self._pad_gesture.region
                if self._pad_gesture is not None
                else self._loop
            )
            if region is not None and not scratch:
                positions = region.start + (positions - region.start) % (
                    region.end - region.start
                )
            positions = (
                positions[(positions >= 0) & (positions < total)]
                if audible
                else np.empty(0)
            )
            indices = positions.astype(np.intp)
            fractions = (positions - indices).astype(np.float32)
            following = np.minimum(indices + 1, total - 1)
            if self.stem_rendering and indices.size:
                sources = bank[1].samples
                samples = (
                    sources[:, :, indices] * (1 - fractions)
                    + sources[:, :, following] * fractions
                )
                rendered = self.stem_mixer.process(samples, mode, values)
            else:
                rendered = (
                    track.data[:, indices] * (1 - fractions)
                    + track.data[:, following] * fractions
                )
            output[:, : len(indices)] = rendered * volume
            if region is not None and not scratch:
                output[:, : len(indices)] *= edge_envelope(
                    positions,
                    region.start,
                    region.end,
                    self.sample_rate
                    * self._performance_settings["loop_edge_ms"]
                    / 1000,
                )
            self.position = max(
                0.0,
                min(
                    float(total - 1 if scratch else total),
                    self.position + frames * pitch,
                ),
            )
            if region is not None and not scratch:
                self.position = region.start + (
                    start_position + frames * pitch - region.start
                ) % (region.end - region.start)
            if self._pad_gesture is not None:
                self._pad_gesture.timeline = min(
                    float(total), self._pad_gesture.timeline + frames * self.pitch
                )
            if record_motion and audible and pitch != 0:
                self.last_jog_render = {
                    "mode": jog.mode,
                    "start_position": float(start_position),
                    "end_position": float(self.position),
                    "step": float(pitch),
                    "base_pitch": float(self.pitch),
                    "frames": frames,
                    "slip_position": jog.slip_position,
                }
            if self.position >= total and not scratch:
                self._render_playing = False
        if self._jog_fade_remaining and frames:
            count = min(frames, self._jog_fade_remaining)
            duration = max(
                1, round(self.sample_rate * self._jog_settings["transition_ms"] / 1000)
            )
            weights = (
                duration - self._jog_fade_remaining + np.arange(1, count + 1)
            ) / duration
            output[:, :count] = (
                self._jog_anchor[:, None] * (1 - weights) + output[:, :count] * weights
            )
            self._jog_fade_remaining -= count
        if frames:
            self._last_sample = output[:, -1].copy()
        self.update_rms(output)
        return output

    def update_rms(self, output: np.ndarray) -> None:
        self._rms = float(np.sqrt(np.mean(output**2))) if output.size else 0.0

    def get_position_frames(self) -> int:
        return int(self.position)

    def get_duration_frames(self) -> int:
        data = self.audio_data
        return data.shape[1] if data is not None else 0

    def get_waveform_data(self, max_points: int | None = None) -> np.ndarray:
        max_points = (
            self._settings["waveform_points"] if max_points is None else max_points
        )
        if max_points <= 0:
            raise ValueError("max_points debe ser positivo")
        data = self.audio_data
        if data is None:
            return np.array([], dtype="float32")
        if (
            self._track.waveform is not None
            and max_points == self._settings["waveform_points"]
        ):
            return self._track.waveform
        return peak_overview(data, max_points)

    def get_rms(self) -> float:
        return self._rms
