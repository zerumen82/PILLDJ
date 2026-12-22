"""Hot Cues locales: metadatos pequeños, worker único y reemplazo atómico.

El callback solo publica cambios inmutables en memoria. Nunca usa este servicio.
Los locks protegen exclusivamente memoria compartida entre Qt y los workers.
"""

import hashlib
import json
import logging
import math
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Lock

from audio.deck import AudioTrack, Deck

from .config import get_config
from .identity import data_directory

logger = logging.getLogger(__name__)


class HotCueStore:
    def __init__(self, directory: Path | None = None):
        settings = get_config()["performance"]
        relative = Path(settings["cue_directory"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("performance.cue_directory debe ser una carpeta relativa")
        self.directory = (
            Path(directory) if directory is not None else data_directory() / relative
        )
        self._slots = settings["hotcue_slots"]
        self._records: dict[str, tuple[float | None, ...]] = {}
        self._blocked: set[str] = set()
        self._dirty: set[str] = set()
        self._scheduled: set[str] = set()
        self._lock = Lock()
        self._errors = SimpleQueue()
        self._closed = False
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hotcues")

    def _report(self, key: str, exc: Exception) -> None:
        message = f"Hot Cues sin guardar/recuperar ({key}): {exc}"
        logger.error("%s", message)
        self._errors.put(message)

    def _read(self, key: str) -> None:
        with self._lock:
            if key in self._records:
                return
        points = (None,) * self._slots
        try:
            path = self.directory / f"{key}.json"
            if path.exists():
                doc = json.loads(path.read_text(encoding="utf-8"))
                values = doc["points_seconds"]
                if (
                    type(doc["version"]) is not int
                    or doc["version"] != 1
                    or doc["key"] != key
                    or not isinstance(values, list)
                    or len(values) != self._slots
                    or any(
                        value is not None
                        and (
                            type(value) not in (int, float)
                            or not math.isfinite(value)
                            or value < 0
                        )
                        for value in values
                    )
                ):
                    raise ValueError("Formato o posiciones inválidos")
                points = tuple(values)
        except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
            with self._lock:
                self._blocked.add(key)
            self._report(key, exc)
        with self._lock:
            self._records[key] = points

    def prepare_track(self, deck: Deck, filepath: str) -> AudioTrack:
        """Decodificar/identificar/restaurar en el worker de carga, nunca en Qt."""
        path = Path(filepath)
        before = path.stat()
        track = deck.prepare(filepath)
        with path.open("rb") as source:
            key = hashlib.file_digest(source, "sha256").hexdigest()
        after = path.stat()
        fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
        if any(getattr(before, field) != getattr(after, field) for field in fields):
            raise OSError("La pista cambió mientras se cargaba; vuelve a cargarla")
        with self._lock:
            if self._closed:
                raise RuntimeError("Persistencia de Hot Cues cerrada")
            pending = self._worker.submit(self._read, key)
        pending.result()
        return self.refresh(replace(track, cue_key=key), deck.sample_rate)

    def refresh(self, track: AudioTrack, sample_rate: int) -> AudioTrack:
        """Releer solo memoria al aceptar la carga; no aplicar restauraciones tardías."""
        with self._lock:
            values = self._records[track.cue_key]
        frames = track.data.shape[1]
        points = tuple(
            None
            if value is None or value >= frames / sample_rate
            else min(frames - 1, round(value * sample_rate))
            for value in values
        )
        return replace(track, hotcues=points)

    def collect(self, deck: Deck) -> None:
        """Qt recoge cambios por slot: un deck no borra los otros slots del otro."""
        for key, slot, seconds in deck.take_hotcue_changes():
            with self._lock:
                if self._closed:
                    raise RuntimeError("Persistencia de Hot Cues cerrada")
                values = list(self._records[key])
                values[slot] = seconds
                self._records[key] = tuple(values)
                self._dirty.add(key)
                if key not in self._scheduled:
                    self._scheduled.add(key)
                    self._worker.submit(self._write, key)

    def _write(self, key: str) -> None:
        with self._lock:
            self._scheduled.discard(key)
            if key in self._blocked:
                return
            points = self._records[key]
        temporary = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.directory,
                prefix=f".{key}-",
                suffix=".tmp",
                delete=False,
            ) as output:
                temporary = Path(output.name)
                json.dump(
                    {"version": 1, "key": key, "points_seconds": points},
                    output,
                    allow_nan=False,
                )
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, self.directory / f"{key}.json")
            with self._lock:
                if self._records[key] is points:
                    self._dirty.discard(key)
        except (OSError, ValueError) as exc:
            self._report(key, exc)
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError as exc:
                    self._report(key, exc)

    def pop_errors(self) -> list[str]:
        messages = []
        while True:
            try:
                messages.append(self._errors.get_nowait())
            except Empty:
                return messages

    def flush(self) -> None:
        """Barrera para cierre/verificación, nunca desde un timer ni el callback."""
        with self._lock:
            if self._closed:
                return
            pending = [self._worker.submit(self._write, key) for key in self._dirty]
            pending.append(self._worker.submit(lambda: None))
        for future in pending:
            future.result()

    def close(self) -> None:
        self.flush()
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self._worker.shutdown(wait=True)
