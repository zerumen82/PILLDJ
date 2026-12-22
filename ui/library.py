import logging
from pathlib import Path
from typing import Callable
from uuid import uuid4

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

from backend.library_service import LibraryEntry, LibraryService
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

    def __init__(
        self,
        on_load: Callable[[str, str | None], None],
        parent=None,
        *,
        service: LibraryService | None = None,
        navigation=None,
    ):
        super().__init__(parent)
        self._on_load = on_load
        self.entries: dict[str, LibraryEntry] = {}
        self._items: dict[str, list[QStandardItem]] = {}
        self._owns_service = service is None
        self.service = service if service is not None else LibraryService()
        self._view_revision = 0
        self._closed = False
        self.navigation = navigation
        self._navigation_owner = "qt:" + uuid4().hex
        self._navigation_dirty = True
        self._reflecting_navigation = False
        self._receiving = False
        self._last_navigation_load = None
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
        if self.navigation is not None:
            for model in (self.proxy, self.workspace.mix_proxy):
                for signal in (
                    model.rowsInserted,
                    model.rowsRemoved,
                    model.modelReset,
                    model.layoutChanged,
                    model.dataChanged,
                ):
                    signal.connect(self._mark_navigation_dirty)
            self.workspace.tabs.currentChanged.connect(self._navigation_context_changed)
            self.search.textChanged.connect(self._navigation_context_changed)
            self.view.horizontalHeader().sortIndicatorChanged.connect(
                self._navigation_context_changed
            )
            for scope, view in (
                ("collection", self.view),
                ("mix", self.workspace.mix_view),
            ):
                view.selectionModel().currentChanged.connect(
                    lambda current, previous, scope=scope: self._navigation_selected(
                        scope, current
                    )
                )
        layout.addWidget(self.workspace, 1)
        footer = QHBoxLayout()
        footer.addWidget(self.workspace.folder_label, 1)
        footer.addWidget(self.workspace.progress)
        layout.addLayout(footer)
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
        self.service.import_folder(str(root))
        self._receive()

    @staticmethod
    def _key(path: str) -> str:
        return LibraryService.key(path)

    def add_files(self, paths: list[str]) -> None:
        self.service.add_files(paths)
        self._receive()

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
        if self._closed or self.service.closed:
            return
        self._receiving = True
        try:
            self._receive_owned()
        finally:
            self._receiving = False
        self.sync_navigation()

    def _receive_owned(self) -> None:
        update = self.service.view_changes(self._view_revision)
        for entry in update["entries"]:
            key = self._key(entry.path)
            if key not in self._items:
                items = [QStandardItem() for _ in range(self.model.columnCount())]
                self._items[key] = items
                self.model.appendRow(items)
            self.entries[key] = entry
            self._refresh(key)
            if entry.error:
                self._items[key][4].setToolTip(entry.error)
        self._view_revision = update["cursor"]
        state = update["state"]
        self.folder_button.setText(
            "ESCANEANDO…" if state["scans_pending"] else "CARPETA"
        )
        self.options_button.setText(
            "ESCANEANDO…" if state["scans_pending"] else "ARCHIVO ▾"
        )
        self.workspace.reflect(state)

    def _mark_navigation_dirty(self, *args):
        self._navigation_dirty = True

    def _navigation_context_changed(self, *args):
        self._navigation_dirty = True
        if not self._receiving and not self._reflecting_navigation:
            self.sync_navigation()

    def _navigation_selected(self, scope, index):
        if (
            self._closed
            or self.navigation is None
            or self._receiving
            or self._reflecting_navigation
        ):
            return
        # currentChanged durante reordenaciones/resets no representa selección
        # explícita. El contexto se publica al estabilizar el modelo.
        if self._navigation_dirty:
            try:
                self._publish_navigation()
            except ValueError as exc:
                logger.warning("Vista no publicada al seleccionar: %s", exc)
                return
            if not index.isValid():
                return
        key = self._navigation_key(scope, index)
        try:
            self.navigation.select(self._navigation_owner, scope, key)
        except ValueError as exc:
            logger.warning("Selección no publicada: %s", exc)

    def _navigation_key(self, scope, index):
        if not index.isValid():
            return None
        if scope == "collection":
            return index.siblingAtColumn(0).data(PATH_ROLE)
        source = self.workspace.mix_proxy.mapToSource(index)
        return (
            self.workspace.mix_model.rows[source.row()]["id"]
            if source.isValid()
            else None
        )

    def sync_navigation(self):
        if self.navigation is None or self._closed or self.service.closed:
            return
        self._reflecting_navigation = True
        try:
            if self._navigation_dirty:
                self._publish_navigation()
            state = self.navigation.snapshot()
            for scope, view in (
                ("collection", self.view),
                ("mix", self.workspace.mix_view),
            ):
                wanted = state[scope + "_selected"]
                if self._navigation_key(scope, view.currentIndex()) == wanted:
                    continue
                model = view.model()
                index = next(
                    (
                        model.index(row, 0)
                        for row in range(model.rowCount())
                        if self._navigation_key(scope, model.index(row, 0)) == wanted
                    ),
                    model.index(-1, -1),
                )
                view.setCurrentIndex(index)
            loaded = state["last_load"]
            if loaded is not None and loaded != self._last_navigation_load:
                self._last_navigation_load = loaded
                self.load_requested.emit(loaded["path"], loaded["deck"])
        except ValueError as exc:
            self._navigation_dirty = True
            logger.warning("Vista de navegación no publicada: %s", exc)
        finally:
            self._reflecting_navigation = False

    def _publish_navigation(self):
        collection = [
            self.proxy.index(row, 0).data(PATH_ROLE)
            for row in range(self.proxy.rowCount())
        ]
        mix = [
            self._navigation_key("mix", self.workspace.mix_proxy.index(row, 0))
            for row in range(self.workspace.mix_proxy.rowCount())
        ]
        self.navigation.publish(
            self._navigation_owner,
            collection,
            mix,
            "mix" if self.workspace.tabs.currentIndex() == 2 else "collection",
        )
        self._navigation_dirty = False

    def update_analysis(self, path: str, bpm: float | None, note: str | None) -> None:
        self.service.update_analysis(path, bpm, note)
        self._receive()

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
        if self._closed:
            return
        self._closed = True
        self._timer.stop()
        self.workspace.close_worker()
        if self.navigation is not None and not self.navigation.coordinator.closed:
            self.navigation.release_owner(self._navigation_owner)
        if self._owns_service:
            self.service.close()
