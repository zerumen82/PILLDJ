"""Carga, análisis y controles de un deck fuera de la capa de presentación."""

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass
from queue import Empty, SimpleQueue
from typing import Callable
from uuid import uuid4

import numpy as np

from audio.deck import AudioTrack, Deck, peak_overview
from utils.analysis import TrackFeatures, analyze_in_process
from utils.config import get_config
from utils.hotcues import HotCueStore

from .coordinator import coordinated
from .performance_service import PerformanceService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LoadEvent:
    generation: int
    phase: str
    value: object
    filepath: str


class DeckService:
    """El coordinador consume resultados; los workers solo preparan/publican datos."""

    def __init__(
        self, deck: Deck, name: str, cue_store: HotCueStore, peers: tuple[Deck, ...]
    ):
        self.deck, self.name, self.cue_store = deck, name, cue_store
        self.peers = peers
        self.settings = get_config()
        self.results = SimpleQueue()
        self.generation = 0
        self.cancel = threading.Event()
        self.workers: list[tuple[threading.Thread, threading.Event]] = []
        self.closed = False
        self.filepath = ""
        self.features: TrackFeatures | None = None
        self.active_generation = 0
        self.track_id: str | None = None
        self._next_track_id: str | None = None
        self._published_track: AudioTrack | None = None
        self.phase = "idle"
        self.error: str | None = None
        self.knob_values: dict[str, float] = {}
        self.on_load_requested: Callable[[str, int], None] | None = None
        self.coordinator = None
        self._view_events = deque()
        self.load_request = (0, "")
        self.performance = PerformanceService(deck, name)

    @coordinated(allow_closed=True)
    def collect_hotcues(self) -> None:
        for deck in self.peers:
            self.cue_store.collect(deck)

    @coordinated
    def load(self, filepath: str) -> int:
        if self.closed:
            raise RuntimeError("Servicio de deck cerrado")
        self.performance.release_owner()
        self.collect_hotcues()
        self.cancel.set()
        self.cancel = threading.Event()
        self.generation += 1
        self.filepath = filepath
        self.load_request = (self.generation, filepath)
        self._view_events.clear()
        if self.on_load_requested is not None:
            self.on_load_requested(filepath, self.generation)
        self._next_track_id = uuid4().hex
        self.phase, self.error = "preparing", None
        generation, cancel = self.generation, self.cancel
        deck, results = self.deck, self.results

        def work():
            try:
                track = self.cue_store.prepare_track(deck, filepath)
                if cancel.is_set():
                    return
                results.put((generation, "loaded", track))
                features = analyze_in_process(filepath, cancel)
                if features is not None and not cancel.is_set():
                    results.put((generation, "analysis", features))
            except Exception as exc:
                if cancel.is_set():
                    return
                logger.exception(
                    "Error de carga/análisis: deck=%s archivo=%s", self.name, filepath
                )
                if not cancel.is_set():
                    results.put((generation, "error", str(exc)))

        thread = threading.Thread(
            target=work, daemon=True, name=f"analysis-{self.name}"
        )
        self.workers = [
            (worker, signal) for worker, signal in self.workers if worker.is_alive()
        ]
        self.workers.append((thread, cancel))
        thread.start()
        return generation

    def _consume_results(self) -> None:
        while True:
            try:
                generation, phase, value = self.results.get_nowait()
            except Empty:
                break
            if self.closed or generation != self.generation:
                continue
            if phase == "loaded":
                self.collect_hotcues()
                track = self.cue_store.refresh(value, self.deck.sample_rate)
                self.deck.load_track(track)
                self._published_track = track
                self.track_id = self._next_track_id
                self.active_generation = generation
                self.phase = "analyzing"
                self.deck.bpm = None
                self.features = None
                self.restore_controls()
                if getattr(self, "library", None) is not None:
                    self.library.add_files([self.filepath])
            elif phase == "analysis":
                self.features = value
                self.deck.bpm = value.bpm
                self.deck.set_beat_times(value.beat_times)
                self.phase = "ready"
                if getattr(self, "library", None) is not None:
                    self.library.update_analysis(self.filepath, value.bpm, value.key)
            elif phase == "error":
                self.phase, self.error = "error", str(value)
            elif phase == "stems":
                track, bank = value
                if self.deck._track is not track:
                    continue
                self.deck.attach_stems(bank)
            event = LoadEvent(generation, phase, value, self.filepath)
            self._view_events.append(event)

    @coordinated(allow_closed=True)
    def _take_view_events(self) -> list[LoadEvent]:
        if self.closed:
            self._view_events.clear()
            return []
        self._consume_results()
        events = list(self._view_events)
        self._view_events.clear()
        return events

    def poll(
        self, on_event: Callable[[LoadEvent], None] | None = None
    ) -> list[LoadEvent]:
        # Los callbacks de presentación se ejecutan en el hilo del llamante, no
        # en el coordinador. La aplicación del estado ya ocurrió en el propietario.
        events = self._take_view_events()
        events = [
            event
            for event in events
            if not self.closed and event.generation == self.generation
        ]
        if on_event is not None:
            for event in events:
                if event.generation == self.generation:
                    on_event(event)
        return events

    @coordinated
    def seed_controls(self, values: dict[str, float]) -> None:
        for name, value in values.items():
            if name not in self.knob_values:
                self.set_gain(value) if name == "gain" else self.set_eq(name, value)

    @coordinated
    def restore_controls(self) -> None:
        for name, value in tuple(self.knob_values.items()):
            self.set_gain(value) if name == "gain" else self.set_eq(name, value)

    @coordinated
    def set_eq_mode(self, mode: str) -> None:
        self.deck.set_eq_mode(mode)
        self.restore_controls()

    @coordinated
    def set_gain(self, value: float) -> float:
        self.knob_values["gain"] = value
        db = (value - 0.5) * 2 * self.settings["mixer"]["gain_limit_db"]
        self.deck.set_gain_db(db)
        return db

    @coordinated
    def set_volume(self, value: float) -> None:
        self.deck.set_volume(value)

    @coordinated
    def set_pitch(self, semitones: float) -> None:
        self.deck.set_pitch(semitones)

    @coordinated
    def set_eq(self, band: str, value: float) -> None:
        if band not in ("low", "mid", "high", "aux"):
            raise ValueError("Banda de control desconocida: " + band)
        self.knob_values[band] = value
        deck = self.deck
        if band == "aux":
            if deck.eq_mode == "stems":
                deck.set_stem_control(3, value)
                return
            if deck.effects.eq.mode != "four_band":
                return
            name = "high_mid"
        else:
            if deck.eq_mode in self.settings["stems"]["modes"]:
                deck.set_stem_control({"low": 0, "mid": 1, "high": 2}[band], value)
                return
            name = (
                "low_mid"
                if band == "mid" and deck.effects.eq.mode == "four_band"
                else band
            )
        db = (value - 0.5) * 2 * self.settings["effects"]["eq_limit_db"]
        deck.effects.eq.set_band(name, db)

    @coordinated
    def cue(self) -> None:
        self.deck.stop()
        self.deck.seek(0)
        self.deck.play()

    @coordinated
    def play_pause(self) -> None:
        if self.deck.auditioning or not self.deck.playing:
            self.deck.play()
        else:
            self.deck.pause()

    @coordinated(allow_closed=True)
    def snapshot(self) -> dict:
        deck = self.deck
        managed = (
            self._published_track is not None and deck._track is self._published_track
        )
        rendered = managed and deck._render_track is self._published_track
        loop_region = deck.loop_region
        return {
            "track_id": self.track_id if managed else None,
            "generation": self.active_generation if managed else None,
            "filename": deck.filename,
            "duration_seconds": deck.get_duration_frames() / deck.sample_rate,
            "requested_playing": deck.playing,
            "rendered_playing": bool(deck._render_playing) if rendered else None,
            "position_seconds": deck.get_position_frames() / deck.sample_rate
            if rendered
            else None,
            "rms": deck.get_rms() if rendered else None,
            "bpm": deck.bpm,
            "sync_status": deck.sync_status,
            "performance": self.performance.snapshot(),
            "rendered_performance": {
                "jogging": bool(deck.jogging),
                "rolling": bool(deck.rolling),
                "slicing": bool(deck.slicing),
                "hotcue_seconds": [
                    point / deck.sample_rate if point is not None else None
                    for point in deck.hotcues
                ],
                "loop_region_seconds": [
                    point / deck.sample_rate for point in loop_region
                ]
                if loop_region is not None
                else None,
                "loop_length_beats": deck.loop_length_beats,
            }
            if rendered
            else None,
            "requested_controls": {
                "gain_db": deck.gain_db,
                "volume": deck.volume,
                "pitch": deck.get_pitch(),
                "eq_mode": deck.eq_mode,
                "knobs": dict(self.knob_values),
            },
            "load": {
                "generation": self.generation,
                "phase": self.phase,
                "path": self.filepath,
                "error": self.error,
            },
        }

    @coordinated
    def waveform(self, max_points: int) -> np.ndarray:
        if (
            type(max_points) is not int
            or not 0 < max_points <= self.settings["deck"]["waveform_points"]
        ):
            raise ValueError("Resolución de onda fuera de límite")
        if (
            self._published_track is None
            or self.deck._track is not self._published_track
        ):
            raise ValueError("La carga no pertenece al servicio")
        values = self._published_track.waveform
        if values is None:
            raise RuntimeError("La carga no tiene resumen de onda preparado")
        # Trabajar solo sobre el resumen inmutable, nunca recorrer PCM en una petición.
        return (
            values
            if len(values) <= max_points
            else peak_overview(values[None, :], max_points)
        )

    @coordinated(allow_closed=True)
    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.performance.close()
        self.on_load_requested = None
        self.phase = "closed"
        self.cancel.set()
        analysis = self.settings["analysis"]
        deadline = (
            time.monotonic()
            + 2 * analysis["worker_stop_seconds"]
            + analysis["worker_poll_seconds"]
        )
        for _, signal in self.workers:
            signal.set()
        for thread, _ in self.workers:
            thread.join(timeout=max(0.0, deadline - time.monotonic()))
            if thread.is_alive():
                logger.warning(
                    "Carga aún cerrándose: deck=%s hilo=%s", self.name, thread.name
                )
