"""Captura MIDI incremental en worker: no reescribir todo el historial."""

import json
import threading
import time
from pathlib import Path
from queue import SimpleQueue


class MidiCapture:
    def __init__(self, path: Path):
        self.path = path
        self._queue = SimpleQueue()
        self.started = time.monotonic()
        self.count = 0
        self.error = None
        self._closed = False
        self._thread = threading.Thread(
            target=self._write, daemon=True, name="midi-capture"
        )
        self._thread.start()

    def record(self, source, message) -> None:
        if not self._closed:
            self._queue.put(
                {
                    "seconds": time.monotonic() - self.started,
                    "source": source,
                    "bytes": message.bytes(),
                    "message": message.dict(),
                }
            )

    def _write(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", encoding="utf-8", buffering=1) as output:
                while True:
                    event = self._queue.get()
                    if event is None:
                        return
                    output.write(json.dumps(event, ensure_ascii=False) + "\n")
                    self.count += 1
        except Exception as exc:
            self.error = exc

    def close(self):
        if self._closed:
            return
        self._closed = True
        self._queue.put(None)
        self._thread.join()
        if self.error is not None:
            raise OSError(
                f"No se pudo guardar captura MIDI: {self.path}"
            ) from self.error
