"""Despacho del contrato JSON en el coordinador local."""

import copy
import hashlib
import json
import logging
import math
from collections import OrderedDict
from pathlib import Path
from uuid import uuid4

from protocol.framing import PROTOCOL_VERSION, ProtocolError, encode_message
from utils.config import get_config
from utils.identity import APP_NAME, APP_VERSION

from .coordinator import coordinated
from .library_service import LibraryConflict
from .service import BackendService

logger = logging.getLogger(__name__)
_COMMANDS = frozenset(
    (
        "hello",
        "get_state",
        "load_track",
        "transport",
        "set_control",
        "get_waveform",
        "fx",
        "performance",
        "library_query",
        "library",
        "navigation",
        "mixer",
        "sync",
    )
)


class CommandError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _fields(
    payload: dict, required: tuple[str, ...], optional: tuple[str, ...] = ()
) -> None:
    actual = set(payload) - {"action"}
    if not set(required) <= actual or not actual <= set(required) | set(optional):
        raise CommandError("bad_request", "Campos de orden incompatibles")


def _number(value: object, low: float, high: float) -> float:
    if (
        type(value) not in (int, float)
        or not low <= value <= high
        or not math.isfinite(value)
    ):
        raise CommandError("bad_request", "Valor fuera de rango o no finito")
    return float(value)


