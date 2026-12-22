import math
from functools import lru_cache
from typing import Callable

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QPainter,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QApplication, QWidget

from utils.config import get_config

from .theme import accent, color, metrics


def physical_disc(painter, center, radius, light, platter=False) -> None:
    appearance = get_config()["appearance"]
    signature = tuple(appearance["palette"].items()) + tuple(
        (key, value)
        for key, value in appearance["hardware"].items()
        if isinstance(value, (str, int, float))
    )
    surface, offset = _disc_surface(radius, light.rgba(), platter, signature)
    painter.drawPixmap(center - QPointF(offset, offset), surface)


@lru_cache(maxsize=64)
def _disc_surface(radius, rgba, platter, signature):
    """Material estático en Qt; solo posición y lectura se pintan cada frame."""
    margin = get_config()["appearance"]["hardware"]["emission_layers"] * 2
    offset = math.ceil(radius) + margin
    surface = QPixmap(offset * 2, offset * 2)
    surface.fill(Qt.GlobalColor.transparent)
    painter = QPainter(surface)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    _paint_disc_material(
        painter, QPointF(offset, offset), radius, QColor.fromRgba(rgba), platter
    )
    painter.end()
    return surface, offset


def _paint_disc_material(painter, center, radius, light, platter) -> None:
    settings = get_config()["appearance"]["hardware"]
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color("shadow"))
    painter.drawEllipse(center + QPointF(0, 4), radius + 3, radius + 3)
    rim = QConicalGradient(center, 35)
    for stop, name in (
        (0, "metal_light"),
        (0.08, "metal_dark"),
        (0.24, "text"),
        (0.34, "metal_mid"),
        (0.5, "shadow"),
        (0.68, "metal_light"),
        (0.83, "metal_dark"),
        (1, "metal_light"),
    ):
        rim.setColorAt(stop, color(name))
    painter.setBrush(QBrush(rim))
    painter.setPen(QPen(color("metal_mid"), 1))
    painter.drawEllipse(center, radius, radius)
    for layer in range(settings["emission_layers"], 0, -1):
        tint = QColor(light)
        tint.setAlpha(round(48 * (1 - layer / (settings["emission_layers"] + 1))))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(tint, layer * 1.6))
        painter.drawEllipse(center, radius * 0.965, radius * 0.965)
    painter.setPen(QPen(light, 1.8))
    painter.drawEllipse(center, radius * 0.965, radius * 0.965)
    if platter:
        face = QConicalGradient(center, -30)
        for stop, name in (
            (0, "metal_mid"),
            (0.12, "platter_dark"),
            (0.23, "platter_highlight"),
            (0.3, "raised"),
            (0.46, "platter_dark"),
            (0.65, "raised"),
            (0.8, "platter_highlight"),
            (0.9, "platter_dark"),
            (1, "metal_mid"),
        ):
            face.setColorAt(stop, color(name))
        painter.setBrush(QBrush(face))
        painter.setPen(QPen(color("shadow"), 2))
        painter.drawEllipse(center, radius * 0.84, radius * 0.84)
        grain = QColor(color("text"))
        grain.setAlpha(29)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(grain, 0.45))
        for index in range(settings["platter_ridges"]):
            r = radius * (0.33 + 0.5 * index / settings["platter_ridges"])
            painter.drawEllipse(center, r, r)
        for index in range(settings["platter_dimples"]):
            theta = 2 * math.pi * index / settings["platter_dimples"]
            point = center + QPointF(
                math.cos(theta) * radius * 0.902, math.sin(theta) * radius * 0.902
            )
            painter.setBrush(color("screen"))
            painter.setPen(QPen(color("metal_mid"), 0.5))
            painter.drawEllipse(point, radius * 0.035, radius * 0.048)
    else:
        face = QRadialGradient(
            center - QPointF(radius * 0.35, radius * 0.4), radius * 1.8
        )
        face.setColorAt(0, color("metal_mid"))
        face.setColorAt(0.4, color("raised"))
        face.setColorAt(1, color("screen"))
        painter.setBrush(QBrush(face))
        painter.setPen(QPen(color("shadow"), 1))
        painter.drawEllipse(center, radius * 0.82, radius * 0.82)
        for index in range(settings["dial_ridges"]):
            theta = 2 * math.pi * index / settings["dial_ridges"]
            outer = center + QPointF(
                math.cos(theta) * radius * 0.84, math.sin(theta) * radius * 0.84
            )
            inner = center + QPointF(
                math.cos(theta) * radius * 0.7, math.sin(theta) * radius * 0.7
            )
            painter.setPen(
                QPen(color("metal_light") if index % 3 == 0 else color("shadow"), 0.6)
            )
            painter.drawLine(inner, outer)
        cap = QRadialGradient(
            center - QPointF(radius * 0.35, radius * 0.35), radius * 1.2
        )
        cap.setColorAt(0, color("raised"))
        cap.setColorAt(1, color("screen"))
        painter.setBrush(QBrush(cap))
        painter.setPen(QPen(color("shadow"), 1))
        painter.drawEllipse(center, radius * 0.67, radius * 0.67)


