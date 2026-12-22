"""Propietario del I/O de controladoras: feedback y cierre independientes de Qt."""

import logging
import threading

from controllers.manager import ControllerManager
from utils.config import get_config

from .controller import ControllerBridge

logger = logging.getLogger(__name__)


class ControllerRuntime:
    def __init__(self, backend, *, manager=None):
        if backend.controller_runtime is not None:
            raise ValueError("El backend ya tiene un propietario MIDI")
        self.backend = backend
        self.settings = get_config()["controllers"]
        self.manager = manager
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._ended = threading.Event()
        self._thread = None
        self.thread_id = None
        self._last_error = None
        self._close_error = None
        self._cycles = 0
        self._status = dict(
            started=False,
            closed=False,
            thread_id=None,
            input_ports=[],
            output_ports=[],
            feedback_cycles=0,
            last_error=None,
        )
        backend.controller_runtime = self

    def status(self):
        # Snapshot nuevo por publicación; no consultar drivers ni esperar hilos.
        return {
            **self._status,
            "input_ports": list(self._status["input_ports"]),
            "output_ports": list(self._status["output_ports"]),
        }

    def start(self, *, discover=True):
        if (
            self._thread is not None
            or self._stop.is_set()
            or type(discover) is not bool
        ):
            raise RuntimeError("Runtime MIDI ya iniciado/cerrado o modo inválido")
        self._thread = threading.Thread(
            target=self._run, args=(discover,), name="pilldj-controller-io", daemon=True
        )
        self._thread.start()
        if not self._ready.wait(self.settings["startup_seconds"]):
            self._stop.set()
            raise TimeoutError("Controladoras todavía arrancando")
        if self._ended.is_set():
            raise RuntimeError(
                self._last_error or "El runtime MIDI terminó al arrancar"
            )

    def _publish(self, *, closed=False):
        manager = self.manager
        self._status = dict(
            started=True,
            closed=closed,
            thread_id=self.thread_id,
            input_ports=sorted(manager.midi._inputs) if manager else [],
            output_ports=sorted(manager.midi._outputs) if manager else [],
            feedback_cycles=self._cycles,
            last_error=self._last_error or (manager.last_error if manager else None),
        )

    def _run(self, discover):
        self.thread_id = threading.get_ident()
        try:
            bridge = ControllerBridge(self.backend)
            if self.manager is None:
                self.manager = ControllerManager(bridge)
            else:
                self.manager.callback = bridge
            if discover:
                self.manager.discover()
            self._publish()
            self._ready.set()
            while not self._stop.is_set():
                try:
                    self.manager.update_feedback(self.backend.feedback_snapshot())
                except Exception as exc:
                    if self._last_error != str(exc):
                        logger.exception("Error de feedback MIDI")
                    self._last_error = str(exc)
                self._cycles += 1
                if bridge.last_error:
                    self._last_error = bridge.last_error
                self._publish()
                self._stop.wait(self.settings["feedback_seconds"])
        except Exception as exc:
            self._last_error = str(exc)
            logger.exception("Error del runtime de controladoras")
        finally:
            try:
                if self.manager is not None:
                    self.manager.shutdown()
            except Exception as exc:
                self._last_error = str(exc)
                logger.exception("Error cerrando controladoras")
                self._close_error = exc
            self._publish(closed=True)
            self._ended.set()
            self._ready.set()

    def close(self):
        self._stop.set()
        if self._thread is None:
            self._status = {**self._status, "closed": True}
            return
        if threading.get_ident() == self.thread_id:
            return
        self._thread.join(self.settings["join_seconds"])
        if self._thread.is_alive():
            raise TimeoutError("I/O MIDI todavía cerrándose")
        if self._close_error is not None:
            raise RuntimeError(
                "Error cerrando MIDI: " + str(self._close_error)
            ) from self._close_error
