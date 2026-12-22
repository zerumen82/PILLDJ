from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractButton,
    QAbstractSlider,
    QCheckBox,
    QComboBox,
    QDialog,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from utils.config import get_config
from utils.identity import APP_NAME, APP_VERSION

from .branding import application_icon
from .fx_launcher import FxRack
from .hardware import HardwareButton
from .hardware import HardwarePanel as QFrame
from .hardware import HardwareSlider as QSlider
from .power_meters import PowerMeterWidget
from .theme import accent, metrics


class MixerWidget(QFrame):
    def __init__(self, engine, deck_a, deck_b, parent=None):
        super().__init__(parent)
        self.engine = engine
        self._decks = (deck_a, deck_b)
        self.setObjectName("Mixer")
        self.setFixedWidth(metrics()["mixer_width"])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(metrics()["mixer_spacing"])
        title = QLabel(APP_NAME)
        title.setObjectName("Brand")
        self._illuminate(title, "A")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand = QHBoxLayout()
        brand.addStretch(1)
        self.brand_icon = QLabel()
        self.brand_icon.setObjectName("BrandPill")
        side = metrics()["brand_icon_size"]
        self.brand_icon.setPixmap(application_icon().pixmap(side, side))
        self.brand_icon.setFixedSize(side, side)
        brand.addWidget(self.brand_icon)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        brand_text.addWidget(title)
        self.version_label = QLabel(f"v{APP_VERSION}")
        self.version_label.setObjectName("Version")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.version_label.setAccessibleName("Versión de PILLDJ")
        brand_text.addWidget(self.version_label)
        brand.addLayout(brand_text)
        brand.addStretch(1)
        layout.addLayout(brand)
        selectors = QHBoxLayout()
        self.eq_mode_combos = {}
        tabs = QTabWidget()
        self.advanced_tabs = tabs
        self.advanced = QDialog(self)
        self.advanced.setWindowTitle("PILLDJ · Ajustes")
        advanced_layout = QVBoxLayout(self.advanced)
        advanced_layout.addWidget(tabs)
        audio_page = QWidget()
        audio_layout = QVBoxLayout(audio_page)
        self.audio_diagnostics = QLabel()
        self.audio_diagnostics.setWordWrap(True)
        audio_layout.addWidget(self.audio_diagnostics)
        self.audio_restart_button = HardwareButton("Reiniciar audio")
        self.audio_restart_button.setToolTip(
            "Detiene y vuelve a abrir la salida; conserva mandos, posición y Hot Cues."
        )
        self.audio_restart_button.clicked.connect(self._restart_audio)
        audio_layout.addWidget(self.audio_restart_button)
        audio_layout.addStretch()
        tabs.addTab(audio_page, "Audio")
        self._diagnostic_timer = QTimer(self)
        self._diagnostic_timer.setInterval(
            get_config()["audio"]["diagnostic_refresh_ms"]
        )
        self._diagnostic_timer.timeout.connect(self._refresh_audio_diagnostics)
        self._diagnostic_timer.start()
        self._refresh_audio_diagnostics()
        self.setup_button = HardwareButton("SETUP")
        self.setup_button.clicked.connect(self.advanced.show)
        eq_page = QWidget()
        eq_grid = QGridLayout(eq_page)
        eq_grid.setContentsMargins(2, 2, 2, 2)
        eq_grid.setVerticalSpacing(0)
        for row in range(4):
            eq_grid.setRowStretch(row, 1)
        self.master_meter = PowerMeterWidget(deck_name="A")
        for column, meter in (
            (1, deck_a.meter),
            (2, self.master_meter),
            (3, deck_b.meter),
        ):
            meter.compact = True
            meter.caption = {1: "A", 2: "M", 3: "B"}[column]
            meter.setMinimumSize(
                get_config()["appearance"]["hardware"]["meter_strip_width"], 1
            )
            meter.setMaximumWidth(
                get_config()["appearance"]["hardware"]["meter_strip_width"]
            )
            eq_grid.addWidget(meter, 0, column, 4, 1)
        self._eq_labels = {}
        self.auxiliary_functions = {}
        eq_settings = QWidget()
        eq_settings_layout = QVBoxLayout(eq_settings)
        explanation = QLabel(
            "AUX es un ajuste adicional de software. El panel físico conserva "
            "siempre GAIN, HIGH, MID y LOW."
        )
        explanation.setWordWrap(True)
        eq_settings_layout.addWidget(explanation)
        auxiliary_row = QHBoxLayout()
        eq_settings_layout.addLayout(auxiliary_row)
        eq_settings_layout.addStretch()
        for column, widget in enumerate(self._decks):
            name = widget.deck_name
            combo = QComboBox()
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(4)
            combo.setToolTip(f"Modo EQ del deck {name}")
            self.eq_mode_combos[name] = combo
            combo.currentIndexChanged.connect(
                lambda index, w=widget: self._set_eq_mode(w)
            )
            widget.eq_modes_changed.connect(lambda w=widget: self.refresh_eq_modes(w))
            selectors.addWidget(combo, 1)
            for row, attribute in enumerate(
                ("gain_knob", "high_knob", "mid_knob", "bass_knob")
            ):
                group = QWidget()
                group_layout = QVBoxLayout(group)
                group_layout.setContentsMargins(0, 0, 0, 0)
                group_layout.setSpacing(0)
                group_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
                label = QLabel()
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                label.setObjectName("EqLegend")
                label.setProperty("deckName", name)
                self._illuminate(label, name)
                label.setSizePolicy(
                    QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed
                )
                group_layout.addWidget(label)
                group_layout.addWidget(
                    getattr(widget, attribute), 0, Qt.AlignmentFlag.AlignHCenter
                )
                eq_grid.addWidget(group, row, column * 4)
                self._eq_labels[(name, attribute)] = (label, group)
            self._eq_labels[(name, "gain_knob")][0].setText("GAIN")
            widget.gain_knob.caption = ""
            auxiliary_group = QWidget()
            auxiliary_layout = QVBoxLayout(auxiliary_group)
            auxiliary_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
            auxiliary_layout.addWidget(QLabel(f"DECK {name} · AUX"))
            function = QLabel()
            function.setObjectName("Muted")
            self.auxiliary_functions[name] = function
            auxiliary_layout.addWidget(function)
            auxiliary_layout.addWidget(
                widget.mid2_knob, 0, Qt.AlignmentFlag.AlignHCenter
            )
            auxiliary_row.addWidget(auxiliary_group)
            self.refresh_eq_modes(widget)
        tabs.addTab(eq_settings, "EQ adicional")
        self.eq_mode_combo = self.eq_mode_combos["A"]
        layout.addLayout(selectors)
        layout.addWidget(eq_page, 1)
        fx = QWidget()
        fx_grid = QGridLayout(fx)
        self.fx_controls = {}
        self.bypass_controls = {}
        for column, widget in enumerate((deck_a, deck_b)):
            fx_grid.addWidget(QLabel(f"DECK {widget.deck_name}"), 0, column)
            chain = widget.deck.effects
            for row, (label, target, attribute, maximum) in enumerate(
                (
                    ("Delay mix", chain.delay, "mix", 1.0),
                    (
                        "Delay tiempo",
                        chain.delay,
                        "time",
                        chain.delay.max_delay_samples / chain.sample_rate,
                    ),
                    (
                        "Delay feedback",
                        chain.delay,
                        "feedback",
                        get_config()["effects"]["delay_feedback_max"],
                    ),
                    ("Reverb mix", chain.reverb, "mix", 1.0),
                ),
                start=1,
            ):
                group = QWidget()
                group_layout = QVBoxLayout(group)
                group_layout.setContentsMargins(0, 0, 0, 0)
                group_layout.addWidget(QLabel(label))
                slider = QSlider(Qt.Orientation.Horizontal)
                slider.setRange(0, 1000)
                slider.setValue(round(getattr(target, attribute) / maximum * 1000))
                slider.valueChanged.connect(
                    lambda value,
                    obj=target,
                    key=attribute,
                    scale=maximum: deck_a.service.coordinator.call(
                        setattr, obj, key, value / 1000 * scale
                    )
                )
                group_layout.addWidget(slider)
                fx_grid.addWidget(group, row, column)
                self.fx_controls[(widget.deck_name, attribute, label)] = slider
            bypass = QCheckBox("Bypass FX")
            bypass.toggled.connect(
                lambda checked, name=widget.deck_name: deck_a.service.fx.set_bypass(
                    name, checked
                )
            )
            fx_grid.addWidget(bypass, 5, column)
            self.bypass_controls[widget.deck_name] = bypass
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(fx)
        tabs.addTab(scroll, "FX")
        self.fx_rack = FxRack(deck_a, deck_b)
        faders = QHBoxLayout()
        faders.setSpacing(2)
        faders.addWidget(deck_a.volume_slider)
        faders.addWidget(self.fx_rack, 1)
        faders.addWidget(deck_b.volume_slider)
        layout.addLayout(faders)
        mix_settings = QWidget()
        mix_layout = QVBoxLayout(mix_settings)
        mix_layout.setContentsMargins(2, 2, 2, 2)
        curve = QComboBox()
        curve.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        curve.setMinimumContentsLength(8)
        for name, definition in engine.mixer.settings["curves"].items():
            curve.addItem(definition["label"], name)
        curve.setCurrentIndex(curve.findData(engine.mixer.curve))
        curve.currentIndexChanged.connect(
            lambda: deck_a.service.coordinator.call(
                engine.mixer.set_curve, curve.currentData()
            )
        )
        self.curve_combo = curve
        mix_layout.addWidget(curve)
        self.reverse_checkbox = QCheckBox("Invertir crossfader · Hamster")
        self.reverse_checkbox.toggled.connect(
            lambda value: deck_a.service.coordinator.call(
                engine.mixer.set_reverse, value
            )
        )
        mix_layout.addWidget(self.reverse_checkbox)
        assignments = QHBoxLayout()
        for name in ("A", "B"):
            combo = QComboBox()
            for label, value in (
                ("L", "left"),
                ("R", "right"),
                ("Thru", "thru"),
            ):
                combo.addItem(f"{name} · {label}", value)
            combo.setCurrentIndex(0 if name == "A" else 1)
            combo.currentIndexChanged.connect(
                lambda index, combo=combo, name=name: deck_a.service.coordinator.call(
                    engine.mixer.set_assignment, name, combo.currentData()
                )
            )
            assignments.addWidget(combo)
        mix_layout.addLayout(assignments)
        mix_layout.addStretch()
        tabs.addTab(mix_settings, "Mezcla")
        cross = QHBoxLayout()
        cross.addWidget(QLabel("A"))
        self.crossfader = QSlider(Qt.Orientation.Horizontal)
        crossfade_steps = get_config()["ui"]["crossfade_steps"]
        self.crossfader.setRange(0, crossfade_steps)
        self.crossfader.setValue(round(engine.mixer.crossfade * crossfade_steps))
        self.crossfader.valueChanged.connect(
            lambda value: deck_a.service.coordinator.call(
                engine.mixer.set_crossfade, value / crossfade_steps
            )
        )
        cross.addWidget(self.crossfader, 1)
        cross.addWidget(QLabel("B"))
        layout.addLayout(cross)
        notify = getattr(engine, "notify_controls", None)
        if notify is not None:
            for slider in self.findChildren(QAbstractSlider):
                slider.valueChanged.connect(notify)
            for combo in self.findChildren(QComboBox):
                combo.currentIndexChanged.connect(notify)
            for button in self.findChildren(QAbstractButton):
                button.clicked.connect(notify)

    def _illuminate(self, label, deck_name) -> None:
        settings = get_config()["appearance"]["hardware"]
        glow = QGraphicsDropShadowEffect(label)
        glow.setOffset(0, 0)
        glow.setBlurRadius(settings["label_glow_radius"])
        light = QColor(accent(deck_name))
        light.setAlpha(settings["label_glow_alpha"])
        glow.setColor(light)
        label.setGraphicsEffect(glow)

    def _restart_audio(self):
        self.audio_restart_button.setEnabled(False)
        try:
            self.engine.start()
        finally:
            self.audio_restart_button.setEnabled(True)
            self._refresh_audio_diagnostics()

    def _refresh_audio_diagnostics(self):
        value = self.engine.diagnostics()
        reported = value["reported_output_ms"]
        p95 = value["callback_p95_ms"]
        ipc = value.get("ipc_to_callback_p95_ms")
        control = value.get("control_to_callback_p95_ms")
        self.audio_diagnostics.setText(
            f"{self.engine.sample_rate} Hz · {self.engine.block_size} frames\n"
            f"Bloque: {value['block_ms']:.2f} ms · petición: {value['requested_latency']}\n"
            + (
                f"Salida reportada por driver: {reported:.2f} ms\n"
                if reported is not None
                else "Audio detenido\n"
            )
            + (f"Cálculo callback p95: {p95:.2f} ms\n" if p95 is not None else "")
            + (f"IPC → callback p95: {ipc:.2f} ms\n" if ipc is not None else "")
            + (
                f"Control encolado → callback p95: {control:.2f} ms\n"
                if control is not None
                else ""
            )
            + f"Underflows: {value['underflows']}\nLa latencia del bloque no es la latencia total."
        )

    def refresh_eq_modes(self, widget) -> None:
        combo = self.eq_mode_combos[widget.deck_name]
        current = widget.deck.eq_mode
        combo.blockSignals(True)
        combo.clear()
        modes = get_config()["effects"]["eq_modes"].copy()
        if widget.deck.stems_ready:
            modes.update(get_config()["stems"]["modes"])
        for mode, label in modes.items():
            combo.addItem(label, mode)
        combo.setCurrentIndex(combo.findData(current))
        combo.blockSignals(False)
        self._update_eq_labels(widget, current)

    def _update_eq_labels(self, widget, mode) -> None:
        functions = {
            "traditional": ("AGUDOS", "", "MEDIOS", "GRAVES"),
            "isolator": ("AGUDOS", "", "MEDIOS", "GRAVES"),
            "four_band": ("AGUDOS", "MEDIO ALTO", "MEDIO BAJO", "GRAVES"),
            "ezremix": ("INSTRUMENTOS", "", "VOZ", "RITMO"),
            "modern": ("AGUDOS BATERÍA", "", "VOZ / MELODÍA", "BAJO / BOMBO"),
            "stems": ("BATERÍA", "OTROS", "VOZ", "BAJO"),
        }[mode]
        physical_labels = ("HIGH", "MID", "LOW")
        descriptions = ["GAIN: ganancia de entrada"]
        for attribute, physical, function in zip(
            ("high_knob", "mid_knob", "bass_knob"),
            physical_labels,
            (functions[0], functions[2], functions[3]),
            strict=True,
        ):
            label, group = self._eq_labels[(widget.deck_name, attribute)]
            label.setText(physical)
            label.setWordWrap(True)
            knob = getattr(widget, attribute)
            knob.caption = ""
            knob.update()
            hint = f"{physical}: {function}"
            knob.setToolTip(hint)
            label.setToolTip(hint)
            if function:
                descriptions.append(hint)
        auxiliary_function = functions[1]
        widget.mid2_knob.setEnabled(bool(auxiliary_function))
        auxiliary_hint = (
            f"AUX: {auxiliary_function} · ajuste de software en SETUP"
            if auxiliary_function
            else "AUX no se usa en este modo"
        )
        widget.mid2_knob.setToolTip(auxiliary_hint)
        self.auxiliary_functions[widget.deck_name].setText(
            auxiliary_function or "No se usa en este modo"
        )
        if auxiliary_function:
            descriptions.append(auxiliary_hint)
        self.eq_mode_combos[widget.deck_name].setToolTip("\n".join(descriptions))

    def _set_eq_mode(self, widget) -> None:
        mode = self.eq_mode_combos[widget.deck_name].currentData()
        if mode is None:
            return
        widget.service.set_eq_mode(mode)
        widget._sync_service_controls()
        self._update_eq_labels(widget, mode)