class BackendAPI:
    """Una sesión por cliente, ejecutada por el mismo coordinador que los servicios.

    El listener y el cliente usan el mismo despacho; la cola coordinadora conserva
    un propietario para las mutaciones, independiente de Qt y del hilo I/O.
    """

    def __init__(self, backend: BackendService, session_id: str):
        self.backend, self.session_id = backend, session_id
        self.coordinator = backend.coordinator
        self._hello = False
        self._history: OrderedDict[str, tuple[bytes, dict]] = OrderedDict()
        self.owner = "rpc:" + uuid4().hex

    @coordinated
    def disconnect(self):
        self.backend.release_owner(self.owner)

    @staticmethod
    def _text(value):
        if not isinstance(value, str) or not value:
            raise CommandError("bad_request", "Texto o token de gesto inválido")
        return value

    @staticmethod
    def _boolean(value):
        if type(value) is not bool:
            raise CommandError("bad_request", "Se requiere un booleano")
        return value

    @staticmethod
    def _slot(value, maximum):
        if type(value) is not int or not 0 <= value < maximum:
            raise CommandError("bad_request", "Slot fuera de rango")
        return value

    def _fx(self, payload):
        fx = self.backend.fx
        operation = self._text(payload.get("operation"))
        fields = {
            "mode": ("mode",),
            "assign": ("slot", "effect"),
            "amount": ("deck", "value"),
            "bypass": ("deck", "enabled"),
            "button": ("slot", "pressed"),
            "off": (),
        }
        if operation not in fields:
            raise CommandError("bad_request", "Operación FX no válida")
        _fields(
            payload,
            ("operation", *fields[operation]),
            ("gesture_id",) if operation == "button" else (),
        )
        result = {}
        if operation == "mode":
            mode = self._text(payload["mode"])
            if mode not in ("hold", "toggle"):
                raise CommandError("bad_request", "Modo FX inválido")
            fx.set_mode(mode)
        elif operation == "assign":
            slot = self._slot(payload["slot"], len(fx.assignments))
            effect = self._text(payload["effect"])
            if effect not in fx.settings["catalog"]:
                raise CommandError("bad_request", "Efecto no implementado")
            fx.assign_effect(slot, effect)
        elif operation in ("amount", "bypass"):
            name = self._deck(payload).name
            if operation == "amount":
                fx.set_amount(name, _number(payload["value"], 0, 1))
            else:
                fx.set_bypass(name, self._boolean(payload["enabled"]))
        elif operation == "button":
            slot = self._slot(payload["slot"], len(fx.assignments))
            pressed = self._boolean(payload["pressed"])
            token = None if pressed else self._text(payload.get("gesture_id"))
            if pressed and "gesture_id" in payload:
                raise CommandError("bad_request", "El press crea su propio token")
            result["gesture_id"] = fx.button(slot, pressed, self.owner, token)
        else:
            fx.all_off()
        return "accepted", result

    def _performance(self, payload):
        service = self._deck(payload)
        performance = service.performance
        operation = self._text(payload.get("operation"))
        fields = {
            "bank": (("bank",), ()),
            "modes": ((), ("vinyl", "slip")),
            "pad_press": (("slot", "bank"), ("clear", "generation", "track_id")),
            "pad_release": (("slot", "gesture_id"), ()),
            "jog_begin": (("generation", "track_id"), ("platter", "gesture_id")),
            "jog_move": (("generation", "track_id", "turns", "gesture_id"), ()),
            "jog_release": (("gesture_id",), ()),
            "loop": (("generation", "track_id", "command"), ("delta",)),
            "load_sample": (("slot", "path"), ()),
            "clear_sample": (("slot",), ()),
            "stop_sampler": ((), ()),
        }
        if operation not in fields:
            raise CommandError("bad_request", "Operación de performance no válida")
        required, optional = fields[operation]
        _fields(payload, ("deck", "operation", *required), optional)
        result = {"deck": service.name}
        if "slot" in payload:
            self._slot(payload["slot"], len(service.deck.hotcues))
        if operation in ("bank", "pad_press"):
            bank = self._text(payload["bank"])
            if bank not in performance.settings["banks"]:
                raise CommandError("bad_request", "Banco no implementado")
        if operation == "bank":
            performance.set_bank(bank)
        elif operation == "modes":
            values = {
                key: self._boolean(payload[key])
                for key in ("vinyl", "slip")
                if key in payload
            }
            if not values:
                raise CommandError("bad_request", "Falta el modo a cambiar")
            performance.set_modes(**values)
        elif operation == "pad_press":
            if bank != performance.bank:
                raise CommandError("bad_request", "El banco del pad ha cambiado")
            if bank != "sampler" or "generation" in payload or "track_id" in payload:
                self._track(payload)
            clear = self._boolean(payload.get("clear", False))
            result.update(
                performance.pad_press(payload["slot"], self.owner, clear=clear)
            )
        elif operation == "pad_release":
            performance.pad_release(
                payload["slot"], self.owner, self._text(payload["gesture_id"])
            )
        elif operation == "jog_begin":
            self._track(payload)
            gesture_id = payload.get("gesture_id")
            if gesture_id is not None:
                gesture_id = self._text(gesture_id)
            result["gesture_id"] = performance.jog_begin(
                self.owner, self._boolean(payload.get("platter", True)), gesture_id
            )
        elif operation == "jog_move":
            self._track(payload)
            turns = payload["turns"]
            if type(turns) not in (int, float) or not math.isfinite(turns):
                raise CommandError("bad_request", "Movimiento no finito")
            performance.jog_move(self.owner, turns, self._text(payload["gesture_id"]))
        elif operation == "jog_release":
            performance.jog_release(self.owner, self._text(payload["gesture_id"]))
        elif operation == "loop":
            command = self._text(payload["command"])
            if (
                command not in ("in", "out", "exit", "toggle", "step")
                or (command == "step" and type(payload.get("delta")) is not int)
                or (command != "step" and "delta" in payload)
            ):
                raise CommandError("bad_request", "Operación de loop inválida")
            self._track(payload)
            result["available"] = performance.loop(command, payload.get("delta"))
        elif operation == "load_sample":
            path = self._text(payload["path"])
            if not Path(path).is_absolute():
                raise CommandError("bad_request", "Se requiere una ruta absoluta")
            result["sample_generation"] = performance.load_sample(payload["slot"], path)
        elif operation == "clear_sample":
            performance.clear_sample(payload["slot"])
        else:
            performance.stop_sampler()
        return "accepted", result

    def _library(self, action, payload):
        library = self.backend.library
        try:
            if action == "library_query":
                _fields(payload, (), ("scope", "text", "offset", "limit", "revision"))
                return "result", library.query(
                    **{key: value for key, value in payload.items() if key != "action"}
                )
            operation = self._text(payload.get("operation"))
            definitions = {
                "add_files": (("paths",), ()),
                "import_folder": (("path",), ()),
                "browse_folder": (("path",), ("recursive",)),
                "analyze": (("scope",), ()),
                "pause": (("paused",), ()),
                "cancel": ((), ()),
                "mix_add": (("paths", "mix_revision"), ("destination",)),
                "mix_move": (("ids", "destination", "mix_revision"), ()),
                "mix_remove": (("ids", "mix_revision"), ()),
            }
            if operation not in definitions:
                raise CommandError("bad_request", "Operación de biblioteca inválida")
            required, optional = definitions[operation]
            _fields(payload, ("operation", *required), optional)
            maximum = get_config()["library"]["scan_batch_size"]
            for key in ("paths", "ids"):
                if key in payload:
                    values = payload[key]
                    if (
                        not isinstance(values, list)
                        or not 0 < len(values) <= maximum
                        or any(
                            not isinstance(value, str) or not value for value in values
                        )
                    ):
                        raise CommandError("bad_request", "Lote de biblioteca inválido")
            for path in payload.get("paths", []) + (
                [payload["path"]] if "path" in payload else []
            ):
                if (
                    not isinstance(path, str)
                    or not path
                    or not Path(path).is_absolute()
                ):
                    raise CommandError("bad_request", "Se requiere una ruta absoluta")
            if "mix_revision" in payload and type(payload["mix_revision"]) is not int:
                raise CommandError("bad_request", "Revisión MIX inválida")
            result = {}
            if operation == "add_files":
                library.add_files(payload["paths"])
            elif operation == "import_folder":
                library.import_folder(payload["path"])
            elif operation == "browse_folder":
                result["folder_generation"] = library.browse_folder(
                    payload["path"], self._boolean(payload.get("recursive", False))
                )
            elif operation == "analyze":
                result["analysis_generation"] = library.begin_analysis(
                    self._text(payload["scope"])
                )
            elif operation == "pause":
                library.pause_analysis(self._boolean(payload["paused"]))
            elif operation == "cancel":
                library.cancel_analysis()
            elif operation == "mix_add":
                library.mix_add(
                    payload["paths"],
                    payload.get("destination"),
                    revision=payload["mix_revision"],
                )
            elif operation == "mix_move":
                library.mix_move(
                    payload["ids"],
                    payload["destination"],
                    revision=payload["mix_revision"],
                )
            else:
                library.mix_remove(payload["ids"], revision=payload["mix_revision"])
            result.update(revision=library.revision, mix_revision=library.mix_revision)
            return "accepted", result
        except LibraryConflict as exc:
            raise CommandError("stale_revision", str(exc)) from exc
        except BufferError as exc:
            raise CommandError("busy", str(exc)) from exc
        except ValueError as exc:
            if isinstance(exc, CommandError):
                raise
            raise CommandError("bad_request", str(exc)) from exc

    def _navigation(self, payload):
        navigation = self.backend.navigation
        operation = self._text(payload.get("operation"))
        fields = {
            "publish": ("collection", "mix", "active"),
            "select": ("scope", "key"),
            "browse": ("delta",),
            "load": ("deck",),
        }
        if operation not in fields:
            raise CommandError("bad_request", "Operación de navegación inválida")
        _fields(payload, ("operation", *fields[operation]))
        try:
            if operation == "publish":
                navigation.publish(
                    self.owner, payload["collection"], payload["mix"], payload["active"]
                )
            elif operation == "select":
                navigation.select(self.owner, payload["scope"], payload["key"])
            elif operation == "browse":
                navigation.browse(payload["delta"])
            else:
                return "accepted", {
                    "load": navigation.load_selected(self._deck(payload).name)
                }
        except ValueError as exc:
            raise CommandError("bad_request", str(exc)) from exc
        return "accepted", {"revision": navigation.revision}

    @property
    def cached_requests(self) -> int:
        return len(self._history)

    def _reply(self, request: dict, kind: str, payload: dict) -> dict:
        return {
            "version": PROTOCOL_VERSION,
            "session_id": self.session_id,
            "request_id": request["request_id"],
            "kind": kind,
            "payload": payload,
        }

    def _error(self, request: dict, code: str, message: str) -> dict:
        payload = {"code": code, "message": message}
        for field in ("deck", "path", "generation", "track_id"):
            if field in request["payload"]:
                payload[field] = request["payload"][field]
        return self._reply(request, "error", payload)

    @coordinated(allow_closed=True)
    def handle(self, request: dict) -> dict:
        encode_message(request)  # Valida también el límite total de bytes.
        if request["session_id"] != self.session_id:
            return self._error(request, "wrong_session", "Sesión incompatible")
        fingerprint = hashlib.sha256(
            json.dumps(
                request, sort_keys=True, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
        ).digest()
        request_id = request["request_id"]
        previous = self._history.get(request_id)
        if previous is not None:
            if previous[0] != fingerprint:
                return self._error(
                    request, "request_id_conflict", "ID reutilizado para otra orden"
                )
            return copy.deepcopy(previous[1])
        try:
            if request["kind"] != "command":
                raise CommandError("bad_request", "Se requiere una orden")
            payload = request["payload"]
            action = payload.get("action")
            if not isinstance(action, str) or action not in _COMMANDS:
                raise CommandError("unsupported_action", "Orden no implementada")
            if not self._hello and action != "hello":
                raise CommandError("handshake_required", "La sesión necesita hello")
            if self.backend.closed and action not in ("hello", "get_state"):
                raise CommandError("backend_closed", "Backend cerrado")
            kind, result = self._execute(action, payload)
            reply = self._reply(request, kind, result)
            while True:
                try:
                    encode_message(reply)
                    break
                except ProtocolError:
                    if action != "library_query" or len(result.get("rows", ())) <= 1:
                        raise CommandError(
                            "response_too_large",
                            "La respuesta excede el límite de trama",
                        ) from None
                    result["rows"].pop()
                    result["next_offset"] = result["offset"] + len(result["rows"])
        except CommandError as exc:
            reply = self._error(request, exc.code, str(exc))
        except Exception as exc:
            logger.exception(
                "Error de contrato: petición=%s payload=%s",
                request_id,
                request["payload"],
            )
            reply = self._error(request, "backend_error", str(exc))
        self._history[request_id] = (fingerprint, copy.deepcopy(reply))
        while len(self._history) > self.backend.settings["request_history_size"]:
            self._history.popitem(last=False)
        return reply

    def _deck(self, payload: dict):
        name = payload.get("deck")
        if not isinstance(name, str) or name not in self.backend.decks:
            raise CommandError("bad_request", "Deck no válido")
        return self.backend.decks[name]

    def _track(self, payload: dict):
        service = self._deck(payload)
        current = service.snapshot()
        if (
            current["track_id"] is None
            or payload.get("track_id") != current["track_id"]
            or type(payload.get("generation")) is not int
            or payload["generation"] != current["generation"]
        ):
            raise CommandError("stale_track", "La orden pertenece a otra carga")
        return service

    def _execute(self, action: str, payload: dict) -> tuple[str, dict]:
        settings = get_config()
        if action == "hello":
            _fields(payload, ())
            self._hello = True
            return "result", {
                "name": APP_NAME,
                "app_version": APP_VERSION,
                "host_mode": getattr(self.backend, "host_mode", "embedded"),
                "independent_midi_actions": sorted(
                    self.backend.controller_router.actions
                ),
                "commands": sorted(_COMMANDS),
                "applied_ack": False,
                "protocol_limits": dict(self.backend.settings["protocol"]),
                "request_history_size": self.backend.settings["request_history_size"],
                "library_limits": {
                    "page_size": settings["library"]["query_page_size"],
                    "batch_size": settings["library"]["scan_batch_size"],
                },
                "control_ranges": {
                    "gain": [0, 1],
                    "low": [0, 1],
                    "mid": [0, 1],
                    "high": [0, 1],
                    "volume": [0, settings["deck"]["volume_max"]],
                    "pitch": [
                        settings["deck"]["pitch_min"],
                        settings["deck"]["pitch_max"],
                    ],
                },
            }
        if action == "fx":
            return self._fx(payload)
        if action == "performance":
            return self._performance(payload)
        if action in ("library", "library_query"):
            return self._library(action, payload)
        if action == "navigation":
            return self._navigation(payload)
        if action == "get_state":
            _fields(payload, ())
            return "result", self.backend.snapshot()
        if action == "load_track":
            _fields(payload, ("deck", "path"))
            service = self._deck(payload)
            path = payload["path"]
            if not isinstance(path, str) or not path or not Path(path).is_absolute():
                raise CommandError("bad_request", "Se requiere una ruta absoluta")
            return "accepted", {"deck": service.name, "generation": service.load(path)}
        if action == "transport":
            _fields(
                payload, ("deck", "operation", "generation", "track_id"), ("seconds",)
            )
            service = self._track(payload)
            operation = payload["operation"]
            if operation == "seek":
                seconds = _number(
                    payload.get("seconds"),
                    0,
                    service.deck.get_duration_frames() / service.deck.sample_rate,
                )
                service.deck.seek(round(seconds * service.deck.sample_rate))
            elif "seconds" in payload:
                raise CommandError("bad_request", "Segundos solo es válido para seek")
            elif operation == "cue":
                service.cue()
            elif operation == "play_pause":
                service.play_pause()
            elif operation in ("play", "pause", "stop"):
                getattr(service.deck, operation)()
            else:
                raise CommandError("bad_request", "Transporte no válido")
            return "accepted", {
                "deck": service.name,
                "generation": service.active_generation,
                "track_id": service.track_id,
            }
        if action == "set_control":
            _fields(payload, ("deck", "control", "value"))
            service = self._deck(payload)
            control = payload["control"]
            if control in ("gain", "low", "mid", "high"):
                value = _number(payload["value"], 0, 1)
                service.set_gain(value) if control == "gain" else service.set_eq(
                    control, value
                )
            elif control == "volume":
                service.set_volume(
                    _number(payload["value"], 0, settings["deck"]["volume_max"])
                )
            elif control == "pitch":
                service.set_pitch(
                    _number(
                        payload["value"],
                        settings["deck"]["pitch_min"],
                        settings["deck"]["pitch_max"],
                    )
                )
            else:
                raise CommandError("bad_request", "Control no implementado")
            notify = getattr(self.backend.engine, "notify_controls", None)
            if notify is not None:
                notify()
            return "accepted", {"deck": service.name, "control": control}
        if action == "mixer":
            control = payload.get("control")
            if control == "crossfade":
                _fields(payload, ("control", "value"))
                value = _number(payload["value"], 0, 1)
                self.backend.engine.mixer.set_crossfade(value)
                notify = getattr(self.backend.engine, "notify_controls", None)
                if notify is not None:
                    notify()
                return "accepted", {"control": control, "value": value}
            if control == "eq_mode":
                _fields(payload, ("control", "deck", "value"))
                service = self._deck(payload)
                mode = self._text(payload["value"])
                if mode not in self.backend.settings["effects"]["eq_modes"]:
                    raise CommandError("bad_request", "Modo EQ no implementado")
                service.set_eq_mode(mode)
                return "accepted", {"deck": service.name, "control": control, "value": mode}
            raise CommandError("bad_request", "Control de mezcla no implementado")
        if action == "sync":
            _fields(payload, ("deck",))
            service = self._deck(payload)
            self.backend.engine.request_sync(service.name)
            return "accepted", {"deck": service.name}
        _fields(payload, ("deck", "generation", "track_id"), ("max_points",))
        service = self._track(payload)
        maximum = settings["deck"]["waveform_points"]
        points = payload.get("max_points", maximum)
        if type(points) is not int or not 0 < points <= maximum:
            raise CommandError("bad_request", "Resolución de onda fuera de límite")
        return "result", {
            "track_id": service.track_id,
            "generation": service.active_generation,
            "duration_seconds": service.deck.get_duration_frames()
            / service.deck.sample_rate,
            "values": service.waveform(points).tolist(),
        }
