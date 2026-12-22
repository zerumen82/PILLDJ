"""Discos y MIX: modelos Qt, lectura/análisis/persistencia en workers."""

import json
import logging
import os
import stat
import threading
import time
import uuid
from pathlib import Path
from queue import Empty, Queue

from PyQt6.QtCore import (
    QAbstractTableModel,
    QDir,
    QMimeData,
    QModelIndex,
    QSortFilterProxyModel,
    Qt,
    QTimer,
    QUrl,
)
from PyQt6.QtGui import QFileSystemModel
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTabBar,
    QTableView,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from utils.config import get_config
from utils.library_store import database_path, read_mix, write_mix

from .drag_drop import choose_file_copy
from .hardware import HardwareButton as QPushButton

PATH_ROLE = int(Qt.ItemDataRole.UserRole)
MIX_MIME = "application/x-pilldj-mix-entries"


class FolderProxy(QSortFilterProxyModel):
    paths: set | None = None

    def filterAcceptsRow(self, row, parent):
        path = self.sourceModel().index(row, 0, parent).data(PATH_ROLE)
        return (self.paths is None or path in self.paths) and super().filterAcceptsRow(
            row, parent
        )


class MixView(QTableView):
    def _route_drag(self, event, handler):
        external = event.mimeData().hasUrls() and not event.mimeData().hasFormat(
            MIX_MIME
        )
        if external and not choose_file_copy(event):
            return
        handler(event)
        if external and event.isAccepted():
            choose_file_copy(event)
            event.accept()

    def dragEnterEvent(self, event):
        self._route_drag(event, super().dragEnterEvent)

    def dragMoveEvent(self, event):
        self._route_drag(event, super().dragMoveEvent)

    def dropEvent(self, event):
        self._route_drag(event, super().dropEvent)


