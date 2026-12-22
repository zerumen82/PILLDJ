"""Biblioteca ampliada sobre la consola, sin cambiar la geometría del hardware."""

import weakref
from pathlib import Path

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
)

from utils.config import get_config

from .hardware import HardwareButton, HardwarePanel


class LibraryOverlay(HardwarePanel):
    def __init__(self, window):
        super().__init__(window.centralWidget())
        self._window = window
        self.setObjectName("LibraryOverlay")
        self._slot = None
        self._previous_focus = None
        self._split_sizes = []
        settings = get_config()["library"]["overlay"]
        layout = QVBoxLayout(self)
        padding = settings["padding"]
        layout.setContentsMargins(padding, padding, padding, padding)
        layout.setSpacing(settings["spacing"])
        controls = QHBoxLayout()
        title = QLabel("BIBLIOTECA / MIX")
        title.setObjectName("DeckMarkA")
        controls.addWidget(title)
        self.deck_labels = {}
        self.play_buttons = {}
        for name in ("A", "B"):
            label = QLabel()
            label.setObjectName("DeckMark" + name)
            label.setMinimumWidth(0)
            label.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
            )
            controls.addWidget(label, 1)
            self.deck_labels[name] = label
            button = HardwareButton()
            button.setCheckable(True)
            widget = getattr(window, f"deck_{name.lower()}_widget")
            button.clicked.connect(widget.play_btn.click)
            controls.addWidget(button)
            self.play_buttons[name] = button
        self.close_after_load = QCheckBox("Cerrar al cargar")
        self.close_after_load.setChecked(settings["close_after_load"])
        self.close_after_load.setToolTip(
            "Cerrar la biblioteca al enviar una canción seleccionada al deck."
        )
        controls.addWidget(self.close_after_load)
        self.close_button = HardwareButton("CERRAR  ×")
        self.close_button.clicked.connect(window.hide_library)
        controls.addWidget(self.close_button)
        layout.addLayout(controls)
        self.body = QVBoxLayout()
        layout.addLayout(self.body, 1)
        self.escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self.escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.escape.activated.connect(self._escape)
        self.hide()

    def expand(self) -> None:
        if self._slot is not None:
            return
        library = self._window.library
        splitter = self._window.main_splitter
        focused = QApplication.focusWidget()
        self._previous_focus = weakref.ref(focused) if focused is not None else None
        self._split_sizes = splitter.sizes()
        self._slot = HardwarePanel()
        self._slot.setObjectName("LibrarySlot")
        self._slot.setMinimumHeight(library.minimumSizeHint().height())
        self._slot.setSizePolicy(library.sizePolicy())
        self._slot.setMinimumWidth(0)
        self._slot.setToolTip("Biblioteca ampliada · volver con BIBLIOTECA")
        splitter.replaceWidget(splitter.indexOf(library), self._slot)
        self.body.addWidget(library)
        splitter.setSizes(self._split_sizes)
        library.expand_button.setText("COMPACTAR ↙")
        library.show()
        self.reposition()
        self.refresh()
        self.show()
        self.raise_()
        library.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        library.search.selectAll()

    def collapse(self) -> None:
        if self._slot is None:
            return
        library = self._window.library
        self.hide()
        self.body.removeWidget(library)
        splitter = self._window.main_splitter
        splitter.replaceWidget(splitter.indexOf(self._slot), library)
        library.expand_button.setText("BIBLIOTECA ↗")
        library.show()
        splitter.setSizes(self._split_sizes)
        self._slot.deleteLater()
        self._slot = None
        previous = self._previous_focus() if self._previous_focus else None
        try:
            if previous is not None and previous.isVisible():
                previous.setFocus(Qt.FocusReason.OtherFocusReason)
        except RuntimeError:
            pass  # El widget de foco anterior pudo cerrarse mientras se navegaba.
        self._previous_focus = None

    def reposition(self) -> None:
        central = self._window.centralWidget()
        rect = central.contentsRect()
        margins = central.layout().contentsMargins()
        top = self._window.deck_a_widget.mapTo(central, QPoint()).y()
        self.setGeometry(
            margins.left(),
            max(rect.top(), top),
            max(1, rect.width() - margins.left() - margins.right()),
            max(1, rect.bottom() + 1 - top - margins.bottom()),
        )

    def refresh(self) -> None:
        for name, label in self.deck_labels.items():
            deck = getattr(self._window.engine, f"deck_{name.lower()}")
            filename = Path(deck.filename).name if deck.filename else "Sin pista"
            seconds = deck.get_position_frames() / deck.sample_rate
            text = f"{name} · {filename} · {int(seconds // 60)}:{int(seconds % 60):02d}"
            if label.text() != text:
                label.setText(text)
                label.setToolTip(deck.filename or "Sin pista")
            button = self.play_buttons[name]
            button.setText(f"{name} · {'PAUSA' if deck.playing else 'PLAY'}")
            button.setChecked(deck.playing)
            button.setEnabled(deck.audio_data is not None)

    def _escape(self) -> None:
        if self._window.library.search.text():
            self._window.library.search.clear()
        else:
            self._window.hide_library()
