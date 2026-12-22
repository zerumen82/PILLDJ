"""Propietario único del control; colas y esperas solo fuera del callback DSP."""

import logging
import math
import threading
import time
from concurrent.futures import Future, TimeoutError
from functools import wraps
from queue import Empty, Full, Queue
from typing import Callable

from utils.config import get_config

logger = logging.getLogger(__name__)


class CoordinatorClosed(RuntimeError):
    """El coordinador ya no admite órdenes."""


class CoordinatorFull(BufferError):
    """La orden no se ha encolado; no debe reenviarse por una ruta alternativa."""


class Coordinator:
    def __init__(
        self,
        tick: Callable[[], None] | None = None,
        *,
        queue_size=None,
        call_timeout_seconds=None,
        poll_seconds=None,
        close_timeout_seconds=None,
    ):
        settings = get_config()["backend"]["coordinator"]
        self.queue_size = settings["queue_size"] if queue_size is None else queue_size
        self.call_timeout_seconds = (
            settings["call_timeout_seconds"]
            if call_timeout_seconds is None
            else call_timeout_seconds
        )
        self.poll_seconds = (
            settings["poll_seconds"] if poll_seconds is None else poll_seconds
        )
        self.close_timeout_seconds = (
            settings["close_timeout_seconds"]
            if close_timeout_seconds is None
            else close_timeout_seconds
        )
        if (
            type(self.queue_size) is not int
            or self.queue_size <= 0
            or any(
                type(value) not in (int, float)
                or not math.isfinite(value)
                or value <= 0
                for value in (
                    self.call_timeout_seconds,
                    self.poll_seconds,
                    self.close_timeout_seconds,
                )
            )
        ):
            raise ValueError("Límites del coordinador inválidos")
        self._queue = Queue(maxsize=self.queue_size)
        self._lock = threading.Lock()
        self._ready, self._ended = threading.Event(), threading.Event()
        self._closing = False
        self._finalizer = None
        self._close_error = None
        self.tick_error = None
        self.queue_rejected = 0
        self.thread_id = None
        self._tick = tick
        self._thread = threading.Thread(
            target=self._run, name="pilldj-control", daemon=True
        )
        self._thread.start()
        if not self._ready.wait(self.close_timeout_seconds):
            raise RuntimeError("No arrancó el coordinador")

    @property
    def is_owner(self) -> bool:
        return threading.get_ident() == self.thread_id

    @property
    def is_alive(self) -> bool:
        return self._thread.is_alive()

    @property
    def closed(self) -> bool:
        return self._ended.is_set()

    def submit(self, function, *args, **kwargs) -> Future:
        future = Future()
        with self._lock:
            if self._closing:
                raise CoordinatorClosed("Coordinador cerrándose")
            try:
                self._queue.put_nowait((future, function, args, kwargs))
            except Full as exc:
                self.queue_rejected += 1
                raise CoordinatorFull("Cola de control llena") from exc
        return future

    def call(self, function, *args, **kwargs):
        if self.is_owner:
            return function(*args, **kwargs)
        future = self.submit(function, *args, **kwargs)
        try:
            return future.result(timeout=self.call_timeout_seconds)
        except TimeoutError:
            # Si ya empezó, no se puede afirmar que la orden quedó anulada.
            future.cancel()
            raise

    def _run(self) -> None:
        self.thread_id = threading.get_ident()
        self._ready.set()
        next_tick = time.perf_counter()
        try:
            while not self._closing:
                try:
                    future, function, args, kwargs = self._queue.get(
                        timeout=self.poll_seconds
                    )
                except Empty:
                    pass
                else:
                    if future.set_running_or_notify_cancel():
                        try:
                            result = function(*args, **kwargs)
                        except BaseException as exc:
                            future.set_exception(exc)
                        else:
                            future.set_result(result)
                now = time.perf_counter()
                if self._tick is not None and not self._closing and now >= next_tick:
                    try:
                        self._tick()
                    except Exception as exc:
                        self.tick_error = str(exc)
                        logger.exception("Error del coordinador de control")
                    next_tick = now + self.poll_seconds
        finally:
            while True:
                try:
                    future, _, _, _ = self._queue.get_nowait()
                except Empty:
                    break
                if not future.done():
                    future.set_exception(CoordinatorClosed("Orden pendiente al cerrar"))
            try:
                if self._finalizer is not None:
                    self._finalizer()
            except BaseException as exc:
                self._close_error = exc
            finally:
                self._ended.set()

    def close(self, finalizer: Callable[[], None] | None = None) -> None:
        with self._lock:
            if not self._closing:
                self._finalizer = finalizer
                self._closing = True
        if self.is_owner:
            return
        self._thread.join(timeout=self.close_timeout_seconds)
        if self._thread.is_alive():
            raise TimeoutError("El coordinador sigue cerrándose")
        if self._close_error is not None:
            raise self._close_error


def coordinated(function=None, *, allow_closed: bool = False):
    def decorate(method):
        @wraps(method)
        def invoke(self, *args, **kwargs):
            coordinator = getattr(self, "coordinator", None)
            if coordinator is None or coordinator.is_owner:
                return method(self, *args, **kwargs)
            if allow_closed and coordinator.closed:
                return method(self, *args, **kwargs)
            return coordinator.call(method, self, *args, **kwargs)

        return invoke

    return decorate(function) if function is not None else decorate