class MixModel(QAbstractTableModel):
    def __init__(self, library, changed):
        super().__init__(library)
        self.library, self.changed = library, changed
        self.rows = []
        self.ready = False

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 6

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if (
            role == Qt.ItemDataRole.DisplayRole
            and orientation == Qt.Orientation.Horizontal
        ):
            return ("Orden", "Archivo", "BPM", "Duración", "Nota", "Estado")[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        row = self.rows[index.row()]
        if role in (PATH_ROLE, Qt.ItemDataRole.ToolTipRole):
            return row["path"]
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        entry = self.library.entries.get(os.path.normcase(row["path"]))
        duration = entry.duration if entry else None
        return (
            index.row() + 1,
            Path(row["path"]).name,
            f"{entry.bpm:.1f}" if entry and entry.bpm else "—",
            f"{int(duration // 60)}:{int(duration % 60):02d}"
            if duration is not None
            else "—",
            entry.note if entry and entry.note else "—",
            entry.status if entry else "Leyendo",
        )[index.column()]

    def flags(self, index):
        flags = Qt.ItemFlag.ItemIsDropEnabled
        if index.isValid():
            flags |= (
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsDragEnabled
            )
        return flags

    def supportedDropActions(self):
        return Qt.DropAction.CopyAction | Qt.DropAction.MoveAction

    def mimeTypes(self):
        return [MIX_MIME, "text/uri-list"]

    def mimeData(self, indexes):
        rows = sorted({index.row() for index in indexes})
        mime = QMimeData()
        mime.setData(
            MIX_MIME, json.dumps([self.rows[row]["id"] for row in rows]).encode()
        )
        mime.setUrls([QUrl.fromLocalFile(self.rows[row]["path"]) for row in rows])
        return mime

    def dropMimeData(self, mime, action, row, column, parent):
        if not self.ready:
            return False
        if action == Qt.DropAction.IgnoreAction:
            return True
        destination = (
            row if row >= 0 else parent.row() if parent.isValid() else len(self.rows)
        )
        if mime.hasFormat(MIX_MIME):
            try:
                identifiers = json.loads(bytes(mime.data(MIX_MIME)))
                if not isinstance(identifiers, list):
                    return False
                self.move_items(identifiers, destination)
                return True
            except (TypeError, ValueError):
                return False
        if mime.hasUrls():
            self.add_paths(
                [url.toLocalFile() for url in mime.urls() if url.isLocalFile()],
                destination,
            )
            return True
        return False

    def add_paths(self, paths, destination=None):
        if not self.ready:
            return
        extensions = get_config()["library"]["extensions"]
        rows = [
            {"id": uuid.uuid4().hex, "path": os.path.abspath(path)}
            for path in paths
            if path and Path(path).suffix.casefold() in extensions
        ]
        if not rows:
            return
        position = (
            len(self.rows)
            if destination is None
            else max(0, min(len(self.rows), destination))
        )
        self.beginInsertRows(QModelIndex(), position, position + len(rows) - 1)
        self.rows[position:position] = rows
        self.endInsertRows()
        self.library.add_files([row["path"] for row in rows])
        self.changed()

    def move_items(self, identifiers, destination):
        chosen = set(identifiers)
        selected = [row for row in self.rows if row["id"] in chosen]
        if not selected:
            return
        offset = sum(row["id"] in chosen for row in self.rows[:destination])
        remaining = [row for row in self.rows if row["id"] not in chosen]
        position = max(0, min(len(remaining), destination - offset))
        self.beginResetModel()
        self.rows = remaining[:position] + selected + remaining[position:]
        self.endResetModel()
        self.changed()

    def remove_items(self, identifiers):
        self.beginResetModel()
        self.rows = [row for row in self.rows if row["id"] not in identifiers]
        self.endResetModel()
        self.changed()


class FileWorkspace(QWidget):
    def __init__(self, library):
        super().__init__(library)
        self.library = library
        self._store_path = database_path()
        self.current_folder = ""
        self.generation = 0
        self._browsing = False
        self._analysis_request_generation = None
        self._events, self._saves = Queue(), Queue()
        self._closed = threading.Event()
        self._analysis_cancel = threading.Event()
        self._analysis_paused = threading.Event()
        self.mix_ready = False
        self._analysis_generation = 0
        self._threads = []
        self.tabs = QTabBar()
        for label in ("Discos", "Colección", "MIX"):
            self.tabs.addTab(label)
        self.tabs.setCurrentIndex(1)
        self.folder_label = QLabel("Colección local")
        self.folder_label.setObjectName("Muted")
        self.folder_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        self.recursive = QCheckBox("Subcarpetas")
        self.analyze_button = QPushButton("Analizar carpeta")
        self.pause_button = QPushButton("Pausar análisis")
        self.cancel_button = QPushButton("Cancelar")
        self.mix_button = QPushButton("Añadir a MIX")
        self.mix_button.setEnabled(False)
        self.remove_button = QPushButton("Quitar de MIX")
        controls = QHBoxLayout()
        for widget in (
            self.tabs,
            self.folder_label,
            self.recursive,
            self.analyze_button,
            self.pause_button,
            self.cancel_button,
            self.mix_button,
            self.remove_button,
        ):
            controls.addWidget(widget, 1 if widget is self.folder_label else 0)
        self.progress = QLabel()
        self.progress.setObjectName("Muted")
        controls.addWidget(self.progress)
        self.filesystem = QFileSystemModel(self)
        self.filesystem.setReadOnly(True)
        self.filesystem.setFilter(
            QDir.Filter.AllDirs | QDir.Filter.NoDotAndDotDot | QDir.Filter.Drives
        )
        self.filesystem.setOption(
            QFileSystemModel.Option.DontUseCustomDirectoryIcons, True
        )
        self.filesystem.setRootPath("")
        self.tree = QTreeView()
        self.tree.setModel(self.filesystem)
        self.tree.setHeaderHidden(True)
        for column in range(1, self.filesystem.columnCount()):
            self.tree.hideColumn(column)
        self.tree.clicked.connect(
            lambda index: self.browse_folder(self.filesystem.filePath(index))
        )
        self.stack = QStackedWidget()
        self.stack.addWidget(library.view)
        self.mix_model = MixModel(library, self._mix_changed)
        self.mix_proxy = QSortFilterProxyModel(self)
        self.mix_proxy.setSourceModel(self.mix_model)
        self.mix_proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.mix_proxy.setFilterKeyColumn(-1)
        library.search.textChanged.connect(self.mix_proxy.setFilterFixedString)
        self.mix_view = MixView()
        self.mix_view.setModel(self.mix_proxy)
        self.mix_view.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.mix_view.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.mix_view.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.mix_view.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.mix_view.setDragEnabled(True)
        self.mix_view.setAcceptDrops(True)
        self.mix_view.setDropIndicatorShown(True)
        self.mix_view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.mix_view.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.mix_view.horizontalHeader().setResizeContentsPrecision(
            get_config()["library"]["header_precision"]
        )
        self.mix_view.doubleClicked.connect(lambda index: self.load_mix(None))
        self.stack.addWidget(self.mix_view)
        self.splitter = QSplitter()
        self.splitter.addWidget(self.tree)
        self.splitter.addWidget(self.stack)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes(
            [
                get_config()["library"]["tree_initial_width"],
                get_config()["library"]["table_initial_width"],
            ]
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(controls)
        layout.addWidget(self.splitter)
        self.tabs.currentChanged.connect(self._mode_changed)
        self.analyze_button.clicked.connect(self.begin_analysis)
        self.pause_button.clicked.connect(self.pause_analysis)
        self.cancel_button.clicked.connect(self._analysis_cancel.set)
        self.mix_button.clicked.connect(self.add_selected_to_mix)
        self.remove_button.clicked.connect(self.remove_selected)
        self.recursive.toggled.connect(
            lambda checked: self.browse_folder(self.current_folder)
            if self.current_folder
            else None
        )
        self._mode_changed(1)
        self.timer = QTimer(self)
        self.timer.setInterval(get_config()["ui"]["refresh_ms"])
        self.timer.timeout.connect(self._receive)
        self.timer.start()
        thread = threading.Thread(
            target=self._persist, daemon=True, name="library-mix-store"
        )
        self._threads = [worker for worker in self._threads if worker.is_alive()]
        self._threads.append(thread)
        thread.start()

    def _mode_changed(self, mode):
        caption = (
            self.current_folder or "Selecciona una carpeta"
            if mode == 0
            else "MIX · orden manual"
            if mode == 2
            else "Colección local"
        )
        self.folder_label.setText(caption)
        self.folder_label.setToolTip(caption)
        self.analyze_button.setText(
            "Analizar carpeta"
            if mode == 0
            else "Analizar MIX"
            if mode == 2
            else "Analizar colección"
        )
        self.tree.setVisible(mode == 0)
        self.stack.setCurrentIndex(1 if mode == 2 else 0)
        self.remove_button.setVisible(mode == 2)
        self.mix_button.setVisible(mode != 2)
        self.recursive.setVisible(mode == 0)
        self.library.proxy.paths = (
            self._folder_paths if mode == 0 and hasattr(self, "_folder_paths") else None
        )
        self.library.proxy.invalidateFilter()

    def browse_folder(self, folder):
        if not folder:
            return
        self.current_folder = os.path.abspath(folder)
        self.tree.setCurrentIndex(self.filesystem.index(self.current_folder))
        self.tree.scrollTo(self.tree.currentIndex())
        self.generation += 1
        self._browsing = True
        generation = self.generation
        self._folder_paths = set()
        self.tabs.setCurrentIndex(0)
        self.library.proxy.paths = self._folder_paths
        self.library.proxy.invalidateFilter()
        self.folder_label.setText(self.current_folder)
        self.folder_label.setToolTip(self.current_folder)
        self.analyze_button.setEnabled(False)
        recursive = self.recursive.isChecked()

        def scan():
            batch = []
            try:
                stack = [self.current_folder]
                while (
                    stack
                    and not self._closed.is_set()
                    and generation == self.generation
                ):
                    directory = stack.pop()
                    with os.scandir(directory) as entries:
                        for item in entries:
                            if self._closed.is_set() or generation != self.generation:
                                return
                            attributes = getattr(
                                item.stat(follow_symlinks=False),
                                "st_file_attributes",
                                0,
                            )
                            if item.is_symlink() or attributes & getattr(
                                stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0
                            ):
                                continue
                            if item.is_dir(follow_symlinks=False) and recursive:
                                stack.append(item.path)
                            elif (
                                item.is_file(follow_symlinks=False)
                                and Path(item.name).suffix.casefold()
                                in get_config()["library"]["extensions"]
                            ):
                                batch.append(os.path.abspath(item.path))
                            if len(batch) >= get_config()["library"]["scan_batch_size"]:
                                self._events.put(("browse", generation, batch))
                                batch = []
                if batch:
                    self._events.put(("browse", generation, batch))
                self._events.put(("browse_done", generation, None))
            except OSError as exc:
                self._events.put(("error", generation, str(exc)))

        thread = threading.Thread(target=scan, daemon=True, name="library-browse")
        self._threads = [worker for worker in self._threads if worker.is_alive()]
        self._threads.append(thread)
        thread.start()

    def begin_folder_analysis(self):
        self.tabs.setCurrentIndex(0)
        if not self.current_folder:
            self.progress.setText("Selecciona una carpeta en Discos")
        elif self._browsing:
            self._analysis_request_generation = self.generation
            self.progress.setText("Esperando carpeta…")
        else:
            self.begin_analysis()

    def begin_analysis(self):
        if any(
            thread.is_alive() and thread.name == "library-analysis"
            for thread in self._threads
        ):
            return
        paths = (
            sorted(self._folder_paths)
            if self.tabs.currentIndex() == 0 and hasattr(self, "_folder_paths")
            else [entry.path for entry in self.library.entries.values()]
        )
        if self.tabs.currentIndex() == 2:
            paths = list(dict.fromkeys(row["path"] for row in self.mix_model.rows))
        self._analysis_cancel.clear()
        self._analysis_generation += 1
        generation = self._analysis_generation
        self._analysis_paused.clear()
        self.pause_button.setText("Pausar análisis")

        def work():
            from utils.analysis import analyze_in_process

            for index, path in enumerate(paths):
                while self._analysis_paused.is_set() and not self._analysis_cancel.wait(
                    0.1
                ):
                    if self._closed.is_set():
                        return
                if self._closed.is_set() or self._analysis_cancel.is_set():
                    break
                try:
                    features = analyze_in_process(path, self._analysis_cancel)
                    if features is not None:
                        self._events.put(("analysis", (generation, path), features))
                except Exception as exc:
                    self._events.put(("analysis_error", (generation, path), str(exc)))
                self._events.put(("progress", (generation, index + 1), len(paths)))
            self._events.put(("analysis_done", generation, 0))

        self.progress.setText(f"Analizando 0/{len(paths)}")
        thread = threading.Thread(target=work, daemon=True, name="library-analysis")
        self._threads = [worker for worker in self._threads if worker.is_alive()]
        self._threads.append(thread)
        thread.start()

    def pause_analysis(self):
        if self._analysis_paused.is_set():
            self._analysis_paused.clear()
            self.pause_button.setText("Pausar análisis")
        else:
            self._analysis_paused.set()
            self.pause_button.setText("Reanudar (actual termina)")

    def _mix_changed(self):
        self._saves.put([dict(row) for row in self.mix_model.rows])

    def _persist(self):
        try:
            self._events.put(("mix_restore", read_mix(self._store_path), None))
        except Exception as exc:
            self._events.put(("mix_restore_error", str(exc), None))
        while not self._closed.is_set() or not self._saves.empty():
            try:
                rows = self._saves.get(timeout=0.1)
            except Empty:
                continue
            while True:
                try:
                    rows = self._saves.get_nowait()
                except Empty:
                    break
            try:
                write_mix(rows, self._store_path)
                self._events.put(("mix_saved", [row["id"] for row in rows], None))
            except Exception as exc:
                logging.getLogger(__name__).exception("No se pudo guardar MIX")
                self._events.put(("save_error", str(exc), None))

    def add_selected_to_mix(self):
        indexes = sorted(
            self.library.view.selectionModel().selectedRows(),
            key=lambda item: item.row(),
        )
        self.mix_model.add_paths([index.data(PATH_ROLE) for index in indexes])

    def remove_selected(self):
        identifiers = {
            self.mix_model.rows[self.mix_proxy.mapToSource(index).row()]["id"]
            for index in self.mix_view.selectionModel().selectedRows()
        }
        self.mix_model.remove_items(identifiers)

    def load_mix(self, deck):
        index = self.mix_view.currentIndex()
        if index.isValid():
            self.library.on_load(index.data(PATH_ROLE), deck)

    def metadata_changed(self, path):
        for index, row in enumerate(self.mix_model.rows):
            if os.path.normcase(row["path"]) == os.path.normcase(path):
                self.mix_model.dataChanged.emit(
                    self.mix_model.index(index, 0), self.mix_model.index(index, 5)
                )

    def _receive(self):
        for _ in range(get_config()["library"]["scan_batch_size"]):
            try:
                event, first, second = self._events.get_nowait()
            except Empty:
                break
            if (
                event in ("analysis", "analysis_error", "progress")
                and first[0] != self._analysis_generation
            ):
                continue
            if event == "browse" and first == self.generation:
                self._folder_paths.update(second)
                self.library.add_files(second)
                self.library.proxy.invalidateFilter()
            elif event == "browse_done" and first == self.generation:
                self._browsing = False
                self.analyze_button.setEnabled(bool(self._folder_paths))
                if self._analysis_request_generation == first:
                    self._analysis_request_generation = None
                    self.begin_analysis()
            elif event == "analysis":
                self.library.update_analysis(first[1], second.bpm, second.key)
            elif event == "progress":
                self.progress.setText(f"Analizando {first[1]}/{second}")
            elif event == "analysis_done" and first == self._analysis_generation:
                self.progress.setText(
                    "Análisis cancelado"
                    if self._analysis_cancel.is_set()
                    else "Análisis terminado"
                )
            elif event == "analysis_error":
                self.progress.setText(f"Error: {Path(first[1]).name}")
                self.progress.setToolTip(second)
            elif event == "mix_restore":
                self.mix_model.beginResetModel()
                self.mix_model.rows = first
                self.mix_model.endResetModel()
                self.mix_ready = self.mix_model.ready = True
                self.mix_button.setEnabled(True)
                self.library.add_files([row["path"] for row in first])
            elif event == "mix_saved":
                self.saved_mix_ids = tuple(first)
            elif event in ("mix_restore_error", "save_error", "error"):
                message = second if event == "error" else first
                self.progress.setText("Error de archivos")
                self.progress.setToolTip(message)

    def close_worker(self):
        self.timer.stop()
        self._analysis_cancel.set()
        self._closed.set()
        deadline = time.monotonic() + get_config()["analysis"]["worker_stop_seconds"]
        for thread in self._threads:
            thread.join(timeout=max(0.0, deadline - time.monotonic()))
