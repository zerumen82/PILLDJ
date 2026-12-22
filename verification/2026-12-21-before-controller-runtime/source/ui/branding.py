"""Marca vectorial de píldora; render único, antes del stream de audio."""

from functools import lru_cache

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

from utils.identity import APP_ICON_PATH, ICON_SIZES


@lru_cache(maxsize=1)
def application_icon() -> QIcon:
    renderer = QSvgRenderer(str(APP_ICON_PATH))
    if not renderer.isValid():
        raise ValueError(f"Icono de la aplicación inválido: {APP_ICON_PATH}")
    icon = QIcon()
    for side in ICON_SIZES:
        pixmap = QPixmap(side, side)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter, QRectF(0, 0, side, side))
        painter.end()
        icon.addPixmap(pixmap)
    return icon
