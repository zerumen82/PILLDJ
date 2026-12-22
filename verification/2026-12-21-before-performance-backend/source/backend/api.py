"""Despacho del contrato JSON en el coordinador local."""

import copy
import hashlib
import json
import logging
import math
from collections import OrderedDict
from pathlib import Path

from protocol.framing import PROTOCOL_VERSION, encode_message
from utils.config import get_config
from utils.identity import APP_NAME, APP_VERSION

from .coordinator import coordinated
from .service import BackendService

logger = logging.getLogger(__name__)
_COMMANDS = frozenset(
    ("hello", "get_state", "load_track", "transport", "set_control", "get_waveform")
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
            encode_message(reply)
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
