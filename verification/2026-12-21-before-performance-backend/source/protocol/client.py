"""Cliente JSON síncrono sin Qt/audio; una petición activa por conexión."""

import time
from uuid import uuid4

from utils.config import get_config

from .framing import (
    PROTOCOL_VERSION,
    FrameDecoder,
    ProtocolError,
    ProtocolLimits,
    encode_message,
)
from .windows_pipe import connect, default_endpoint


class BackendClient:
    def __init__(self, endpoint=None, *, session_id=None, timeout=None):
        self.timeout = (
            timeout
            if timeout is not None
            else get_config()["backend"]["ipc"]["request_timeout_seconds"]
        )
        self.session_id = session_id or uuid4().hex
        self.limits = ProtocolLimits.from_config()
        self.decoder = FrameDecoder(self.limits)
        self.connection = connect(endpoint or default_endpoint(), self.timeout)
        try:
            self.server_pid = self.connection.peer_pid()
        except BaseException:
            self.connection.close()
            raise

    def request(self, action, *, request_id=None, **values):
        request = {
            "version": PROTOCOL_VERSION,
            "session_id": self.session_id,
            "request_id": request_id or uuid4().hex,
            "kind": "command",
            "payload": {"action": action, **values},
        }
        frame = encode_message(request, self.limits)
        deadline = time.perf_counter() + self.timeout
        try:
            self.connection.write(frame, self.timeout)
            while True:
                remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    raise TimeoutError(
                        "Respuesta IPC agotada; estado de ejecución desconocido"
                    )
                messages = self.decoder.feed(
                    self.connection.read(self.limits.read_chunk_bytes, remaining)
                )
                if messages:
                    if len(messages) != 1:
                        raise ProtocolError("Respuesta múltiple inesperada")
                    reply = messages[0]
                    if (
                        reply["session_id"] != self.session_id
                        or reply["request_id"] != request["request_id"]
                    ):
                        raise ProtocolError("Respuesta de otra sesión/petición")
                    if reply["kind"] not in ("result", "accepted", "error"):
                        raise ProtocolError("Respuesta de clase inesperada")
                    return reply
        except BaseException:
            self.close()
            raise

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
