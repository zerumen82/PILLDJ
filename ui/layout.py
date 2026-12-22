import logging

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QSplitter

from utils.identity import APP_NAME, LEGACY_NAMES


def migrate_settings(source: QSettings, target: QSettings) -> int:
    copied = 0
    for key in source.allKeys():
        if not target.contains(key):
            target.setValue(key, source.value(key))
            copied += 1
    if copied:
        target.sync()
        if target.status() != QSettings.Status.NoError:
            raise OSError("No se pudieron guardar los ajustes migrados")
    return copied


class LayoutManager:
    def __init__(self, app_name: str = APP_NAME, settings: QSettings | None = None):
        self.settings = (
            settings if settings is not None else QSettings(app_name, "MainWindow")
        )
        self.migrated_count = 0
        if settings is None and app_name == APP_NAME:
            for old_name in LEGACY_NAMES:
                self.migrated_count += migrate_settings(
                    QSettings(old_name, "MainWindow"), self.settings
                )

    def save(self, window) -> None:
        for name in ("A", "B"):
            widget = getattr(window, f"deck_{name.lower()}_widget", None)
            if widget is not None:
                self.settings.setValue(
                    f"autoloop/{name}/beats", widget.deck.autoloop_beats
                )
        if hasattr(window, "mixer_widget"):
            self.settings.setValue(
                "fxAssignments", window.mixer_widget.fx_rack.assignments
            )
        self.settings.setValue("geometry", window.saveGeometry())
        self.settings.setValue("windowState", window.saveState())
        for splitter in window.findChildren(QSplitter):
            if splitter.objectName():
                self.settings.setValue(
                    "splitters/" + splitter.objectName(), splitter.saveState()
                )
        if hasattr(window, "library"):
            self.settings.setValue(
                "libraryHeader", window.library.view.horizontalHeader().saveState()
            )
        if hasattr(window, "library_overlay"):
            self.settings.setValue(
                "libraryCloseAfterLoad",
                window.library_overlay.close_after_load.isChecked(),
            )

    def restore(self, window) -> None:
        for name in ("A", "B"):
            widget = getattr(window, f"deck_{name.lower()}_widget", None)
            beats = self.settings.value(f"autoloop/{name}/beats")
            if widget is not None and beats is not None:
                try:
                    widget.deck.set_autoloop_beats(float(beats))
                except (TypeError, ValueError):
                    logging.getLogger(__name__).exception(
                        "Longitud AUTOLOOP guardada inválida en %s", name
                    )
        assignments = self.settings.value("fxAssignments")
        if assignments is not None and hasattr(window, "mixer_widget"):
            try:
                window.mixer_widget.fx_rack.restore_assignments(assignments)
            except (TypeError, ValueError):
                logging.getLogger(__name__).exception(
                    "Asignaciones FX guardadas inválidas; se conservan defaults"
                )
        geo = self.settings.value("geometry")
        state = self.settings.value("windowState")
        if geo is not None:
            window.restoreGeometry(geo)
        if state is not None:
            window.restoreState(state)
        for splitter in window.findChildren(QSplitter):
            saved = self.settings.value("splitters/" + splitter.objectName())
            if saved is not None:
                splitter.restoreState(saved)
        header = self.settings.value("libraryHeader")
        if header is not None and hasattr(window, "library"):
            window.library.view.horizontalHeader().restoreState(header)
        if hasattr(window, "library_overlay") and self.settings.contains(
            "libraryCloseAfterLoad"
        ):
            window.library_overlay.close_after_load.setChecked(
                self.settings.value("libraryCloseAfterLoad", type=bool)
            )
