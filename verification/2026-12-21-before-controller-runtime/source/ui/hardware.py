"""Superficies y mandos físicos: decoración, nunca datos de audio simulados."""

from functools import lru_cache

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PyQt6.QtWidgets import QFrame, QPushButton, QSlider, QStyle, QStyleOptionSlider

from utils.config import get_config, resource_path

from .theme import accent, color


@lru_cache(maxsize=1)
def metal_texture() -> QPixmap:
    settings = get_config()["appearance"]["hardware"]
    return QPixmap(
        str(resource_path("themes", "assets", settings["metal_texture"]))
    ).scaledToWidth(
        settings["texture_tile_px"], Qt.TransformationMode.SmoothTransformation
    )


def glow(painter, rect, light, radius=5, strength=1.0):
    layers = get_config()["appearance"]["hardware"]["emission_layers"]
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for layer in range(layers, 0, -1):
        tint = QColor(light)
        tint.setAlpha(round(42 * strength * (1 - layer / (layers + 1))))
        painter.setPen(QPen(tint, layer * 2))
        painter.drawRoundedRect(rect, radius, radius)


def screw(painter, point, size):
    rect = QRectF(point.x() - size, point.y() - size, size * 2, size * 2)
    face = QLinearGradient(rect.topLeft(), rect.bottomRight())
    face.setColorAt(0, color("metal_light"))
    face.setColorAt(0.4, color("screen"))
    face.setColorAt(1, color("metal_mid"))
    painter.setBrush(QBrush(face))
    painter.setPen(QPen(color("shadow"), 1.2))
    painter.drawEllipse(rect)
    painter.setPen(QPen(color("shadow"), max(1, size * 0.38)))
    painter.drawLine(
        QPointF(point.x() - size * 0.55, point.y() + size * 0.25),
        QPointF(point.x() + size * 0.55, point.y() - size * 0.25),
    )


class HardwarePanel(QFrame):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    def paintEvent(self, event):
        key = (self.size(), self.devicePixelRatioF(), self.objectName())
        if key != getattr(self, "_material_key", None):
            self._material_key = key
            self._material = QPixmap(self.size() * self.devicePixelRatioF())
            self._material.setDevicePixelRatio(self.devicePixelRatioF())
            self._material.fill(Qt.GlobalColor.transparent)
            painter = QPainter(self._material)
            self._paint_material(painter)
            painter.end()
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._material)

    def _paint_material(self, painter):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        settings = get_config()["appearance"]["hardware"]
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.fillRect(self.rect(), color("background"))
        painter.setBrush(QBrush(metal_texture()))
        painter.setPen(QPen(color("metal_mid"), 1))
        painter.drawRoundedRect(
            rect, settings["panel_radius"], settings["panel_radius"]
        )
        shade = color("shadow")
        shade.setAlpha(settings["chassis_shade_alpha"])
        painter.setBrush(shade)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(
            rect, settings["panel_radius"], settings["panel_radius"]
        )
        inset = rect.adjusted(2, 2, -2, -2)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(color("shadow"), 2))
        painter.drawRoundedRect(
            inset, settings["panel_radius"], settings["panel_radius"]
        )
        painter.setPen(QPen(color("metal_light"), 0.5))
        painter.drawLine(
            rect.topLeft() + QPointF(8, 1), rect.topRight() + QPointF(-8, 1)
        )
        if self.objectName() != "Console":
            margin = settings["screw_margin"]
            for x in (margin, self.width() - margin):
                for y in (margin, self.height() - margin):
                    screw(painter, QPointF(x, y), settings["screw_radius"])


