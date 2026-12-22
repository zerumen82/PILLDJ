"""Importar/cargar referencia archivos: nunca comunicar MOVE al origen externo."""

from PyQt6.QtCore import Qt


def choose_file_copy(event) -> bool:
    if not event.possibleActions() & Qt.DropAction.CopyAction:
        event.ignore()
        return False
    event.setDropAction(Qt.DropAction.CopyAction)
    return True
