import logging
from typing import Any, Callable

import mido

logger = logging.getLogger(__name__)


class MidiHandler:
    def __init__(self, callback: Callable[[str, dict[str, Any]], None]):
        self.callback = callback
        self._inputs: dict[str, mido.ports.BaseInput] = {}
        self._outputs: dict[str, mido.ports.BaseOutput] = {}
        self.observer = None

    def open_output(self, port_name: str) -> bool:
        if port_name in self._outputs:
            return True
        try:
            self._outputs[port_name] = mido.open_output(port_name)
            return True
        except Exception:
            logger.exception("Error al abrir salida MIDI: %s", port_name)
            return False

    def send(self, port_name: str, message) -> bool:
        port = self._outputs.get(port_name)
        if port is None:
            return False
        try:
            port.send(message)
            return True
        except Exception:
            logger.exception("Error al enviar MIDI: %s", port_name)
            self._outputs.pop(port_name).close()
            return False

    def open(self, port_name: str) -> bool:
        if port_name in self._inputs:
            return True
        try:
            self._inputs[port_name] = mido.open_input(
                port_name, callback=lambda message: self._on_message(message, port_name)
            )
            logger.info("Puerto MIDI abierto: %s", port_name)
            return True
        except Exception:
            logger.exception("Error al abrir MIDI: %s", port_name)
            return False

    def _on_message(self, message, port_name: str) -> None:
        if self.observer is not None:
            self.observer(f"midi:{port_name}", message)
        if message.type in ("note_on", "note_off"):
            action = {
                "type": "note",
                "note": message.note,
                "velocity": message.velocity,
                "channel": message.channel,
            }
            if message.type == "note_off":
                action["state"] = "off"
        elif message.type == "control_change":
            action = {
                "type": "cc",
                "cc": message.control,
                "value": message.value,
                "channel": message.channel,
            }
        else:
            # Sysex/Automap requiere un protocolo verificado en hardware.
            return
        self.callback(f"midi:{port_name}", action)

    def close(self) -> None:
        errors = []
        for port in tuple(self._outputs.values()):
            try:
                port.close()
            except Exception as exc:
                errors.append(exc)
                logger.exception("Error al cerrar salida MIDI: %s", port.name)
        self._outputs.clear()
        for name, port in self._inputs.items():
            try:
                port.close()
            except Exception as exc:
                errors.append(exc)
                logger.exception("Error al cerrar MIDI: %s", name)
        self._inputs.clear()
        if errors:
            raise RuntimeError(
                "No se pudieron cerrar todos los puertos MIDI"
            ) from errors[0]