class PushEncoder(QWidget):
    """Giro incremental y pulsación independientes, sin extremos de potenciómetro."""

    stepped = pyqtSignal(int)
    clicked = pyqtSignal()

    def __init__(self, deck_name="A", parent=None):
        super().__init__(parent)
        self.deck_name = deck_name
        self.radius = metrics()["knob_radius"]
        self.setFixedSize(self.radius * 2 + 12, self.radius * 2 + 12)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(f"AUTOLOOP {deck_name}: girar tamaño y pulsar activar")
        self._pressed = self._moved = False
        self._origin = QPointF()
        self._last_y = 0.0
        self._wheel_delta = self._steps = 0
        self._readout, self._active = "", False

    def set_readout(self, text: str, active: bool) -> None:
        if (text, active) != (self._readout, self._active):
            self._readout, self._active = text, active
            self.update()

    def step_by(self, delta: int) -> None:
        if type(delta) is not int:
            raise ValueError("El encoder requiere pasos enteros")
        if delta:
            self._steps += delta
            self.stepped.emit(delta)
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(self.width() / 2, self.height() / 2)
        light = color("loop_pressed") if self._active else accent(self.deck_name)
        physical_disc(painter, center, self.radius, light)
        settings = get_config()["appearance"]["hardware"]
        theta = (
            2 * math.pi * self._steps / settings["encoder_steps_per_turn"] - math.pi / 2
        )
        vector = QPointF(math.cos(theta), math.sin(theta)) * self.radius
        painter.setPen(QPen(light, 2))
        painter.drawLine(center + vector * 0.72, center + vector * 0.92)
        font = painter.font()
        font.setPixelSize(settings["engraving_px"])
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(color("text"))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._readout)

    def wheelEvent(self, event):
        self._wheel_delta += event.angleDelta().y()
        ticks = int(self._wheel_delta / 120)
        self._wheel_delta -= ticks * 120
        self.step_by(ticks)
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed, self._moved = True, False
            self._origin = event.position()
            self._last_y = event.position().y()

    def mouseMoveEvent(self, event):
        if not self._pressed:
            return
        if (
            event.position() - self._origin
        ).manhattanLength() >= QApplication.startDragDistance():
            self._moved = True
        if self._moved:
            scale = get_config()["appearance"]["hardware"]["encoder_drag_step_px"]
            ticks = int((self._last_y - event.position().y()) / scale)
            self._last_y -= ticks * scale
            self.step_by(ticks)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            activate = (
                self._pressed
                and not self._moved
                and self.rect().contains(event.position().toPoint())
            )
            self._pressed = False
            if activate:
                self.clicked.emit()

    def event(self, event):
        if event.type() in (QEvent.Type.Hide, QEvent.Type.WindowDeactivate):
            self._pressed = False
            self._wheel_delta = 0
        return super().event(event)


