"""Listener local con una conexión y sesiones/reintentos acotados, sin Qt."""

import logging
import threading
import time
from collections import OrderedDict
from uuid import uuid4

from protocol.framing import FrameDecoder, ProtocolError, ProtocolLimits, encode_message
from protocol.windows_pipe import PipeListener, default_endpoint
from utils.config import get_config

from .api import BackendAPI
from .coordinator import CoordinatorClosed, CoordinatorFull

logger = logging.getLogger(__name__)


class BackendServer:
    def __init__(self, backend=None, *, endpoint=None, listener=None):
        self.backend = backend
        self.settings = get_config()["backend"]["ipc"]
        self.limits = ProtocolLimits.from_config()
        # Reservar el endpoint antes de crear/abrir el motor también es posible.
        self.listener = (
            listener
            if listener is not None
            else PipeListener(
                endpoint or default_endpoint(),
                buffer_bytes=self.limits.read_chunk_bytes,
            )
        )
        self.endpoint = self.listener.endpoint
        self._stop = threading.Event()
        self._thread = None
        self._sessions = OrderedDict()
        self.last_error = None
        self.connections = 0
        self.requests = 0

    @property
    def is_alive(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.backend is None or self._thread is not None or self._stop.is_set():
            raise RuntimeError("Servidor sin backend o ya iniciado/cerrado")
        self._thread = threading.Thread(
            target=self._run, name="pilldj-ipc", daemon=True
        )
        self._thread.start()

    def _session(self, session_id):
        now = time.perf_counter()
        for key, (_, used) in list(self._sessions.items()):
            if now - used >= self.settings["session_ttl_seconds"]:
                del self._sessions[key]
        previous = self._sessions.pop(session_id, None)
        api = (
            previous[0]
            if previous is not None
            else BackendAPI(self.backend, session_id)
        )
        self._sessions[session_id] = (api, now)
        while len(self._sessions) > self.settings["max_sessions"]:
            self._sessions.popitem(last=False)
        return api

    def _handle(self, api, request):
        try:
            return api.handle(request)
        except (CoordinatorFull, CoordinatorClosed, TimeoutError) as exc:
            code = (
                "busy"
                if isinstance(exc, CoordinatorFull)
                else ("closing" if isinstance(exc, CoordinatorClosed) else "timeout")
            )
            return {
                **request,
                "kind": "error",
                "payload": {
                    "code": code,
                    "message": str(exc),
                    "completion_unknown": isinstance(exc, TimeoutError),
                },
            }

    def _serve_connection(self, owner):
        decoder = FrameDecoder(self.limits)
        session_id, api = None, None
        greeted = False
        began = last_message = time.perf_counter()
        while not self._stop.is_set():
            now = time.perf_counter()
            if (not greeted and now - began >= self.settings["handshake_seconds"]) or (
                now - last_message >= self.settings["idle_seconds"]
            ):
                return
            try:
                chunk = self.listener.read(
                    self.limits.read_chunk_bytes, self.settings["io_poll_seconds"]
                )
            except TimeoutError:
                continue
            except EOFError:
                decoder.finish()
                return
            for request in decoder.feed(chunk):
                if self._stop.is_set():
                    return
                if session_id is not None and request["session_id"] != session_id:
                    raise ProtocolError("Cambio de sesión dentro de una conexión")
                if session_id is None:
                    session_id = request["session_id"]
                    # Sesión de transporte vinculada, incluso antes de hello válido.
                    api = self._session(session_id)
                    api.owner = owner
                if not greeted and request["payload"].get("action") != "hello":
                    reply = {
                        **request,
                        "kind": "error",
                        "payload": {
                            "code": "handshake_required",
                            "message": "La conexión necesita hello",
                        },
                    }
                else:
                    reply = self._handle(api, request)
                    if (
                        request["payload"].get("action") == "hello"
                        and reply["kind"] == "result"
                    ):
                        greeted = True
                self.listener.write(
                    encode_message(reply, self.limits),
                    self.settings["request_timeout_seconds"],
                )
                self.requests += 1
                last_message = time.perf_counter()
                self._sessions[session_id] = (api, last_message)

    def _run(self):
        try:
            while not self._stop.is_set():
                try:
                    self.listener.accept(self.settings["io_poll_seconds"])
                except TimeoutError:
                    continue
                except EOFError:
                    # Cliente cerrado antes de ConnectNamedPipe (p. ej. durante
                    # apertura lenta del dispositivo). La instancia sigue siendo nuestra.
                    self.listener.disconnect()
                    continue
                if self._stop.is_set():
                    break
                self.connections += 1
                owner = "rpc:" + uuid4().hex
                try:
                    self._serve_connection(owner)
                except (ProtocolError, OSError, EOFError, TimeoutError) as exc:
                    if not self._stop.is_set():
                        self.last_error = str(exc)
                        logger.warning("Conexión IPC cerrada: %s", exc)
                finally:
                    self.listener.disconnect()
                    completed = self.backend.request_owner_release(owner)
                    # No admitir otra conexión hasta retirar sus gestos. Así el
                    # canal de lifecycle tiene a lo sumo una retirada pendiente.
                    if not completed.wait(self.settings["close_timeout_seconds"]):
                        if not self.backend.closed:
                            raise TimeoutError("Retirada de gestos IPC aún pendiente")
        except Exception as exc:
            self.last_error = str(exc)
            logger.exception("Error del listener local")
        finally:
            self.listener.close()

    def close(self):
        self._stop.set()
        if self._thread is None:
            self.listener.close()
            return
        self.listener.cancel()
        self._thread.join(self.settings["close_timeout_seconds"])
        if self._thread.is_alive():
            raise TimeoutError("El listener continúa cerrándose")
