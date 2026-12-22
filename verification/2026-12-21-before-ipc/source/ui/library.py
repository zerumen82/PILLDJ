import logging
import os
import stat
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from queue import Empty, Queue, SimpleQueue
from typing import Callable

import soundfile as sf
from PyQt6.QtCore import QMimeData, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QStandardItem, QStandardItemModel
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMenu,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
)

from utils.config import get_config

from .drag_drop import choose_file_copy
from .file_workspace import FileWorkspace, FolderProxy
from .hardware import HardwareButton as QPushButton
from .hardware import HardwarePanel

logger = logging.getLogger(__name__)
PATH_ROLE = int(Qt.ItemDataRole.UserRole)
SORT_ROLE = PATH_ROLE + 1


def audio_file_filter() -> str:
    extensions = " ".join(
        "*" + extension for extension in get_config()["library"]["extensions"]
    )
    return f"Audio ({extensions})"


@dataclass
class LibraryEntry:
    path: str
    duration: float | None = None
    bpm: float | None = None
    note: str | None = None
    status: str = "Leyendo"


class TrackModel(QStandardItemModel):
    def supportedDragActions(self):
        return Qt.DropAction.CopyAction

    def mimeData(self, indexes) -> QMimeData:
        paths = dict.fromkeys(
            self.index(index.row(), 0).data(PATH_ROLE) for index in indexes
        )
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(path) for path in paths if path])
        return mime

    def mimeTypes(self):
        return ["text/uri-list"]


