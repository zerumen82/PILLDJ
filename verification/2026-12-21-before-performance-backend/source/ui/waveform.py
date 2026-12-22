import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QGridLayout, QLabel, QWidget

from utils.config import get_config

from .theme import accent, color, metrics


class WaveformWidget(QWidget):
    seek_requested = pyqtSignal(float)

    def __init__(self, parent=None, deck_name="A", compact=False):
        super().__init__(parent)
        self.duration = self.position = 0.0
        self._closed = False
        self._x_range = None
        self._compact = compact
        self._peak = 1.0
        self.beat_times = np.array([], dtype=float)
        self.plot = pg.PlotWidget()
        self.plot.setBackground(color("screen"))
        self.plot.hideAxis("left")
        self.plot.hideAxis("bottom")
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.setMenuEnabled(False)
        self.plot.hideButtons()
        self.plot.setMinimumHeight(
            metrics()["overview_height" if compact else "waveform_height"]
        )
        self.plot.setMaximumHeight(
            metrics()["overview_height" if compact else "waveform_height"]
        )
        self.curve = self.plot.plot(
            pen=pg.mkPen(accent(deck_name), width=1),
            fillLevel=0,
            brush=pg.mkBrush(
                accent(deck_name).red(),
                accent(deck_name).green(),
                accent(deck_name).blue(),
                50,
            ),
        )
        bloom = accent(deck_name)
        bloom.setAlpha(45)
        self.glow_curve = self.plot.plot(pen=pg.mkPen(bloom, width=5))
        self.glow_curve.setZValue(-0.5)
        grid_color = accent(deck_name)
        grid_color.setAlpha(metrics()["beat_grid_alpha"])
        self.beat_lines = self.plot.plot(
            pen=pg.mkPen(grid_color, width=1), connect="finite"
        )
        self.beat_lines.setZValue(-1)
        self.playhead = pg.InfiniteLine(
            pos=0, angle=90, pen=pg.mkPen(color("text"), width=1)
        )
        self.plot.addItem(self.playhead)
        self.empty_label = QLabel("Sin pista cargada")
        self.empty_label.setObjectName("Muted")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.plot, 0, 0)
        layout.addWidget(self.empty_label, 0, 0)
        self.empty_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.plot.scene().sigMouseClicked.connect(self._clicked)

    def set_data(self, data, duration: float | None = None):
        if self._closed:
            return
        self.set_beats(())
        if data is None or len(data) == 0:
            self.curve.setData([], [])
            self.glow_curve.setData([], [])
            self.duration = 0
            self.empty_label.show()
            self.set_position(0)
            return
        self.empty_label.hide()
        data = np.asarray(data, dtype=np.float64)
        self.duration = duration if duration is not None else float(len(data))
        x = np.linspace(0, self.duration, len(data), endpoint=False)
        self.curve.setData(x, np.asarray(data))
        self.glow_curve.setData(x, np.asarray(data))
        self.plot.setXRange(0, self.duration, padding=0)
        peak = max(float(np.max(np.abs(data))), float(np.finfo(np.float32).eps))
        self.plot.setYRange(-peak, peak, padding=0.1)
        self._peak = peak
        self._x_range = None
        self.set_position(0)

    def set_beats(self, seconds) -> None:
        if self._closed:
            return
        self.beat_times = np.asarray(seconds, dtype=float)
        x = np.repeat(self.beat_times, 3)
        y = np.tile((-self._peak, self._peak, np.nan), len(self.beat_times))
        self.beat_lines.setData(x, y, connect="finite")

    def set_position(self, seconds: float) -> None:
        if self._closed:
            return
        self.position = max(0.0, float(seconds))
        if self.duration:
            self.position = min(self.duration, self.position)
        self.playhead.setPos(self.position)
        width = min(self.duration, get_config()["ui"]["timeline_seconds"])
        if not self._compact and width > 0:
            start = max(0, min(self.duration - width, self.position - width / 2))
            target = (start, start + width)
            if target != self._x_range:
                self.plot.setXRange(*target, padding=0)
                self._x_range = target

    def _clicked(self, event) -> None:
        if (
            not self._closed
            and self.duration
            and event.button() == Qt.MouseButton.LeftButton
        ):
            point = self.plot.plotItem.vb.mapSceneToView(event.scenePos())
            self.seek_requested.emit(max(0.0, min(self.duration, point.x())))

    def close_plot(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.plot.scene().sigMouseClicked.disconnect(self._clicked)
        # Retirar los items mientras sus wrappers/C++ siguen vivos. El GC puede
        # destruir después widgets de pruebas/sesiones en un orden distinto.
        self.plot.clear()
        self.plot.getViewBox().close()
        self.plot.close()
