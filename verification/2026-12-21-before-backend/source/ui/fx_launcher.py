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
        self.assignments = list(self.settings["assignments"])
        self.selected = frozenset()
        self._held = {}
        self.assignment_button = QPushButton("Asignar FX")
        self.assignment_button.clicked.connect(self._show_assignments)
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("FX: Fijar", "toggle")
        self.mode_combo.addItem("FX: Mantener", "hold")
        self.mode_combo.setCurrentIndex(self.mode_combo.findData(self.settings["mode"]))
        self.mode_combo.currentIndexChanged.connect(self._all_off)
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
        self._apply()
        self._refresh_assignments()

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

    def assign_effect(self, slot: int, effect: str) -> None:
        if (
            slot not in range(len(self.assignments))
            or effect not in self.settings["catalog"]
        ):
            raise ValueError("Asignación FX inválida")
        if self.assignments[slot] == effect:
            return
        self._all_off()
        if effect in self.assignments:
            previous = self.assignments.index(effect)
            self.assignments[previous] = self.assignments[slot]
        self.assignments[slot] = effect
        self._refresh_assignments()

    def restore_assignments(self, assignments) -> None:
        if (
            not isinstance(assignments, (list, tuple))
            or len(assignments) != len(self.assignments)
            or len(set(assignments)) != len(assignments)
            or any(name not in self.settings["catalog"] for name in assignments)
        ):
            raise ValueError("Banco FX guardado incompatible")
        self._all_off()
        self.assignments = list(assignments)
        self._refresh_assignments()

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
        if slot not in range(len(self.assignments)):
            raise ValueError("Botón FX fuera de rango")
        name = self.assignments[slot]
        owner = f"{source}:{slot}"
        if self.mode_combo.currentData() == "hold":
            self._press(name, owner) if pressed else self._release(name, owner)
        elif pressed:
            self._set(name, name not in self.selected)

    def _apply(self, deck_name=None):
        for widget in self.decks:
            if deck_name is not None and widget.deck_name != deck_name:
                continue
            chain = widget.deck.effects
            value = self.amount_knobs[widget.deck_name].get_value()
            chain.bypass = False
            if self.selected:
                depth = abs(value - 0.5) * 2
                for name in self.selected:
                    cutoff = self.settings["filter_cutoff"].get(name)
                    if cutoff is not None and getattr(chain, name).cutoff != cutoff:
                        getattr(chain, name).set_cutoff(cutoff)
                chain.configure_fx(self.selected, depth)
                text = f"{widget.deck_name} · FX {depth:.0%}"
            else:
                chain.all_fx_off()
                chain.set_fx_depth(1.0)
                widget._on_filter(value)
                text = f"{widget.deck_name} · FILTER"
            self.amount_labels[widget.deck_name].setText(text)
            self.amount_knobs[widget.deck_name].setToolTip(
                "Centro seco; girar aplica la cantidad de FX al deck. Sin FX seleccionados: filtro bipolar."
            )
        self.refresh()

    def _set(self, name, enabled):
        self.selected = self.selected | {name} if enabled else self.selected - {name}
        self._apply()

    def _press(self, name, owner="mouse"):
        if self.mode_combo.currentData() == "hold":
            self._held.setdefault(name, set()).add(owner)
            self._set(name, True)

    def _release(self, name, owner="mouse"):
        if name in self._held:
            self._held[name].discard(owner)
            if not self._held[name]:
                del self._held[name]
                self._set(name, False)

    def _click(self, name, checked):
        if self.mode_combo.currentData() == "toggle":
            self._set(name, checked)
        else:
            self.refresh()

    def _all_off(self):
        self._held.clear()
        self.selected = frozenset()
        for knob in self.amount_knobs.values():
            knob.set_value(0.5, emit=False)
        self._apply()

    def release_held(self):
        for name in tuple(self._held):
            for owner in tuple(self._held[name]):
                self._release(name, owner)

    def release_mouse_held(self) -> None:
        for name in tuple(self._held):
            self._release(name, "mouse")

    def refresh(self):
        for name, button in self.pads.items():
            button.setChecked(name in self.selected)
        for widget in self.decks:
            chain = widget.deck.effects
            state = (
                "BYPASS"
                if chain.bypass
                else f"FX {chain.fx_depth:.0%}"
                if self.selected
                else "FILTER"
            )
            self.amount_labels[widget.deck_name].setText(
                f"{widget.deck_name} · {state}"
            )

    def event(self, event):
        if event.type() in (QEvent.Type.Hide, QEvent.Type.WindowDeactivate):
            self.release_held()
        return super().event(event)
