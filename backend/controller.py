"""Acciones MIDI extraídas: sin widgets ni espera por el event loop Qt."""

import logging
import math
import threading

from utils.config import get_config

from .coordinator import CoordinatorClosed, CoordinatorFull, coordinated

logger = logging.getLogger(__name__)


class ControllerRouter:
    actions = frozenset(
        (
            "play_pause",
            "cue",
            "sync",
            "gain",
            "eq_low",
            "eq_mid",
            "eq_high",
            "volume",
            "pitch",
            "crossfade",
            "autoloop_step",
            "autoloop_toggle",
            "fx_button",
            "filter_fx",
            "jog_touch",
            "jog_move",
            "vinyl",
            "slip",
            "hotcue",
            "browse",
            "load",
        )
    )

    def __init__(self, backend):
        self.backend = backend
        self.coordinator = None
        self.last_thread_id = None

    @staticmethod
    def _value(action: dict) -> float:
        value = action["value"]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("Valor de control no finito")
        return max(0.0, min(1.0, float(value)))

    @coordinated
    def dispatch(self, source: str, action: dict) -> bool:
        name = action.get("action")
        if name not in self.actions:
            return False
        self.last_thread_id = threading.get_ident()
        settings = get_config()
        if name == "browse":
            self.backend.navigation.browse(action["delta"])
        elif name == "load":
            self.backend.navigation.load_selected(action["deck"])
        elif name == "fx_button":
            self.backend.fx.button(action["slot"], action["pressed"], source)
        elif name == "filter_fx":
            self.backend.fx.set_amount(action["deck"], self._value(action))
        elif name == "crossfade":
            steps = settings["ui"]["crossfade_steps"]
            self.backend.engine.mixer.set_crossfade(
                round(self._value(action) * steps) / steps
            )
        else:
            service = self.backend.decks.get(action.get("deck"))
            if service is None:
                raise ValueError("Acción sin deck válido")
            if name in ("jog_touch", "jog_move"):
                service.performance.controller_jog(source, action)
            elif name == "hotcue":
                service.performance.controller_pad(
                    source,
                    action["slot"],
                    action["pressed"],
                    action.get("clear", False),
                )
            elif name in ("vinyl", "slip"):
                service.performance.set_modes(
                    **{name: not getattr(service.performance, name)}
                )
            elif name == "play_pause":
                service.play_pause()
            elif name == "cue":
                service.cue()
            elif name == "sync":
                self.backend.engine.request_sync(service.name)
            elif name == "gain":
                service.set_gain(self._value(action))
            elif name.startswith("eq_"):
                service.set_eq(name[3:], self._value(action))
            elif name == "volume":
                maximum = action.get("volume_max", settings["deck"]["volume_max"])
                if (
                    type(maximum) not in (int, float)
                    or not math.isfinite(maximum)
                    or maximum < 0
                ):
                    raise ValueError("Escala de volumen inválida")
                steps = settings["ui"]["volume_steps_per_unit"]
                service.set_volume(round(self._value(action) * maximum * steps) / steps)
            elif name == "pitch":
                steps = settings["ui"]["pitch_steps_per_semitone"]
                low, high = (
                    round(settings["deck"][key] * steps)
                    for key in ("pitch_min", "pitch_max")
                )
                service.set_pitch(
                    round(low + self._value(action) * (high - low)) / steps
                )
            elif name == "autoloop_step":
                service.deck.autoloop_step(action["delta"])
            elif action.get("pressed", True):
                service.deck.autoloop_toggle()
        notify = getattr(self.backend.engine, "notify_controls", None)
        if notify is not None:
            notify()
        return True


class ControllerBridge:
    """El callback de dispositivo nunca ejecuta widgets ni espera una respuesta."""

    def __init__(self, backend, fallback=None):
        self.backend, self.fallback = backend, fallback
        self.last_error = None
        self.unsupported = set()

    def __call__(self, source: str, action: dict) -> None:
        if action.get("action") not in self.backend.controller_router.actions:
            if self.fallback is not None:
                self.fallback(source, action)
            elif action.get("action") not in self.unsupported:
                self.unsupported.add(action.get("action"))
                self.last_error = "Acción sin ruta extraída: " + str(
                    action.get("action")
                )
                logger.warning("%s; fuente=%s", self.last_error, source)
            return
        try:
            future = self.backend.coordinator.submit(
                self.backend.controller_router.dispatch, source, dict(action)
            )
        except (CoordinatorClosed, CoordinatorFull) as exc:
            self.last_error = str(exc)
            logger.warning(
                "Control no encolado: fuente=%s acción=%s error=%s",
                source,
                action.get("action"),
                exc,
            )
            return

        def completed(result):
            error = result.exception()
            if error is not None:
                self.last_error = str(error)
                logger.error(
                    "Error de control: fuente=%s acción=%s error=%s",
                    source,
                    action.get("action"),
                    error,
                )

        future.add_done_callback(completed)
