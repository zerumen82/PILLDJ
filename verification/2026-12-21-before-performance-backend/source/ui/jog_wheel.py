import math

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QWidget

from utils.config import get_config

from .controls import paint_jog
from .theme import metrics


class JogWheel(QWidget):
    def __init__(self, radius=None, parent=None, deck_name="A"):
        super().__init__(parent)
        radius = radius or metrics()["jog_radius"]
        self.bpm = None
        self.seconds = self.duration = 0.0
        self.deck_name = deck_name
        self.radius = radius
        self.setFixedSize(radius * 2 + 12, radius * 2 + 12)
        self._angle = 0.0
        self._last_pos = None
        self._dragging = False
        self._on_turn = None
        self._on_press = None
        self._on_release = None
        self._settings = get_config()["transport"]
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_readout(self, bpm: float | None, seconds: float, duration: float) -> None:
        if (self.bpm, self.seconds, self.duration) == (bpm, seconds, duration):
            return
        self.bpm, self.seconds, self.duration = bpm, seconds, duration
        self.update()

    def paintEvent(self, event) -> None:
        paint_jog(self, self.bpm, self.seconds, self.duration, self.deck_name)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._last_pos = self._angle_at(event.position())
            if self._on_press:
                distance = math.hypot(
                    event.position().x() - self.width() / 2,
                    event.position().y() - self.height() / 2,
                )
                self._on_press(
                    distance < self.radius * self._settings["touch_radius_ratio"]
                )
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._dragging and self._last_pos is not None:
            current = event.position()
            angle = self._angle_at(current)
            if angle is None:
                self._last_pos = None
                return
            delta = (angle - self._last_pos + math.pi) % (2 * math.pi) - math.pi
            self._last_pos = angle
            self.update()
            if self._on_turn:
                self._on_turn(delta / (2 * math.pi))
        elif self._dragging:
            self._last_pos = self._angle_at(event.position())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.release_held()
        super().mouseReleaseEvent(event)

    def set_on_turn(self, callback):
        self._on_turn = callback

    def set_on_press(self, callback):
        self._on_press = callback

    def set_on_release(self, callback):
        self._on_release = callback

    def _angle_at(self, point):
        x, y = point.x() - self.width() / 2, point.y() - self.height() / 2
        if math.hypot(x, y) < self.radius * self._settings["center_deadzone_ratio"]:
            return None
        return math.atan2(y, x)

    def release_held(self):
        if self._dragging:
            self._dragging = False
            self._last_pos = None
            if self._on_release:
                self._on_release()

    def event(self, event):
        if event.type() in (QEvent.Type.Hide, QEvent.Type.WindowDeactivate):
            self.release_held()
        return super().event(event)
