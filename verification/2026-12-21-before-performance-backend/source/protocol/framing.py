"""Tramas length-prefixed UTF-8/JSON para clientes de cualquier lenguaje."""

import json
import math
import re
import struct
from dataclasses import dataclass, field
from typing import Any

from utils.config import get_config

PROTOCOL_VERSION = 1
_HEADER = struct.Struct("<I")
_FIELDS = frozenset(("version", "session_id", "request_id", "kind", "payload"))
_KINDS = frozenset(("command", "result", "event", "error", "accepted", "applied"))
_IDENTIFIER = re.compile(r"[A-Za-z0-9._:-]+", re.ASCII)


class ProtocolError(ValueError):
    """Mensaje o flujo inválido: debe cerrarse la conexión afectada."""


@dataclass(frozen=True)
class ProtocolLimits:
    max_message_bytes: int = field(
        default_factory=lambda: get_config()["backend"]["protocol"]["max_message_bytes"]
    )
    read_chunk_bytes: int = field(
        default_factory=lambda: get_config()["backend"]["protocol"]["read_chunk_bytes"]
    )
    max_depth: int = field(
        default_factory=lambda: get_config()["backend"]["protocol"]["max_depth"]
    )
    identifier_characters: int = field(
        default_factory=lambda: get_config()["backend"]["protocol"][
            "identifier_characters"
        ]
    )

    def __post_init__(self) -> None:
        if (
            any(type(value) is not int or value <= 0 for value in vars(self).values())
            or self.read_chunk_bytes < _HEADER.size
            or self.max_message_bytes >= 2**32
        ):
            raise ValueError("Límites de protocolo inválidos")

    @classmethod
    def from_config(cls) -> "ProtocolLimits":
        return cls(**get_config()["backend"]["protocol"])


def _validate_tree(value: Any, limits: ProtocolLimits) -> None:
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if depth > limits.max_depth:
            raise ProtocolError("Mensaje demasiado anidado")
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise ProtocolError("Las claves JSON deben ser texto")
                key.encode("utf-8", errors="strict")
                pending.append((child, depth + 1))
        elif isinstance(item, list):
            pending.extend((child, depth + 1) for child in item)
        elif isinstance(item, str):
            item.encode("utf-8", errors="strict")
        elif type(item) is float:
            if not math.isfinite(item):
                raise ProtocolError("Número no finito")
        elif item is not None and type(item) not in (int, bool):
            raise ProtocolError("Tipo de dato no admitido por JSON")


def validate_message(message: Any, limits: ProtocolLimits | None = None) -> dict:
    limits = limits if limits is not None else ProtocolLimits.from_config()
    try:
        if not isinstance(message, dict) or set(message) != _FIELDS:
            raise ProtocolError("Campos de envoltura inválidos")
        if (
            type(message["version"]) is not int
            or message["version"] != PROTOCOL_VERSION
        ):
            raise ProtocolError("Versión de protocolo incompatible")
        for field in ("session_id", "request_id"):
            value = message[field]
            if (
                not isinstance(value, str)
                or not 0 < len(value) <= limits.identifier_characters
                or _IDENTIFIER.fullmatch(value) is None
            ):
                raise ProtocolError("Identificador inválido: " + field)
        if not isinstance(message["kind"], str) or message["kind"] not in _KINDS:
            raise ProtocolError("Clase de mensaje inválida")
        if not isinstance(message["payload"], dict):
            raise ProtocolError("El payload debe ser un objeto JSON")
        _validate_tree(message, limits)
    except UnicodeError as exc:
        raise ProtocolError("Texto Unicode inválido") from exc
    return message


def encode_message(message: dict, limits: ProtocolLimits | None = None) -> bytes:
    limits = limits if limits is not None else ProtocolLimits.from_config()
    validate_message(message, limits)
    try:
        body = json.dumps(
            message, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode("utf-8")
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ProtocolError("No se pudo codificar el mensaje") from exc
    if not 0 < len(body) <= limits.max_message_bytes:
        raise ProtocolError("Tamaño de mensaje fuera de límite")
    return _HEADER.pack(len(body)) + body


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError("Clave JSON duplicada")
        result[key] = value
    return result


def _nonfinite(value: str) -> None:
    raise ProtocolError("Constante JSON no válida: " + value)


class FrameDecoder:
    """Un decoder por conexión; memoria acotada y fallo terminal sin resincronizar."""

    def __init__(self, limits: ProtocolLimits | None = None):
        self.limits = limits if limits is not None else ProtocolLimits.from_config()
        self._header = bytearray()
        self._body = bytearray()
        self._length: int | None = None
        self._failed = False

    @property
    def buffered_bytes(self) -> int:
        return len(self._header) + len(self._body)

    def _abort(self) -> None:
        self._failed = True
        self._header.clear()
        self._body.clear()
        self._length = None

    def feed(self, chunk: bytes | bytearray | memoryview) -> list[dict]:
        if self._failed:
            raise ProtocolError("Decoder cerrado por un error anterior")
        if not isinstance(chunk, (bytes, bytearray, memoryview)):
            raise TypeError("Se requieren bytes")
        data = memoryview(chunk).cast("B")
        messages = []
        offset = 0
        try:
            if len(data) > self.limits.read_chunk_bytes:
                raise ProtocolError("Fragmento de lectura fuera de límite")
            while offset < len(data):
                if self._length is None:
                    amount = min(_HEADER.size - len(self._header), len(data) - offset)
                    self._header.extend(data[offset : offset + amount])
                    offset += amount
                    if len(self._header) != _HEADER.size:
                        break
                    self._length = _HEADER.unpack(self._header)[0]
                    self._header.clear()
                    if not 0 < self._length <= self.limits.max_message_bytes:
                        raise ProtocolError("Longitud de trama fuera de límite")
                amount = min(self._length - len(self._body), len(data) - offset)
                self._body.extend(data[offset : offset + amount])
                offset += amount
                if len(self._body) == self._length:
                    try:
                        message = json.loads(
                            self._body.decode("utf-8"),
                            object_pairs_hook=_unique_pairs,
                            parse_constant=_nonfinite,
                        )
                    except (ValueError, UnicodeError, RecursionError) as exc:
                        raise ProtocolError("JSON/UTF-8 inválido") from exc
                    messages.append(validate_message(message, self.limits))
                    self._body.clear()
                    self._length = None
        except ProtocolError:
            self._abort()
            raise
        return messages

    def finish(self) -> None:
        if self._failed:
            raise ProtocolError("Decoder cerrado por un error anterior")
        if self._header or self._length is not None:
            self._abort()
            raise ProtocolError("Conexión cerrada con una trama incompleta")