class Knob(QWidget):
    changed = pyqtSignal()

    def __init__(self, radius: int | None = None, deck_name: str = "A", parent=None):
        super().__init__(parent)
        self.radius = radius or metrics()["knob_radius"]
        self.deck_name = deck_name
        self._value = 0.5
        self.caption = ""
        self._dragging = False
        self._last_y = 0.0
        self._on_change: Callable[[float], None] | None = None
        self.setFixedSize(self.radius * 2 + 12, self.radius * 2 + 12)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_value(self, value: float, emit: bool = True) -> None:
        value = max(0.0, min(1.0, value))
        if self._value != value:
            self._value = value
            self.update()
            if emit:
                if self._on_change is not None:
                    self._on_change(value)
                self.changed.emit()

    def get_value(self) -> float:
        return self._value

    def set_on_change(self, callback: Callable[[float], None]) -> None:
        self._on_change = callback

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(
            self.width() / 2, self.height() / 2 + (4 if self.caption else 0)
        )
        if self.caption:
            font = painter.font()
            font.setPixelSize(get_config()["appearance"]["hardware"]["engraving_px"])
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(color("muted"))
            painter.drawText(
                QRectF(0, 0, self.width(), 10),
                Qt.AlignmentFlag.AlignCenter,
                self.caption,
            )
        physical_disc(painter, center, self.radius, accent(self.deck_name))
        for index in range(13):
            theta = math.radians(135 + index * 270 / 12)
            painter.setPen(QPen(color("metal_light"), 0.6))
            painter.drawLine(
                center
                + QPointF(
                    math.cos(theta) * self.radius * 1.08,
                    math.sin(theta) * self.radius * 1.08,
                ),
                center
                + QPointF(
                    math.cos(theta) * self.radius * 1.19,
                    math.sin(theta) * self.radius * 1.19,
                ),
            )
        angle = math.radians(135 + self._value * 270)
        painter.setPen(QPen(color("text"), 2))
        painter.drawLine(
            center
            + QPointF(
                self.radius * 0.18 * math.cos(angle),
                self.radius * 0.18 * math.sin(angle),
            ),
            center
            + QPointF(
                self.radius * 0.69 * math.cos(angle),
                self.radius * 0.69 * math.sin(angle),
            ),
        )
        painter.setBrush(accent(self.deck_name))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(
            center
            + QPointF(
                self.radius * 0.84 * math.cos(angle),
                self.radius * 0.84 * math.sin(angle),
            ),
            1.5,
            1.5,
        )

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._last_y = event.position().y()

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            current = event.position().y()
            self.set_value(
                self._value + (self._last_y - current) * metrics()["knob_drag_scale"]
            )
            self._last_y = current

    def mouseReleaseEvent(self, event) -> None:
        self._dragging = False

    def mouseDoubleClickEvent(self, event) -> None:
        self.set_value(0.5)


def paint_jog(
    widget: QWidget, bpm: float | None, seconds: float, duration: float, deck_name: str
) -> None:
    center = QPointF(widget.width() / 2, widget.height() / 2)
    radius = min(widget.width(), widget.height()) / 2 - 7
    light = accent(deck_name)
    key = (widget.size(), widget.devicePixelRatioF(), bpm, deck_name, light.rgba())
    if key != getattr(widget, "_jog_surface_key", None):
        widget._jog_surface_key = key
        widget._jog_surface = QPixmap(widget.size() * widget.devicePixelRatioF())
        widget._jog_surface.setDevicePixelRatio(widget.devicePixelRatioF())
        widget._jog_surface.fill(Qt.GlobalColor.transparent)
        surface_painter = QPainter(widget._jog_surface)
        surface_painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        _paint_jog_material(surface_painter, center, radius, light, bpm, deck_name)
        surface_painter.end()
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.drawPixmap(0, 0, widget._jog_surface)
    if duration > 0:
        painter.setPen(QPen(light, 3))
        painter.drawArc(
            QRectF(
                center.x() - radius + 3,
                center.y() - radius + 3,
                2 * radius - 6,
                2 * radius - 6,
            ),
            90 * 16,
            -round(min(1, seconds / duration) * 360 * 16),
        )
    angle = math.radians(
        seconds * get_config()["transport"]["vinyl_rpm"] * 360 / 60 - 90
    )
    painter.setPen(QPen(light, 3))
    painter.drawLine(
        QPointF(
            center.x() + radius * 0.78 * math.cos(angle),
            center.y() + radius * 0.78 * math.sin(angle),
        ),
        QPointF(
            center.x() + radius * 0.91 * math.cos(angle),
            center.y() + radius * 0.91 * math.sin(angle),
        ),
    )


def _paint_jog_material(painter, center, radius, light, bpm, deck_name):
    physical_disc(painter, center, radius, light, platter=True)
    screen = QRadialGradient(center, radius * 0.34)
    screen.setColorAt(0, color("raised"))
    screen.setColorAt(1, color("screen"))
    painter.setBrush(QBrush(screen))
    painter.setPen(QPen(color("metal_mid"), 1))
    painter.drawEllipse(center, radius * 0.32, radius * 0.32)
    font = painter.font()
    font.setPointSize(round(radius * 0.12))
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(color("text"))
    painter.drawText(
        QRectF(
            center.x() - radius * 0.43,
            center.y() - radius * 0.2,
            radius * 0.86,
            radius * 0.3,
        ),
        Qt.AlignmentFlag.AlignCenter,
        f"{bpm:.1f}" if bpm else "—",
    )
    font.setPointSize(max(6, round(radius * 0.065)))
    font.setBold(False)
    painter.setFont(font)
    painter.setPen(color("muted"))
    painter.drawText(
        QRectF(
            center.x() - radius * 0.4,
            center.y() + radius * 0.11,
            radius * 0.8,
            radius * 0.2,
        ),
        Qt.AlignmentFlag.AlignCenter,
        f"DECK {deck_name}",
    )