class LibraryWidget(HardwarePanel):
    expand_requested = pyqtSignal()
    load_requested = pyqtSignal(str, object)

    def __init__(self, on_load: Callable[[str, str | None], None], parent=None):
        super().__init__(parent)
        self._on_load = on_load
        self.entries: dict[str, LibraryEntry] = {}
        self._items: dict[str, list[QStandardItem]] = {}
        self._results = SimpleQueue()
        self._scan_results = SimpleQueue()
        self._scans_pending = 0
        self._closed = threading.Event()
        self._threads: list[threading.Thread] = []
        self._info_jobs = Queue()
        self.model = TrackModel(0, 5, self)
        self.model.setHorizontalHeaderLabels(
            ["Archivo", "BPM", "Duración", "Nota", "Estado"]
        )
        self.proxy = FolderProxy(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setSortRole(SORT_ROLE)
        self.view = QTableView()
        self.view.setModel(self.proxy)
        self.view.setSortingEnabled(True)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.view.setAlternatingRowColors(True)
        self.view.setDragEnabled(True)
        self.view.setShowGrid(False)
        self.view.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored
        )
        self.view.setMinimumHeight(
            self.view.horizontalHeader().sizeHint().height()
            + self.view.verticalHeader().defaultSectionSize()
            * get_config()["library"]["minimum_visible_rows"]
            + self.view.frameWidth() * 2
        )
        self.view.verticalHeader().hide()
        self.view.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.view.horizontalHeader().setResizeContentsPrecision(
            get_config()["library"]["header_precision"]
        )
        for column in range(1, 5):
            self.view.horizontalHeader().setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar archivo, BPM o nota…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(
            get_config()["library"]["overlay"]["minimum_search_width"]
        )
        self.search.textChanged.connect(self.proxy.setFilterFixedString)
        self.add_button = QPushButton("Agregar archivos")
        self.folder_button = QPushButton("CARPETA")
        load_a, load_b = QPushButton("Cargar A"), QPushButton("Cargar B")
        load_a.clicked.connect(lambda: self.load_selected("A"))
        load_b.clicked.connect(lambda: self.load_selected("B"))
        self.view.doubleClicked.connect(lambda index: self.load_selected(None))
        toolbar = QHBoxLayout()
        self.toolbar = toolbar
        self.setObjectName("Library")
        self.expand_button = QPushButton("BIBLIOTECA ↗")
        self.expand_button.clicked.connect(self.expand_requested.emit)
        toolbar.addWidget(self.expand_button)
        toolbar.addWidget(self.search, 1)
        toolbar.addWidget(load_a)
        toolbar.addWidget(load_b)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.addLayout(toolbar)
        self.workspace = FileWorkspace(self)
        self._build_toolbar()
        layout.addWidget(self.workspace, 1)
        footer = QHBoxLayout()
        footer.addWidget(self.workspace.folder_label, 1)
        footer.addWidget(self.workspace.progress)
        layout.addLayout(footer)
        info_worker = threading.Thread(
            target=self._read_info_jobs, daemon=True, name="library-info"
        )
        self._threads.append(info_worker)
        info_worker.start()
        self.setAcceptDrops(True)
        self._timer = QTimer(self)
        self._timer.setInterval(get_config()["ui"]["refresh_ms"])
        self._timer.timeout.connect(self._receive)
        self._timer.start()

    def _build_toolbar(self) -> None:
        work = self.workspace
        self.toolbar.insertWidget(1, work.tabs)
        for button in (work.mix_button, work.remove_button, work.analyze_button):
            self.toolbar.addWidget(button)
        self.options_button = QPushButton("ARCHIVO ▾")
        self.options_menu = QMenu(self.options_button)
        for button in (
            self.add_button,
            self.folder_button,
            work.pause_button,
            work.cancel_button,
            work.recursive,
        ):
            button.setParent(self)
            button.hide()
        self.options_menu.addAction("Añadir archivos…", self.add_button.click)
        self.options_menu.addAction("Importar carpeta…", self.folder_button.click)
        self.options_menu.addSeparator()
        self.recursive_action = QAction("Incluir subcarpetas", self.options_menu)
        self.recursive_action.setCheckable(True)
        self.recursive_action.toggled.connect(work.recursive.setChecked)
        work.recursive.toggled.connect(self.recursive_action.setChecked)
        self.options_menu.addAction(self.recursive_action)
        self.pause_action = self.options_menu.addAction(
            "Pausar análisis", work.pause_button.click
        )
        self.options_menu.addAction("Cancelar análisis", work.cancel_button.click)
        self.options_button.setMenu(self.options_menu)
        self.toolbar.addWidget(self.options_button)
        self.options_menu.aboutToShow.connect(self._sync_options)
        work.tabs.currentChanged.connect(self._sync_options)
        self._sync_options()

    def _sync_options(self) -> None:
        self.pause_action.setText(self.workspace.pause_button.text())
        self.recursive_action.setVisible(self.workspace.tabs.currentIndex() == 0)
        self.workspace.recursive.hide()

    def on_load(self, path: str, deck: str | None) -> None:
        self._on_load(path, deck)
        self.load_requested.emit(path, deck)

    def import_folder(self, folder: str) -> None:
        root = Path(folder).resolve()
        if not root.is_dir():
            raise ValueError(f"Carpeta no disponible: {folder}")
        settings = get_config()["library"]
        results, closed = self._scan_results, self._closed
        self._scans_pending += 1

        def scan():
            batch = []
            visited = set()

            def linked(path):
                # Incluye junctions/reparse points Windows, no solo symlinks POSIX.
                attributes = getattr(path.lstat(), "st_file_attributes", 0)
                return path.is_symlink() or bool(
                    attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
                )

            try:
                for directory, directories, filenames in os.walk(
                    root,
                    followlinks=settings["follow_symlinks"],
                    onerror=lambda error: results.put(("error", str(error))),
                ):
                    if closed.is_set():
                        return
                    canonical = os.path.normcase(os.path.realpath(directory))
                    if canonical in visited:
                        directories.clear()
                        continue
                    visited.add(canonical)
                    if not settings["follow_symlinks"]:
                        retained = []
                        for name in directories:
                            try:
                                if not linked(Path(directory) / name):
                                    retained.append(name)
                            except OSError as exc:
                                results.put(("error", str(exc)))
                        directories[:] = retained
                    for filename in filenames:
                        if closed.is_set():
                            return
                        path = Path(directory) / filename
                        if path.suffix.casefold() in settings["extensions"]:
                            if not settings["follow_symlinks"]:
                                try:
                                    if linked(path):
                                        continue
                                except OSError as exc:
                                    results.put(("error", str(exc)))
                                    continue
                            batch.append(str(path))
                            if len(batch) >= settings["scan_batch_size"]:
                                results.put(("files", batch))
                                batch = []
                if batch and not closed.is_set():
                    results.put(("files", batch))
            except OSError as exc:
                results.put(("error", str(exc)))
            finally:
                results.put(("done", None))

        worker = threading.Thread(target=scan, daemon=True, name="library-folder")
        self._threads = [thread for thread in self._threads if thread.is_alive()]
        self._threads.append(worker)
        worker.start()

    @staticmethod
    def _key(path: str) -> str:
        return os.path.normcase(os.path.abspath(path))

    def add_files(self, paths: list[str]) -> None:
        pending = []
        for path in paths:
            absolute = os.path.abspath(path)
            key = self._key(absolute)
            if key in self.entries:
                continue
            entry = LibraryEntry(absolute)
            self.entries[key] = entry
            items = [QStandardItem() for _ in range(self.model.columnCount())]
            self._items[key] = items
            self.model.appendRow(items)
            self._refresh(key)
            pending.append((key, absolute))
        if not pending:
            return
        for job in pending:
            self._info_jobs.put(job)

    def _read_info_jobs(self):
        from utils.library_store import read_features

        while not self._closed.is_set():
            try:
                key, path = self._info_jobs.get(timeout=0.1)
            except Empty:
                continue
            try:
                info = sf.info(path)
                cached = None
                try:
                    cached = read_features(path, self.workspace._store_path)
                except Exception as exc:
                    logger.warning("Caché no disponible para %s: %s", path, exc)
                self._results.put((key, info.duration, None, cached))
            except Exception as exc:
                logger.warning("Metadatos no disponibles: %s: %s", path, exc)
                self._results.put((key, None, str(exc), None))

    def _refresh(self, key: str) -> None:
        entry = self.entries[key]
        duration = entry.duration
        values = [
            Path(entry.path).name,
            f"{entry.bpm:.1f}" if entry.bpm else "—",
            f"{int(duration // 60)}:{int(duration % 60):02d}"
            if duration is not None
            else "—",
            entry.note or "—",
            entry.status,
        ]
        keys = [
            values[0].casefold(),
            entry.bpm or -1,
            duration if duration is not None else -1,
            entry.note or "",
            entry.status,
        ]
        for item, text, sort_key in zip(self._items[key], values, keys):
            item.setText(text)
            item.setData(entry.path, PATH_ROLE)
            item.setData(sort_key, SORT_ROLE)
            item.setToolTip(entry.path)
        if hasattr(self, "workspace"):
            self.workspace.metadata_changed(entry.path)

    def _receive(self) -> None:
        # Un lote por tick impide poblar miles de filas en un solo frame Qt.
        try:
            event, value = self._scan_results.get_nowait()
        except Empty:
            pass
        else:
            if event == "files":
                self.add_files(value)
            elif event == "error":
                logger.warning("Importación de carpeta: %s", value)
                self.folder_button.setToolTip(value)
            elif event == "done":
                self._scans_pending = max(0, self._scans_pending - 1)
        self.folder_button.setText("ESCANEANDO…" if self._scans_pending else "CARPETA")
        self.options_button.setText(
            "ESCANEANDO…" if self._scans_pending else "ARCHIVO ▾"
        )
        for _ in range(get_config()["library"]["scan_batch_size"]):
            try:
                key, duration, error, cached = self._results.get_nowait()
            except Empty:
                break
            if key not in self.entries:
                continue
            entry = self.entries[key]
            entry.duration = duration
            if cached is not None:
                entry.bpm, entry.note = cached["bpm"], cached["key"]
            entry.status = (
                "Error de lectura"
                if error
                else "Analizado"
                if entry.bpm
                else "Sin análisis BPM"
            )
            self._refresh(key)
            if error:
                self._items[key][4].setToolTip(error)

    def update_analysis(self, path: str, bpm: float | None, note: str | None) -> None:
        key = self._key(path)
        if key not in self.entries:
            self.add_files([path])
        entry = self.entries[key]
        entry.bpm, entry.note = bpm, note
        entry.status = "Analizado" if bpm else "Tempo no detectado"
        self._refresh(key)

    def load_selected(self, deck: str | None) -> None:
        if self.workspace.tabs.currentIndex() == 2:
            self.workspace.load_mix(deck)
            return
        index = self.view.currentIndex()
        if not index.isValid():
            return
        source = self.proxy.mapToSource(index)
        path = self.model.index(source.row(), 0).data(PATH_ROLE)
        if path:
            self.on_load(path, deck)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() and choose_file_copy(event):
            event.accept()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls() and choose_file_copy(event):
            event.accept()

    def dropEvent(self, event) -> None:
        if not choose_file_copy(event):
            return
        if self.workspace.tabs.currentIndex() == 2:
            self.workspace.mix_model.add_paths(
                [
                    url.toLocalFile()
                    for url in event.mimeData().urls()
                    if url.isLocalFile()
                ]
            )
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        files = []
        for url in event.mimeData().urls():
            if url.isLocalFile():
                path = Path(url.toLocalFile())
                if path.is_dir():
                    self.import_folder(str(path))
                else:
                    files.append(str(path))
        self.add_files(files)
        event.accept()

    def close_worker(self) -> None:
        self.workspace.close_worker()
        self._closed.set()
        self._timer.stop()
        deadline = time.monotonic() + get_config()["analysis"]["worker_stop_seconds"]
        for thread in self._threads:
            thread.join(timeout=max(0.0, deadline - time.monotonic()))
