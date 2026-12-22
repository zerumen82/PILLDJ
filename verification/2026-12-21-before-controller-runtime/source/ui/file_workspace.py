"""Discos y MIX: modelos Qt, lectura/análisis/persistencia en workers."""

import json
import logging
import os
from pathlib import Path

from PyQt6.QtCore import (
    QAbstractTableModel,
    QDir,
    QItemSelectionModel,
    QMimeData,
    QModelIndex,
    QSortFilterProxyModel,
    Qt,
    QUrl,
)
from PyQt6.QtGui import QFileSystemModel
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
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
    def __init__(self, library):
        super().__init__(library)
        self.library = library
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
        entry = self.library.entries.get(self.library._key(row["path"]))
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
                return self.move_items(identifiers, destination)
            except (TypeError, ValueError):
                return False
        if mime.hasUrls():
            return self.add_paths(
                [url.toLocalFile() for url in mime.urls() if url.isLocalFile()],
                destination,
            )
        return False

    def _mutate(self, method, *args, **kwargs):
        if not self.ready:
            return False
        work = self.library.workspace
        try:
            method(*args, revision=work._mix_revision, **kwargs)
        except (ValueError, RuntimeError) as exc:
            logging.getLogger(__name__).warning("MIX no aplicado: %s", exc)
            work.progress.setToolTip(str(exc))
            self.library._receive()
            return False
        self.library._receive()
        return True

    def add_paths(self, paths, destination=None):
        return self._mutate(self.library.service.mix_add, paths, destination)

    def move_items(self, identifiers, destination):
        return self._mutate(self.library.service.mix_move, identifiers, destination)

    def remove_items(self, identifiers):
        if not identifiers:
            return False
        return self._mutate(self.library.service.mix_remove, identifiers)


class FileWorkspace(QWidget):
    def __init__(self, library):
        super().__init__(library)
        self.library = library
        self.service = library.service
        self._store_path = self.service.store_path
        self.current_folder = ""
        self.generation = 0
        self._browsing = False
        self._closed = False
        self._mix_revision = -1
        self._folder_revision = -1
        self._folder_paths = set()
        self.mix_ready = False
        self.saved_mix_ids = ()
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
        self.mix_button = QPushButton("+ MIX")
        self.mix_button.setToolTip("Añadir las canciones seleccionadas a MIX")
        self.mix_button.setEnabled(False)
        self.remove_button = QPushButton("Quitar")
        self.remove_button.setToolTip("Quitar de MIX sin borrar el archivo de disco")
        self.progress = QLabel()
        self.progress.setObjectName("Muted")
        self.progress.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed
        )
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
        self.mix_model = MixModel(library)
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
        self.splitter.setObjectName("library_browser")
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
        layout.addWidget(self.splitter)
        self.tabs.currentChanged.connect(self._mode_changed)
        self.analyze_button.clicked.connect(self.begin_analysis)
        self.pause_button.clicked.connect(self.pause_analysis)
        self.cancel_button.clicked.connect(lambda: self.service.cancel_analysis())
        self.mix_button.clicked.connect(self.add_selected_to_mix)
        self.remove_button.clicked.connect(self.remove_selected)
        self.recursive.toggled.connect(
            lambda checked: self.browse_folder(self.current_folder)
            if self.current_folder
            else None
        )
        self._mode_changed(1)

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
        self.analyze_button.setToolTip(
            "Analizar carpeta"
            if mode == 0
            else "Analizar MIX"
            if mode == 2
            else "Analizar colección"
        )
        self.analyze_button.setText("Analizar")
        self.tree.setVisible(mode == 0)
        self.stack.setCurrentIndex(1 if mode == 2 else 0)
        self.remove_button.setVisible(mode == 2)
        self.mix_button.setVisible(mode != 2)
        self.recursive.hide()
        self.library.proxy.paths = (
            self._folder_paths if mode == 0 and hasattr(self, "_folder_paths") else None
        )
        self.library.proxy.invalidateFilter()

    def browse_folder(self, folder):
        if not folder:
            return
        self.service.browse_folder(folder, self.recursive.isChecked())
        self.tabs.setCurrentIndex(0)
        self.library._receive()

    def begin_folder_analysis(self):
        self.tabs.setCurrentIndex(0)
        if not self.current_folder:
            self.progress.setText("Selecciona una carpeta en Discos")
        else:
            self.service.begin_analysis("folder")
            self.library._receive()

    def begin_analysis(self):
        scope = ("folder", "collection", "mix")[self.tabs.currentIndex()]
        self.service.begin_analysis(scope)
        self.library._receive()

    def pause_analysis(self):
        self.service.pause_analysis()
        self.library._receive()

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
        self.library._receive()

    def reflect(self, state):
        if self._closed:
            return
        self.current_folder = state["current_folder"]
        self.generation = state["folder_generation"]
        self._browsing = state["browsing"]
        if state["folder_revision"] != self._folder_revision:
            self._folder_paths = self.service.folder_snapshot()
            self._folder_revision = state["folder_revision"]
            if self.current_folder:
                self.tree.setCurrentIndex(self.filesystem.index(self.current_folder))
                self.tree.scrollTo(self.tree.currentIndex())
            if self.tabs.currentIndex() == 0:
                self.library.proxy.paths = self._folder_paths
                self.library.proxy.invalidateFilter()
        if state["mix_revision"] != self._mix_revision:
            selected = {
                self.mix_model.rows[self.mix_proxy.mapToSource(index).row()]["id"]
                for index in self.mix_view.selectionModel().selectedRows()
            }
            current = self.mix_view.currentIndex()
            current_id = (
                self.mix_model.rows[self.mix_proxy.mapToSource(current).row()]["id"]
                if current.isValid()
                else None
            )
            snapshot = self.service.mix_snapshot()
            self.mix_model.beginResetModel()
            self.mix_model.rows = snapshot["rows"]
            self.mix_model.endResetModel()
            self._mix_revision = snapshot["revision"]
            for index, row in enumerate(self.mix_model.rows):
                proxy_index = self.mix_proxy.mapFromSource(
                    self.mix_model.index(index, 0)
                )
                if row["id"] == current_id:
                    self.mix_view.selectionModel().setCurrentIndex(
                        proxy_index, QItemSelectionModel.SelectionFlag.NoUpdate
                    )
                if row["id"] in selected:
                    self.mix_view.selectionModel().select(
                        proxy_index,
                        QItemSelectionModel.SelectionFlag.Select
                        | QItemSelectionModel.SelectionFlag.Rows,
                    )
        self.mix_ready = self.mix_model.ready = state["mix_ready"]
        self.mix_button.setEnabled(self.mix_ready)
        self.saved_mix_ids = tuple(state["saved_mix_ids"])
        self.progress.setText(state["progress"])
        self.progress.setToolTip(state["error"] or "")
        self.pause_button.setText(
            "Reanudar (actual termina)"
            if state["analysis_paused"]
            else "Pausar análisis"
        )
        if self.tabs.currentIndex() == 0:
            self.folder_label.setText(self.current_folder or "Selecciona una carpeta")
            self.folder_label.setToolTip(self.current_folder)
            self.analyze_button.setEnabled(
                not self._browsing and bool(self._folder_paths)
            )
        else:
            self.analyze_button.setEnabled(True)

    def close_worker(self):
        self._closed = True
