import logging
import threading
from typing import Any, Callable, Dict, Optional

import hid

from utils.config import get_config

logger = logging.getLogger(__name__)


class HidHandler:
    def __init__(
        self, vid: int, pid: int, callback: Callable[[str, Dict[str, Any]], None]
    ):
        self.vid = vid
        self.pid = pid
        self.callback = callback
        self._device = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._settings = get_config()["controllers"]

    def open(self) -> bool:
        try:
            self._device = hid.device()
            self._device.open(self.vid, self.pid)
            self._device.set_nonblocking(True)
            return True
        except Exception as e:
            logger.warning(
                "HID no disponible: vid=%04x pid=%04x: %s", self.vid, self.pid, e
            )
            if self._device is not None:
                self._device.close()
                self._device = None
            return False

    def read_loop(self):
        while not self._stop_event.is_set() and self._device is not None:
            try:
                data = self._device.read(self._settings["report_bytes"])
                if data and self.callback is not None:
                    action: Dict[str, Any] = {
                        "type": "hid",
                        "bytes": list(data),
                    }
                    self.callback(f"hid:{self.vid:04x}:{self.pid:04x}", action)
            except Exception:
                if not self._stop_event.is_set():
                    logger.exception("Error HID: vid=%04x pid=%04x", self.vid, self.pid)
                break
            self._stop_event.wait(self._settings["poll_seconds"])

    def start(self) -> None:
        if self._device is None and not self.open():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self.read_loop, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=self._settings["join_seconds"])
            self._thread = None
        if self._device is not None:
            try:
                self._device.close()
            except Exception:
                logger.exception(
                    "Error al cerrar HID: vid=%04x pid=%04x", self.vid, self.pid
                )
            self._device = None
