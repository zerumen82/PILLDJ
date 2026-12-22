"""Descubrimiento y traducción de eventos mediante mappings JSON verificados."""

import json
import logging
import re
from pathlib import Path
from typing import Any, Callable

import mido

from utils.config import resource_path
from utils.identity import environment_value

from .hid_handler import HidHandler
from .midi_handler import MidiHandler

logger = logging.getLogger(__name__)


def parse_device_id(value: int | str) -> int:
    result = (
        int(value, 16 if value.lower().startswith("0x") else 10)
        if isinstance(value, str)
        else int(value)
    )
    if not 0 <= result <= 0xFFFF:
        raise ValueError(f"Identificador USB fuera de rango: {value}")
    return result


class ControllerManager:
    def __init__(self, callback: Callable[[str, dict[str, Any]], None]):
        self.callback = callback
        self.midi = MidiHandler(self._route)
        self.hid: list[HidHandler] = []
        self._mappings: dict[str, dict[str, Any]] = {}
        self._button_states: dict[tuple[str, str], bool] = {}
        self._continuous_parts = {}
        self._output_routes = []
        self._feedback_sent = {}
        self.last_error = None
        self._feedback_failed = set()
        self._load_mappings()

    def _mappings_dir(self) -> Path:
        return Path(
            environment_value("MAPPINGS_DIR", resource_path("controllers", "mappings"))
        )

    def _load_mappings(self) -> None:
        for path in self._mappings_dir().glob("*.json"):
            try:
                with path.open(encoding="utf-8") as source:
                    mapping = json.load(source)
                if not isinstance(mapping, dict):
                    raise ValueError("La raíz del mapping debe ser un objeto JSON")
                self._mappings[mapping.get("name", path.stem)] = mapping
                if not mapping.get("verified", False):
                    logger.info(
                        "Mapping pendiente de validar, no se activa: %s", path.name
                    )
            except (OSError, ValueError, TypeError):
                logger.exception("Mapping inválido: %s", path)

    def discover(self) -> None:
        self.discover_midi()
        self.discover_hid()

    def discover_midi(self) -> None:
        try:
            names = mido.get_input_names()
            for name in names:
                configured = any(
                    item.get("type") == "midi"
                    and self._matches_port(item, name)
                    and item.get("verified")
                    for item in self._mappings.values()
                )
                if configured:
                    self.midi.open(name)
                else:
                    logger.info("Puerto MIDI sin mapping verificado: %s", name)
            for mapping in self._mappings.values():
                if mapping.get("type") != "midi" or not mapping.get("verified"):
                    continue
                outputs = [
                    name
                    for name in mido.get_output_names()
                    if self._matches_port(
                        {"port_prefix": mapping.get("output_port_prefix")}, name
                    )
                ]
                if len(outputs) == 1 and self.midi.open_output(outputs[0]):
                    route = (outputs[0], mapping)
                    if route not in self._output_routes:
                        self._output_routes.append(route)
        except Exception:
            logger.exception("Error de descubrimiento MIDI")

    @staticmethod
    def _matches_port(mapping: dict, port: str) -> bool:
        if "port" in mapping:
            return mapping["port"] == port
        prefix = mapping.get("port_prefix")
        return bool(prefix and re.fullmatch(re.escape(prefix) + r"(?: \d+)?", port))

    def discover_hid(self) -> None:
        for mapping in self._mappings.values():
            if mapping.get("type") != "hid" or not mapping.get("verified", False):
                continue
            try:
                handler = HidHandler(
                    parse_device_id(mapping["vid"]),
                    parse_device_id(mapping["pid"]),
                    self._route,
                )
                if handler.open():
                    handler.start()
                    self.hid.append(handler)
            except (KeyError, TypeError, ValueError):
                logger.exception("Identificadores inválidos: %s", mapping.get("name"))

    def _route(self, source: str, action: dict[str, Any]) -> None:
        mapped = self._map_action(source, action)
        if mapped is not None:
            self.callback(source, mapped)

    def _map_action(self, source: str, event: dict[str, Any]) -> dict[str, Any] | None:
        for mapping in self._mappings.values():
            if not mapping.get("verified", False):
                continue
            if mapping.get("type") == "midi":
                if not source.startswith("midi:") or not self._matches_port(
                    mapping, source[5:]
                ):
                    continue
            elif mapping.get("type") == "hid":
                expected = f"hid:{parse_device_id(mapping['vid']):04x}:{parse_device_id(mapping['pid']):04x}"
                if source != expected:
                    continue
            else:
                continue
            for section in ("buttons", "faders", "encoders"):
                for name, control in mapping.get(section, {}).items():
                    if not control.get("verified", True):
                        continue
                    value = self._read_control(source, name, control, event)
                    if value is None:
                        continue
                    action = {"action": control["action"]}
                    action.update(control.get("args", {}))
                    if "deck" in control:
                        action["deck"] = control["deck"]
                    if section == "buttons" and control.get("edges") == "both":
                        pressed = bool(value)
                        key = (source, name)
                        if self._button_states.get(key, False) == pressed:
                            continue
                        self._button_states[key] = pressed
                        action["pressed"] = pressed
                    elif (
                        section == "encoders"
                        and control.get("encoding") == "twos_complement_7bit"
                    ):
                        delta = value if value < 64 else value - 128
                        if not delta:
                            continue
                        action["delta"] = delta
                    elif section != "buttons":
                        bounds = control.get("range")
                        if not bounds or len(bounds) != 2 or bounds[1] <= bounds[0]:
                            logger.error(
                                "Rango de control ausente o inválido: %s/%s",
                                source,
                                name,
                            )
                            continue
                        action["value"] = max(
                            0.0, min(1.0, (value - bounds[0]) / (bounds[1] - bounds[0]))
                        )
                        center = control.get("center")
                        if center is not None:
                            if abs(value - center) <= control.get("center_deadband", 0):
                                action["value"] = 0.5
                            elif value < center:
                                action["value"] = (
                                    0.5 * (value - bounds[0]) / (center - bounds[0])
                                )
                            else:
                                action["value"] = 0.5 + 0.5 * (value - center) / (
                                    bounds[1] - center
                                )
                    return action
        return None

    def _read_control(
        self, source: str, name: str, control: dict, event: dict
    ) -> int | None:
        if event.get("type") == "note":
            if control.get("type") not in ("note", "button") or control.get(
                "code"
            ) != event.get("note"):
                return None
            if "channel" in control and control["channel"] != event.get("channel"):
                return None
            if event.get("state") == "off" or not event.get("velocity", 0):
                return 0 if control.get("edges") == "both" else None
            return event["velocity"]
        if event.get("type") == "cc":
            if control.get("type") == "cc14":
                if control.get("channel") != event.get("channel"):
                    return None
                if event.get("cc") not in (control["code"], control["lsb"]):
                    return None
                parts = self._continuous_parts.setdefault((source, name), {})
                parts[event["cc"]] = event["value"]
                if event["cc"] != control["lsb"] or control["code"] not in parts:
                    return None
                return (parts[control["code"]] << 7) | parts[control["lsb"]]
            if control.get("type") not in ("cc", "axis") or control.get(
                "code"
            ) != event.get("cc"):
                return None
            if "channel" in control and control["channel"] != event.get("channel"):
                return None
            return event["value"]
        if event.get("type") == "hid":
            data = event.get("bytes", [])
            index = control.get("byte")
            if not isinstance(index, int) or not 0 <= index < len(data):
                return None
            value = data[index]
            if control.get("type") == "button":
                if "mask" not in control:
                    return None
                mask = parse_device_id(control["mask"])
                pressed = bool(value & mask)
                old = self._button_states.get((source, name), False)
                self._button_states[(source, name)] = pressed
                return int(pressed) if pressed and not old else None
            if control.get("type") == "axis":
                return value
        return None

    def shutdown(self) -> None:
        errors = []
        for port, mapping in self._output_routes:
            for control in mapping.get("feedback", {}).values():
                if control.get("verified", False):
                    try:
                        self.midi.send(
                            port,
                            mido.Message(
                                "note_on",
                                channel=control["channel"],
                                note=control["code"],
                                velocity=control["off"],
                            ),
                        )
                    except Exception as exc:
                        errors.append(exc)
                        logger.exception("Error apagando feedback: puerto=%s", port)
        try:
            self.midi.close()
        except Exception as exc:
            errors.append(exc)
        for handler in self.hid:
            try:
                handler.close()
            except Exception as exc:
                errors.append(exc)
                logger.exception("Error cerrando HID")
        self.hid.clear()
        self._output_routes.clear()
        self._feedback_sent.clear()
        self._feedback_failed.clear()
        if errors:
            raise RuntimeError("Errores cerrando controladoras") from errors[0]

    def update_feedback(self, state: dict) -> bool:
        successful = True
        for port, mapping in self._output_routes:
            for key, control in mapping.get("feedback", {}).items():
                if not control.get("verified", False):
                    continue
                value = control["on"] if state.get(key, False) else control["off"]
                if self._feedback_sent.get((port, key)) == value:
                    continue
                if self.midi.send(
                    port,
                    mido.Message(
                        "note_on",
                        channel=control["channel"],
                        note=control["code"],
                        velocity=value,
                    ),
                ):
                    self._feedback_sent[port, key] = value
                    self._feedback_failed.discard((port, key))
                else:
                    successful = False
                    message = f"Feedback MIDI no enviado: puerto={port} control={key}"
                    if (port, key) not in self._feedback_failed:
                        logger.error(message)
                        self._feedback_failed.add((port, key))
                    self.last_error = message
        return successful
