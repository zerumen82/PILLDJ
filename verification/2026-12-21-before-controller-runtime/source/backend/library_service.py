"""Catálogo en memoria y MIX persistente: una autoridad, sin widgets ni audio I/O."""

import logging
import math
import os
import stat
import threading
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from queue import Empty, Full, Queue
from uuid import uuid4

import soundfile as sf

from utils.config import get_config
from utils.library_store import database_path, read_features, read_mix, write_mix

from .coordinator import Coordinator, coordinated

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LibraryEntry:
    path: str
    duration: float | None = None
    bpm: float | None = None
    note: str | None = None
    status: str = "Leyendo"
    error: str | None = None


class LibraryConflict(ValueError):
    """La revisión o generación de la consulta ya no es la actual."""


class LibraryService:
    def __init__(self, *, coordinator=None):
        self.settings = get_config()["library"]
        self.store_path = database_path()
        self.entries: dict[str, LibraryEntry] = {}
        self.revision = self.mix_revision = 0
        self._entry_revisions: dict[str, int] = {}
        self._analyzed = set()
        self.mix_rows = []
        self.mix_ready = False
        self.saved_mix_ids = ()
        self.saved_mix_revision = 0
        self.current_folder = ""
        self.folder_paths = set()
        self.generation = 0
        self.folder_revision = 0
        self.browsing = False
        self.scans_pending = 0
        self.progress, self.error = "", None
        self._analysis_generation = 0
        self._analysis_running = False
        self._analysis_request_generation = None
        self.analysis_completed = self.analysis_total = 0
        self._analysis_cancel = threading.Event()
        self._analysis_paused = threading.Event()
        self._browse_cancel = threading.Event()
        self._closed = threading.Event()
        self.closed = False
        self._events = Queue(maxsize=self.settings["job_queue_size"])
        self._scan_jobs = Queue(maxsize=self.settings["job_queue_size"])
        self._info_jobs = Queue()
        # Solo el último estado pendiente de MIX, no una historia de snapshots.
        self._saves = Queue(maxsize=1)
        self._persist_error = None
        self._persisted = None
        self._threads = []
        self._owns_coordinator = coordinator is None
        self.coordinator = coordinator or Coordinator(self.tick)
        for target, name in (
            (self._metadata_worker, "library-info"),
            (self._scan_worker, "library-scan"),
            (self._persist, "library-mix-store"),
        ):
            self._start(target, name)

    @staticmethod
    def key(path: str) -> str:
        return os.path.normcase(os.path.abspath(path))

    def _touch(self):
        self.revision += 1

    def _entry(self, entry):
        key = self.key(entry.path)
        if self.entries.get(key) != entry:
            self.entries[key] = entry
            self._touch()
            self._entry_revisions[key] = self.revision

    def _start(self, target, name):
        self._threads = [thread for thread in self._threads if thread.is_alive()]
        thread = threading.Thread(target=target, name=name, daemon=True)
        self._threads.append(thread)
        thread.start()

    def _check_open(self):
        if self.closed:
            raise RuntimeError("Biblioteca cerrada")

    @coordinated
    def add_files(self, paths: list[str]) -> None:
        self._check_open()
        if not isinstance(paths, list) or any(
            not isinstance(path, str) or not path for path in paths
        ):
            raise ValueError("Rutas de biblioteca inválidas")
        for path in paths:
            absolute = os.path.abspath(path)
            key = self.key(absolute)
            if key not in self.entries:
                self._entry(LibraryEntry(absolute))
                self._info_jobs.put((key, absolute))

    def _post(self, event):
        while not self._closed.is_set():
            try:
                self._events.put(
                    event, timeout=get_config()["analysis"]["worker_poll_seconds"]
                )
                return
            except Full:
                pass

    def _metadata_worker(self):
        while not self._closed.is_set():
            try:
                key, path = self._info_jobs.get(
                    timeout=get_config()["analysis"]["worker_poll_seconds"]
                )
            except Empty:
                continue
            duration, error, cached = None, None, None
            try:
                duration = sf.info(path).duration
                try:
                    cached = read_features(path, self.store_path)
                except Exception as exc:
                    logger.warning(
                        "Caché no disponible: archivo=%s error=%s", path, exc
                    )
            except Exception as exc:
                error = str(exc)
                logger.warning(
                    "Metadatos no disponibles: archivo=%s error=%s", path, exc
                )
            self._post(("info", key, (duration, error, cached)))

    @coordinated
    def update_analysis(self, path: str, bpm: float | None, note: str | None):
        self._check_open()
        if (
            bpm is not None
            and (type(bpm) not in (int, float) or not math.isfinite(bpm) or bpm <= 0)
        ) or (note is not None and not isinstance(note, str)):
            raise ValueError("Metadatos de análisis inválidos")
        self.add_files([path])
        key = self.key(path)
        self._analyzed.add(key)
        self._entry(
            replace(
                self.entries[key],
                bpm=bpm,
                note=note,
                status="Analizado" if bpm else "Tempo no detectado",
            )
        )

    @coordinated
    def import_folder(self, folder: str):
        self._check_open()
        if not isinstance(folder, str) or not folder:
            raise ValueError("Carpeta inválida")
        self._queue_scan(
            ("import", None, os.path.abspath(folder), True, threading.Event())
        )
        self.scans_pending += 1
        self._touch()

    @coordinated
    def browse_folder(self, folder: str, recursive: bool = False):
        self._check_open()
        if not isinstance(folder, str) or not folder or type(recursive) is not bool:
            raise ValueError("Carpeta o recursión inválida")
        generation = self.generation + 1
        cancel = threading.Event()
        self._queue_scan(
            ("browse", generation, os.path.abspath(folder), recursive, cancel)
        )
        self._browse_cancel.set()
        self._browse_cancel = cancel
        self.generation = generation
        self.current_folder = os.path.abspath(folder)
        self.folder_paths = set()
        self.browsing = True
        self.folder_revision += 1
        self.error = None
        self._analysis_request_generation = None
        self._touch()
        return generation

    def _queue_scan(self, job):
        try:
            self._scan_jobs.put_nowait(job)
        except Full as exc:
            raise BufferError("Cola de carpetas llena") from exc

    def _scan_worker(self):
        while not self._closed.is_set():
            try:
                mode, generation, folder, recursive, cancel = self._scan_jobs.get(
                    timeout=get_config()["analysis"]["worker_poll_seconds"]
                )
            except Empty:
                continue
            batch, visited = [], set()
            follow = mode == "import" and self.settings["follow_symlinks"]

            def report_error(error):
                self._post((mode + "_error", generation, str(error)))

            def linked(path):
                attributes = getattr(path.lstat(), "st_file_attributes", 0)
                return path.is_symlink() or bool(
                    attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
                )

            try:
                for directory, directories, filenames in os.walk(
                    folder, followlinks=follow, onerror=report_error
                ):
                    if self._closed.is_set() or cancel.is_set():
                        break
                    canonical = os.path.normcase(os.path.realpath(directory))
                    if canonical in visited:
                        directories.clear()
                        continue
                    visited.add(canonical)
                    retained = []
                    if recursive:
                        for name in directories:
                            try:
                                if follow or not linked(Path(directory) / name):
                                    retained.append(name)
                            except OSError as exc:
                                report_error(exc)
                    directories[:] = retained
                    for filename in filenames:
                        if self._closed.is_set() or cancel.is_set():
                            break
                        path = Path(directory) / filename
                        if path.suffix.casefold() not in self.settings["extensions"]:
                            continue
                        try:
                            if not follow and linked(path):
                                continue
                            batch.append(os.path.abspath(path))
                        except OSError as exc:
                            report_error(exc)
                            continue
                        if len(batch) >= self.settings["scan_batch_size"]:
                            self._post((mode, generation, batch))
                            batch = []
                if batch and not cancel.is_set():
                    self._post((mode, generation, batch))
            except OSError as exc:
                report_error(exc)
            finally:
                self._post((mode + "_done", generation, None))

    @coordinated
    def begin_analysis(self, scope="collection"):
        self._check_open()
        if scope not in ("collection", "folder", "mix"):
            raise ValueError("Ámbito de análisis inválido")
        if self._analysis_running:
            return self._analysis_generation
        if scope == "folder" and self.browsing:
            self._analysis_request_generation = self.generation
            self.progress = "Esperando carpeta…"
            self._touch()
            return self._analysis_generation
        paths = (
            sorted(self.folder_paths)
            if scope == "folder"
            else list(dict.fromkeys(row["path"] for row in self.mix_rows))
            if scope == "mix"
            else [entry.path for entry in self.entries.values()]
        )
        self._analysis_generation += 1
        generation = self._analysis_generation
        self._analysis_cancel = cancel = threading.Event()
        self._analysis_paused.clear()
        self._analysis_running = True
        self.analysis_completed, self.analysis_total = 0, len(paths)
        self.progress = f"Analizando 0/{len(paths)}"
        self.error = None
        self._touch()

        def work():
            from utils.analysis import analyze_in_process

            for index, path in enumerate(paths):
                while self._analysis_paused.is_set() and not cancel.wait(
                    get_config()["analysis"]["worker_poll_seconds"]
                ):
                    if self._closed.is_set():
                        return
                if self._closed.is_set() or cancel.is_set():
                    break
                try:
                    features = analyze_in_process(path, cancel)
                    if features is not None and not cancel.is_set():
                        self._post(("analysis", (generation, path), features))
                except Exception as exc:
                    self._post(("analysis_error", (generation, path), str(exc)))
                self._post(("progress", (generation, index + 1), len(paths)))
            self._post(("analysis_done", generation, None))

        self._start(work, "library-analysis")
        return generation

    @coordinated
    def pause_analysis(self, paused=None):
        if paused is None:
            paused = not self._analysis_paused.is_set()
        if type(paused) is not bool:
            raise ValueError("Pausa inválida")
        self._analysis_paused.set() if paused else self._analysis_paused.clear()
        self._touch()

    @coordinated
    def cancel_analysis(self):
        self._analysis_cancel.set()
        self._analysis_request_generation = None
        self._touch()

    def _check_mix(self, revision):
        self._check_open()
        if not self.mix_ready:
            raise ValueError("MIX todavía no está disponible")
        if revision is not None and (
            type(revision) is not int or revision != self.mix_revision
        ):
            raise LibraryConflict("La revisión MIX ha cambiado")

    def _mix_changed(self):
        self.mix_revision += 1
        self._touch()
        snapshot = (self.mix_revision, [dict(row) for row in self.mix_rows])
        try:
            self._saves.get_nowait()
        except Empty:
            pass
        self._saves.put_nowait(snapshot)

    @coordinated
    def mix_add(self, paths, destination=None, *, revision=None):
        self._check_mix(revision)
        if not isinstance(paths, list) or any(
            not isinstance(path, str) or not path for path in paths
        ):
            raise ValueError("Rutas MIX inválidas")
        if destination is not None and (
            type(destination) is not int or not 0 <= destination <= len(self.mix_rows)
        ):
            raise ValueError("Destino MIX fuera de rango")
        rows = [
            {"id": uuid4().hex, "path": os.path.abspath(path)}
            for path in paths
            if Path(path).suffix.casefold() in self.settings["extensions"]
        ]
        if rows:
            position = len(self.mix_rows) if destination is None else destination
            self.mix_rows[position:position] = rows
            self.add_files([row["path"] for row in rows])
            self._mix_changed()

    def _identifiers(self, identifiers):
        if (
            not isinstance(identifiers, (list, tuple, set))
            or not identifiers
            or any(
                not isinstance(identifier, str) or not identifier
                for identifier in identifiers
            )
            or len(set(identifiers)) != len(identifiers)
        ):
            raise ValueError("IDs MIX inválidos")
        chosen = set(identifiers)
        if not chosen <= {row["id"] for row in self.mix_rows}:
            raise ValueError("ID MIX no disponible")
        return chosen

    @coordinated
    def mix_move(self, identifiers, destination, *, revision=None):
        self._check_mix(revision)
        chosen = self._identifiers(identifiers)
        if type(destination) is not int or not 0 <= destination <= len(self.mix_rows):
            raise ValueError("Destino MIX fuera de rango")
        selected = [row for row in self.mix_rows if row["id"] in chosen]
        offset = sum(row["id"] in chosen for row in self.mix_rows[:destination])
        remaining = [row for row in self.mix_rows if row["id"] not in chosen]
        position = destination - offset
        rows = remaining[:position] + selected + remaining[position:]
        if rows != self.mix_rows:
            self.mix_rows = rows
            self._mix_changed()

    @coordinated
    def mix_remove(self, identifiers, *, revision=None):
        self._check_mix(revision)
        chosen = self._identifiers(identifiers)
        self.mix_rows = [row for row in self.mix_rows if row["id"] not in chosen]
        self._mix_changed()

    def _persist(self):
        try:
            rows = read_mix(self.store_path)
            if any(
                not row["id"] or not row["path"] or not Path(row["path"]).is_absolute()
                for row in rows
            ) or len({row["id"] for row in rows}) != len(rows):
                raise ValueError("IDs o rutas de MIX guardado inválidos")
            self._post(("mix_restore", rows, None))
        except Exception as exc:
            self._post(("mix_restore_error", str(exc), None))
        while not self._closed.is_set() or not self._saves.empty():
            try:
                revision, rows = self._saves.get(
                    timeout=get_config()["analysis"]["worker_poll_seconds"]
                )
            except Empty:
                continue
            try:
                write_mix(rows, self.store_path)
                self._persisted = (revision, tuple(row["id"] for row in rows))
                self._persist_error = None
                self._post(("mix_saved", revision, tuple(row["id"] for row in rows)))
            except Exception as exc:
                self._persist_error = str(exc)
                logger.exception("No se pudo guardar MIX: revisión=%s", revision)
                self._post(("save_error", str(exc), None))

    @coordinated
    def tick(self):
        if self.closed:
            return
        for _ in range(self.settings["scan_batch_size"]):
            try:
                event, first, second = self._events.get_nowait()
            except Empty:
                break
            if (
                event in ("analysis", "analysis_error", "progress")
                and first[0] != self._analysis_generation
            ):
                continue
            if event.startswith("browse") and first != self.generation:
                continue
            if event == "info":
                entry = self.entries.get(first)
                if entry is None:
                    continue
                duration, error, cached = second
                bpm, note, status = entry.bpm, entry.note, entry.status
                if first not in self._analyzed:
                    if cached is not None:
                        bpm, note = cached["bpm"], cached["key"]
                    status = "Analizado" if bpm else "Sin análisis BPM"
                self._entry(
                    replace(
                        entry,
                        duration=duration,
                        bpm=bpm,
                        note=note,
                        status="Error de lectura" if error else status,
                        error=error,
                    )
                )
            elif event in ("browse", "import"):
                if event == "browse":
                    self.folder_paths.update(second)
                    self.folder_revision += 1
                self.add_files(second)
            elif event == "browse_done":
                self.browsing = False
                if self._analysis_request_generation == first:
                    self._analysis_request_generation = None
                    self.begin_analysis("folder")
            elif event == "import_done":
                self.scans_pending = max(0, self.scans_pending - 1)
            elif event == "analysis":
                if not self._analysis_cancel.is_set():
                    self.update_analysis(first[1], second.bpm, second.key)
            elif event == "progress":
                self.analysis_completed = first[1]
                self.progress = f"Analizando {first[1]}/{second}"
            elif event == "analysis_done" and first == self._analysis_generation:
                self._analysis_running = False
                self.progress = (
                    "Análisis cancelado"
                    if self._analysis_cancel.is_set()
                    else "Análisis terminado"
                )
            elif event == "analysis_error":
                self.error = second
                self.progress = f"Error: {Path(first[1]).name}"
            elif event == "mix_restore":
                self.mix_rows = [
                    {"id": row["id"], "path": os.path.abspath(row["path"])}
                    for row in first
                ]
                self.mix_revision += 1
                self.mix_ready = True
                self.saved_mix_revision = self.mix_revision
                self.saved_mix_ids = tuple(row["id"] for row in self.mix_rows)
                self.add_files([row["path"] for row in self.mix_rows])
            elif event == "mix_saved":
                self.saved_mix_revision, self.saved_mix_ids = first, second
            elif event in (
                "mix_restore_error",
                "save_error",
                "browse_error",
                "import_error",
            ):
                self.error = (
                    second if event in ("browse_error", "import_error") else first
                )
                self.progress = "Error de archivos"
                if event == "browse_error":
                    self._analysis_request_generation = None
            self._touch()

    @coordinated(allow_closed=True)
    def snapshot(self):
        return dict(
            revision=self.revision,
            mix_revision=self.mix_revision,
            mix_ready=self.mix_ready,
            saved_mix_revision=self.saved_mix_revision,
            saved_mix_ids=list(self.saved_mix_ids),
            current_folder=self.current_folder,
            folder_generation=self.generation,
            folder_revision=self.folder_revision,
            browsing=self.browsing,
            scans_pending=self.scans_pending,
            progress=self.progress,
            error=self.error,
            analysis_generation=self._analysis_generation,
            analysis_running=self._analysis_running,
            analysis_paused=self._analysis_paused.is_set(),
            analysis_completed=self.analysis_completed,
            analysis_total=self.analysis_total,
            entry_count=len(self.entries),
            mix_count=len(self.mix_rows),
            closed=self.closed,
        )

    @coordinated
    def view_changes(self, after: int):
        changed = sorted(
            (revision, key)
            for key, revision in self._entry_revisions.items()
            if revision > after
        )[: self.settings["scan_batch_size"]]
        cursor = (
            changed[-1][0]
            if len(changed) == self.settings["scan_batch_size"]
            else self.revision
        )
        return dict(
            entries=[self.entries[key] for _, key in changed],
            cursor=cursor,
            state=self.snapshot(),
        )

    @coordinated
    def mix_snapshot(self):
        return dict(
            rows=[dict(row) for row in self.mix_rows],
            revision=self.mix_revision,
            ready=self.mix_ready,
        )

    @coordinated
    def folder_snapshot(self):
        return set(self.folder_paths)

    @coordinated
    def query(
        self, *, scope="collection", text="", offset=0, limit=None, revision=None
    ):
        self._check_open()
        if (
            scope not in ("collection", "folder", "mix")
            or not isinstance(text, str)
            or type(offset) is not int
            or offset < 0
        ):
            raise ValueError("Consulta de biblioteca inválida")
        maximum = self.settings["query_page_size"]
        limit = maximum if limit is None else limit
        if type(limit) is not int or not 0 < limit <= maximum:
            raise ValueError("Tamaño de página inválido")
        if revision is not None and (
            type(revision) is not int or revision != self.revision
        ):
            raise LibraryConflict("La revisión del catálogo ha cambiado")
        source = (
            self.mix_rows
            if scope == "mix"
            else (
                {"path": entry.path}
                for entry in self.entries.values()
                if scope != "folder" or entry.path in self.folder_paths
            )
        )
        rows, total = [], 0
        needle = text.casefold()
        for item in source:
            entry = self.entries[self.key(item["path"])]
            name = Path(entry.path).name
            if needle and not any(
                needle in value.casefold()
                for value in (
                    name,
                    f"{entry.bpm:.1f}" if entry.bpm else "",
                    entry.note or "",
                    entry.status,
                )
            ):
                continue
            if offset <= total < offset + limit:
                rows.append(
                    {
                        **asdict(entry),
                        **item,
                        "name": name,
                        "order": total + 1 if scope == "mix" else None,
                    }
                )
            total += 1
        return dict(
            revision=self.revision,
            mix_revision=self.mix_revision,
            scope=scope,
            offset=offset,
            next_offset=offset + len(rows) if offset + len(rows) < total else None,
            total=total,
            rows=rows,
        )

    def close(self):
        if self._owns_coordinator:
            self.coordinator.close(self._close_owned)
        else:
            self.coordinator.call(self._close_owned)

    def _close_owned(self):
        if self.closed:
            return
        self.closed = True
        self._closed.set()
        self._analysis_cancel.set()
        self._browse_cancel.set()
        deadline = time.perf_counter() + get_config()["analysis"]["worker_stop_seconds"]
        for worker in self._threads:
            worker.join(timeout=max(0.0, deadline - time.perf_counter()))
        alive = [worker.name for worker in self._threads if worker.is_alive()]
        if alive:
            raise TimeoutError(
                "Workers de biblioteca aún cerrándose: " + ", ".join(alive)
            )
        if self._persisted is not None:
            self.saved_mix_revision, self.saved_mix_ids = self._persisted
        if self._persist_error is not None:
            self.error = self._persist_error
            self.progress = "Error de archivos"
            raise RuntimeError("No se pudo guardar MIX al cerrar: " + self.error)
