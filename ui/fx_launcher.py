"""Rack Filter/FX central: cuatro selectores y cantidad independiente A/B."""

from PyQt6.QtCore import QEvent, QPoint, Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QVBoxLayout,
)

from utils.config import get_config

from .hardware import HardwareButton as QPushButton
from .hardware import HardwarePanel as QFrame
from .theme import metrics


class FxAssignmentCombo(QComboBox):
    def wheelEvent(self, event):
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()


class FxRack(QFrame):
    def __init__(self, deck_a, deck_b, parent=None):
        super().__init__(parent)
        self.decks = (deck_a, deck_b)
        self.settings = get_config()["effects"]["launcher"]
        self.service = deck_a.service.fx
        self._displayed_assignments = None
        self.assignment_button = QPushButton("Asignar FX")
        self.assignment_button.clicked.connect(self._show_assignments)
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("FX: Fijar", "toggle")
        self.mode_combo.addItem("FX: Mantener", "hold")
        self.mode_combo.setCurrentIndex(self.mode_combo.findData(self.service.mode))
        self.mode_combo.currentIndexChanged.connect(self._mode_changed)
        self.off_button = QPushButton("FX OFF")
        self.off_button.clicked.connect(self._all_off)
        self.off_button.setToolTip(
            "Quitar la selección FX y centrar los mandos de ambos decks"
        )
        self.mode_combo.setToolTip(
            "Fijar conmuta con clic; Mantener arma el efecto mientras pulsas"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        bank = QHBoxLayout()
        bank.setSpacing(3)
        self.pads = {}
        self.slot_buttons = []
        self.assignment_combos = []
        for index, name in enumerate(self.assignments):
            definition = self.settings["catalog"][name]
            column = QVBoxLayout()
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(2)
            combo = FxAssignmentCombo()
            combo.setObjectName("FxAssignment")
            combo.setAccessibleName(f"Efecto FX{index + 1}")
            combo.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(1)
            combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            combo.setFixedHeight(metrics()["fx_assignment_height"])
            for effect, item in self.settings["catalog"].items():
                combo.addItem(item["label"], effect)
            combo.setCurrentIndex(combo.findData(name))
            combo.setToolTip(f"Cambiar efecto del botón FX{index + 1}")
            combo.currentIndexChanged.connect(
                lambda value, slot=index, box=combo: self.assign_effect(
                    slot, box.currentData()
                )
            )
            column.addWidget(combo)
            self.assignment_combos.append(combo)
            button = QPushButton()
            button.setProperty("hardwareRole", "fx")
            button.setProperty("selectorExternal", True)
            button.setProperty("accentKey", definition["color"])
            button.setCheckable(True)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.setFixedHeight(metrics()["fx_selector_height"])
            button.setToolTip(definition["label"])
            button.pressed.connect(
                lambda index=index: self._press(self.assignments[index])
            )
            button.released.connect(
                lambda index=index: self._release(self.assignments[index])
            )
            button.clicked.connect(
                lambda checked, index=index: self._click(
                    self.assignments[index], checked
                )
            )
            column.addWidget(button)
            bank.addLayout(column, 1)
            self.pads[name] = button
            self.slot_buttons.append(button)
        layout.addLayout(bank)
        knobs = QHBoxLayout()
        self.amount_knobs = {}
        self.amount_labels = {}
        for widget in self.decks:
            name = widget.deck_name
            knob = widget.filter_knob
            self.amount_knobs[name] = knob
            knob.set_on_change(lambda value, name=name: self._apply(name))
            group = QVBoxLayout()
            group.setSpacing(0)
            label = QLabel(f"{name} · FILTER")
            label.setObjectName("Muted")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.amount_labels[name] = label
            group.addWidget(label)
            group.addWidget(knob, 0, Qt.AlignmentFlag.AlignHCenter)
            knobs.addLayout(group, 1)
        layout.addLayout(knobs)
        self._refresh_assignments()
        self.refresh()

    def _refresh_assignments(self):
        self.pads = dict(zip(self.assignments, self.slot_buttons, strict=True))
        for index, (name, button) in enumerate(self.pads.items()):
            label = self.settings["catalog"][name]["label"]
            button.setProperty("accentKey", self.settings["catalog"][name]["color"])
            button.setText(f"{index + 1} {label}")
            button.setAccessibleName(f"Activar FX{index + 1}: {label}")
            button.setToolTip(
                f"FX{index + 1}: {label}. Cambiar en el selector de arriba."
            )
            combo = self.assignment_combos[index]
            previous = combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(name))
            combo.blockSignals(previous)

    @property
    def assignments(self):
        return self.service.assignments

    @property
    def selected(self):
        return self.service.selected

    def assign_effect(self, slot: int, effect: str) -> None:
        self.service.assign_effect(slot, effect)
        self.refresh()

    def restore_assignments(self, assignments) -> None:
        self.service.restore_assignments(assignments)
        self.refresh()

    def _mode_changed(self):
        self.service.set_mode(self.mode_combo.currentData())
        self.refresh()

    def _show_assignments(self):
        menu = QMenu(self)
        for slot, selected in enumerate(self.assignments):
            bank = menu.addMenu(
                f"FX{slot + 1} · {self.settings['catalog'][selected]['label']}"
            )
            for name, definition in self.settings["catalog"].items():
                action = bank.addAction(definition["label"])
                action.setCheckable(True)
                action.setChecked(name == selected)
                action.triggered.connect(
                    lambda checked=False, slot=slot, name=name: self.assign_effect(
                        slot, name
                    )
                )
        menu.exec(
            self.assignment_button.mapToGlobal(
                QPoint(0, self.assignment_button.height())
            )
        )

    def handle_button(self, slot: int, pressed: bool, source: str) -> None:
        self.service.button(slot, pressed, source)
        self.refresh()

    def _apply(self, deck_name=None):
        for name, knob in self.amount_knobs.items():
            if deck_name is None or name == deck_name:
                self.service.set_amount(name, knob.get_value())
        self.refresh()

    def _set(self, name, enabled):
        self.service.set_selected(name, enabled)
        self.refresh()

    def _press(self, name, owner="mouse"):
        if self.service.mode == "hold":
            self.service.button(self.assignments.index(name), True, owner)
            self.refresh()

    def _release(self, name, owner="mouse"):
        if self.service.mode == "hold" and name in self.assignments:
            self.service.button(self.assignments.index(name), False, owner)
            self.refresh()

    def _click(self, name, checked):
        if self.service.mode == "toggle":
            self.service.set_selected(name, checked)
        self.refresh()

    def _all_off(self):
        self.service.all_off()
        self.refresh()

    def release_held(self):
        if self.service.closed:
            return
        self.service.release_owner()
        self.refresh()

    def release_mouse_held(self) -> None:
        if self.service.closed:
            return
        self.service.release_owner("mouse")
        self.refresh()

    def refresh(self):
        state = self.service.snapshot()
        assignments = tuple(state["assignments"])
        if assignments != self._displayed_assignments:
            self._refresh_assignments()
            self._displayed_assignments = assignments
        blocked = self.mode_combo.blockSignals(True)
        self.mode_combo.setCurrentIndex(self.mode_combo.findData(state["mode"]))
        self.mode_combo.blockSignals(blocked)
        for name, button in self.pads.items():
            button.setChecked(name in state["selected"])
        for widget in self.decks:
            name = widget.deck_name
            chain = widget.deck.effects
            self.amount_knobs[name].set_value(state["amounts"][name], emit=False)
            label = (
                "BYPASS"
                if chain.bypass
                else f"FX {chain.fx_depth:.0%}"
                if state["selected"]
                else "FILTER"
            )
            self.amount_labels[name].setText(f"{name} · {label}")
            self.amount_knobs[name].setToolTip(
                "Centro seco; girar aplica la cantidad de FX al deck. Sin FX seleccionados: filtro bipolar."
            )

    def event(self, event):
        if event.type() in (QEvent.Type.Hide, QEvent.Type.WindowDeactivate):
            self.release_mouse_held()
        return super().event(event)
