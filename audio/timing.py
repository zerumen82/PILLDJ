"""Resolución temporal Windows acotada a la vida del motor, fuera del callback."""

import ctypes
import logging
import os

logger = logging.getLogger(__name__)


class WindowsTimerResolution:
    def __init__(self, milliseconds: int | None):
        self.requested = milliseconds
        self.active = None
        self._library = None

    def start(self) -> None:
        if os.name != "nt" or self.requested is None or self.active is not None:
            return
        library = ctypes.WinDLL("winmm")
        for name in ("timeBeginPeriod", "timeEndPeriod"):
            function = getattr(library, name)
            function.argtypes = [ctypes.c_uint]
            function.restype = ctypes.c_uint
        result = library.timeBeginPeriod(self.requested)
        if result == 0:
            self._library, self.active = library, self.requested
        else:
            logger.warning(
                "Windows rechazó resolución temporal %sms: %s", self.requested, result
            )

    def close(self) -> None:
        if self.active is not None:
            result = self._library.timeEndPeriod(self.active)
            if result:
                logger.warning(
                    "Windows no liberó resolución temporal %sms: %s",
                    self.active,
                    result,
                )
                return
            self.active = None
