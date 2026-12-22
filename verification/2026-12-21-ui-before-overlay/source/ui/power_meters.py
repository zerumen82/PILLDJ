import math

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPixmap
from PyQt6.QtWidgets import QWidget

from .theme import color, metrics


class PowerMeterWidget(QWidget):
    def __init__(self, parent=None, deck_name="A"):
        super().__init__(parent)
        self.deck_name = deck_name
        self.compact = False
        self.caption = deck_name
        self.dbfs = -math.inf
        self.setMinimumSize(44, metrics()["meter_height"])
        self.setMaximumWidth(56)

    def update_level(self, value: float) -> None:
        value = max(0.0, float(value))
        dbfs = 20 * math.log10(value) if value > 0 else -math.inf
        if self.dbfs == dbfs:
            return
        self.dbfs = dbfs
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        settings = metrics()
        floor, ceiling = settings["meter_floor_db"], settings["meter_ceiling_db"]
        count = settings["meter_segments"]
        usable = max(1, self.height() - (16 if self.compact else 30))
        step = usable / count
        lit = (
            max(0, min(count, round((self.dbfs - floor) / (ceiling - floor) * count)))
            if math.isfinite(self.dbfs)
            else 0
        )
        key = (
            self.size(),
            self.devicePixelRatioF(),
            self.compact,
            tuple(settings.items()),
        )
        if key != getattr(self, "_segments_key", None):
            self._segments_key = key
            self._dim = self._segment_surface(settings, False)
            self._lit = self._segment_surface(settings, True)
        painter.drawPixmap(0, 0, self._dim)
        if lit:
            painter.save()
            painter.setClipRect(
                QRectF(0, usable - lit * step, self.width(), lit * step)
            )
            painter.drawPixmap(0, 0, self._lit)
            painter.restore()
        if self.compact:
            painter.setPen(color("muted"))
            font = painter.font()
            font.setPixelSize(9)
            painter.setFont(font)
            painter.drawText(
                QRectF(0, self.height() - 15, self.width(), 14),
                Qt.AlignmentFlag.AlignCenter,
                self.caption,
            )
            return
        painter.setPen(color("muted"))
        font = painter.font()
        font.setPointSize(7)
        painter.setFont(font)
        painter.drawText(
            QRectF(0, self.height() - 27, self.width(), 27),
            Qt.AlignmentFlag.AlignCenter,
            (f"{self.dbfs:.1f}" if math.isfinite(self.dbfs) else "−∞") + "\ndBFS RMS",
        )

    def _segment_surface(self, settings, active):
        surface = QPixmap(self.size() * self.devicePixelRatioF())
        surface.setDevicePixelRatio(self.devicePixelRatioF())
        surface.fill(Qt.GlobalColor.transparent)
        painter = QPainter(surface)
        floor, ceiling = settings["meter_floor_db"], settings["meter_ceiling_db"]
        count = settings["meter_segments"]
        usable = max(1, self.height() - (16 if self.compact else 30))
        step = usable / count
        for index in range(count):
            level = floor + (index + 1) / count * (ceiling - floor)
            light_color = (
                color("danger")
                if level >= 0
                else color("warning")
                if level >= -6
                else color("success")
            )
            margin = 3 if self.compact else 8
            rect = QRectF(
                margin,
                usable - (index + 1) * step,
                self.width() - 2 * margin,
                max(1, step - 1.6),
            )
            if active:
                light = QColor(light_color)
                light.setAlpha(70)
                painter.fillRect(rect.adjusted(-2, -1, 2, 1), light)
                gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                gradient.setColorAt(0, light_color.lighter(150))
                gradient.setColorAt(1, light_color.darker(140))
                painter.fillRect(rect, gradient)
            else:
                painter.fillRect(rect, color("raised"))
        painter.end()
        return surface