class HardwareButton(QPushButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self):
        size = super().sizeHint()
        return size + QSize(14, 6)

    def illumination_state(self) -> str:
        """La luz de banco no afirma disponibilidad ni reproducción."""
        if not self.isEnabled():
            return "backlit" if self.property("bankBacklight") else "off"
        ready = bool(self.property("ready"))
        if (
            self.isChecked()
            or self.isDown()
            or bool(self.property("confirmed"))
            or (bool(self.property("stored")) and not ready)
            or (self.objectName().startswith("Play") and self.text() == "PAUSA")
        ):
            return "active"
        return (
            "ready" if ready else "backlit" if self.property("bankBacklight") else "off"
        )

    def paintEvent(self, event):
        key = (
            self.size(),
            self.devicePixelRatioF(),
            self.font().key(),
            self.text(),
            self.isDown(),
            self.isChecked(),
            self.isEnabled(),
            self.underMouse(),
            self.hasFocus(),
            self.property("stored"),
            self.property("accentKey"),
            self.property("deckName"),
            self.property("hardwareRole"),
            self.property("confirmed"),
            self.property("ready"),
            self.property("bankBacklight"),
            self.property("activeAccentKey"),
            self.property("selectorExternal"),
        )
        if key != getattr(self, "_surface_key", None):
            self._surface_key = key
            self._surface = QPixmap(self.size() * self.devicePixelRatioF())
            self._surface.setDevicePixelRatio(self.devicePixelRatioF())
            self._surface.fill(Qt.GlobalColor.transparent)
            p = QPainter(self._surface)
            self._paint_surface(p)
            p.end()
        p = QPainter(self)
        p.drawPixmap(0, 0, self._surface)

    def _paint_surface(self, p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        setting = get_config()["appearance"]["hardware"]
        role = self.property("hardwareRole") or "key"
        deck = self.property("deckName") or (
            "B" if self.objectName().endswith("B") else "A"
        )
        light = (
            color(self.property("accentKey"))
            if self.property("accentKey")
            else accent(deck)
        )
        if self.objectName().startswith("Play"):
            light = color("success")
        state = self.illumination_state()
        if state == "active" and self.property("activeAccentKey"):
            light = color(self.property("activeAccentKey"))
        lit = state != "off"
        strength = (
            setting["ready_emission_scale"] if state in ("ready", "backlit") else 1.0
        )
        if not self.isEnabled() and not self.property("bankBacklight"):
            light = color("muted")
            lit = False
        r = QRectF(self.rect()).adjusted(3, 3, -3, -5)
        radius = (
            min(r.width(), r.height()) / 2
            if role == "transport"
            else setting["key_radius"]
        )
        if self.isEnabled() and not lit:
            standby = color("metal_mid")
            standby.setAlpha(setting["inactive_key_alpha"])
            p.setPen(QPen(standby, 1))
            p.drawRoundedRect(r.adjusted(-1, -1, 1, 1), radius, radius)
        if self.isDown():
            r.translate(0, 2)
        if lit:
            glow(p, r, light, radius, strength)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color("shadow"))
        p.drawRoundedRect(r.translated(0, 3), radius, radius)
        rim = QLinearGradient(r.topLeft(), r.bottomLeft())
        for stop, name in (
            (0, "metal_light"),
            (0.2, "metal_dark"),
            (0.7, "shadow"),
            (1, "metal_mid"),
        ):
            rim.setColorAt(stop, color(name))
        p.setBrush(QBrush(rim))
        rim_light = QColor(light)
        if state in ("ready", "backlit"):
            rim_light.setAlpha(setting["ready_rim_alpha"])
        p.setPen(
            QPen(
                rim_light
                if lit
                else color("metal_light")
                if self.underMouse() or self.hasFocus()
                else color("metal_mid"),
                1.1,
            )
        )
        p.drawRoundedRect(r, radius, radius)
        face = r.adjusted(3, 3, -3, -3)
        gradient = QLinearGradient(face.topLeft(), face.bottomLeft())
        for stop, name in (
            (0, "raised"),
            (0.16, "panel"),
            (0.75, "screen"),
            (1, "metal_dark"),
        ):
            gradient.setColorAt(stop, color(name))
        p.setBrush(QBrush(gradient))
        p.setPen(QPen(color("shadow"), 1))
        p.drawRoundedRect(face, radius - 2, radius - 2)
        if lit:
            emission = QRadialGradient(face.center(), face.width() * 0.65)
            center = QColor(light)
            center.setAlpha(
                round(
                    strength
                    * setting["emission_alpha"].get(
                        role, setting["emission_alpha"]["key"]
                    )
                )
            )
            edge = QColor(light)
            edge.setAlpha(
                round(
                    strength
                    * setting["emission_edge_alpha"].get(
                        role, setting["emission_edge_alpha"]["key"]
                    )
                )
            )
            emission.setColorAt(0, center)
            emission.setColorAt(1, edge)
            p.setBrush(QBrush(emission))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(face, radius - 2, radius - 2)
            p.setPen(QPen(rim_light, 1.3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1.5, 1.5, -1.5, -1.5), radius - 1, radius - 1)
        highlight = QColor(color("text"))
        highlight.setAlpha(55)
        p.setPen(QPen(highlight, 0.6))
        if role == "transport":
            p.drawArc(face, 45 * 16, 90 * 16)
        else:
            p.drawLine(face.topLeft() + QPointF(3, 1), face.topRight() + QPointF(-3, 1))
        font = self.font()
        font.setBold(True)
        font.setLetterSpacing(
            QFont.SpacingType.AbsoluteSpacing, setting["button_tracking_px"]
        )
        measured_text = (
            f"FX {self.text().split(' ', 1)[0]}"
            if role == "fx" and self.property("selectorExternal")
            else self.text()
        )
        needed = QFontMetricsF(font).horizontalAdvance(measured_text)
        if role != "pad" and needed > face.width() - 4:
            font.setStretch(max(65, round(100 * (face.width() - 4) / needed)))
        p.setFont(font)
        luminance = (
            0.2126 * light.redF() + 0.7152 * light.greenF() + 0.0722 * light.blueF()
        )
        text = (
            color("screen")
            if state == "active" and luminance > setting["lit_text_luminance"]
            else color("text")
            if lit or self.underMouse()
            else color("muted")
        )
        if not self.isEnabled():
            text = color("muted")
        p.setPen(text)
        if role == "fx":
            number, label = self.text().split(" ", 1)
            if self.property("selectorExternal"):
                label = "ON" if self.isChecked() or self.isDown() else "OFF"
                number = f"FX {number}"
            font.setPixelSize(setting["fx_number_px"])
            p.setFont(font)
            p.drawText(
                face.adjusted(0, -1, 0, -face.height() * 0.35),
                Qt.AlignmentFlag.AlignCenter,
                number,
            )
            small = self.font()
            small.setPixelSize(setting["fx_caption_px"])
            small.setStretch(
                max(
                    60,
                    min(
                        100,
                        round(
                            100
                            * (face.width() - 2)
                            / max(1, QFontMetricsF(small).horizontalAdvance(label))
                        ),
                    ),
                )
            )
            p.setFont(small)
            p.drawText(
                face.adjusted(0, face.height() * 0.42, 0, 1),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        elif role == "pad" and "·" in self.text():
            number, stamp = self.text().split("·", 1)
            font.setPixelSize(setting["pad_number_px"])
            p.setFont(font)
            p.drawText(
                face.adjusted(0, 0, 0, -face.height() * 0.4),
                Qt.AlignmentFlag.AlignCenter,
                number.strip(),
            )
            small = self.font()
            small.setPixelSize(setting["pad_caption_px"])
            p.setFont(small)
            p.drawText(
                face.adjusted(0, face.height() * 0.58, 0, 0),
                Qt.AlignmentFlag.AlignCenter,
                QFontMetricsF(small).elidedText(
                    stamp.strip(), Qt.TextElideMode.ElideRight, max(1, face.width() - 4)
                ),
            )
        elif self.objectName().startswith("Play"):
            size = min(face.height() * 0.48, face.width() * 0.15)
            center = face.center()
            if self.text() == "PAUSA":
                for x in (center.x() - size * 0.65, center.x() + size * 0.2):
                    p.fillRect(
                        QRectF(x, center.y() - size, size * 0.45, size * 2), text
                    )
            else:
                p.setBrush(text)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawPolygon(
                    QPolygonF(
                        [
                            QPointF(center.x() - size * 0.55, center.y() - size),
                            QPointF(center.x() - size * 0.55, center.y() + size),
                            QPointF(center.x() + size * 0.85, center.y()),
                        ]
                    )
                )
        else:
            p.drawText(face, Qt.AlignmentFlag.AlignCenter, self.text())


class HardwareSlider(QSlider):
    def paintEvent(self, event):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        groove = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider,
            option,
            QStyle.SubControl.SC_SliderGroove,
            self,
        )
        handle = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider,
            option,
            QStyle.SubControl.SC_SliderHandle,
            self,
        )
        vertical = self.orientation() == Qt.Orientation.Vertical
        light = accent(self.property("deckName") or "A")
        setting = get_config()["appearance"]["hardware"]
        p.setBrush(color("shadow"))
        p.setPen(QPen(color("metal_mid"), 1))
        p.drawRoundedRect(QRectF(groove).adjusted(-2, -2, 2, 2), 3, 3)
        tint = QColor(light)
        tint.setAlpha(110)
        p.setPen(QPen(tint, 1))
        if vertical:
            p.drawLine(
                groove.center().x(),
                groove.top() + 3,
                groove.center().x(),
                groove.bottom() - 3,
            )
        else:
            p.drawLine(
                groove.left() + 3,
                groove.center().y(),
                groove.right() - 3,
                groove.center().y(),
            )
        count = setting["fader_ticks"]
        p.setPen(QPen(color("metal_light"), 0.8))
        for index in range(count):
            fraction = index / (count - 1)
            length = 7 if index % 2 == 0 else 4
            if vertical:
                y = groove.top() + fraction * groove.height()
                p.drawLine(
                    QPointF(groove.left() - length - 4, y),
                    QPointF(groove.left() - 4, y),
                )
                p.drawLine(
                    QPointF(groove.right() + 4, y),
                    QPointF(groove.right() + length + 4, y),
                )
            else:
                x = groove.left() + fraction * groove.width()
                p.drawLine(
                    QPointF(x, groove.top() - length - 3), QPointF(x, groove.top() - 3)
                )
                p.drawLine(
                    QPointF(x, groove.bottom() + 3),
                    QPointF(x, groove.bottom() + length + 3),
                )
        cap = QRectF(handle)
        p.setBrush(color("shadow"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(cap.translated(1, 3), 2, 2)
        gradient = QLinearGradient(
            cap.topLeft(), cap.bottomLeft() if vertical else cap.topRight()
        )
        for stop, name in (
            (0, "metal_light"),
            (0.15, "text"),
            (0.3, "metal_mid"),
            (0.5, "metal_dark"),
            (0.7, "metal_light"),
            (1, "metal_dark"),
        ):
            gradient.setColorAt(stop, color(name))
        p.setBrush(QBrush(gradient))
        p.setPen(QPen(color("shadow"), 1))
        p.drawRoundedRect(cap, 2, 2)
        p.setPen(QPen(color("shadow"), 2))
        if vertical:
            p.drawLine(
                QPointF(cap.left() + 2, cap.center().y()),
                QPointF(cap.right() - 2, cap.center().y()),
            )
        else:
            p.drawLine(
                QPointF(cap.center().x(), cap.top() + 2),
                QPointF(cap.center().x(), cap.bottom() - 2),
            )
