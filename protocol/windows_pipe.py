"""Transporte Win32 de bytes, OVERLAPPED y DACL de la sesión de inicio local.

No usa pickle. Cancelar no libera buffers: se recoge siempre la finalización
antes de salir de cada operación. Cerrar requiere que el hilo I/O haya terminado.
"""

import ctypes as ct
import math
import os
import re
import time
from ctypes import wintypes as wt
from functools import lru_cache

from utils.identity import APP_NAME

_PREFIX = "\\\\.\\pipe\\"
_OVERLAPPED_FLAG = 0x40000000
_PENDING, _CONNECTED, _ABORTED = 997, 535, 995
_BROKEN = (109, 232, 233)


class _Overlapped(ct.Structure):
    _fields_ = [
        ("Internal", ct.c_size_t),
        ("InternalHigh", ct.c_size_t),
        ("Offset", wt.DWORD),
        ("OffsetHigh", wt.DWORD),
        ("hEvent", wt.HANDLE),
    ]


class _SecurityAttributes(ct.Structure):
    _fields_ = [
        ("nLength", wt.DWORD),
        ("lpSecurityDescriptor", wt.LPVOID),
        ("bInheritHandle", wt.BOOL),
    ]


class _SidAttributes(ct.Structure):
    _fields_ = [("Sid", wt.LPVOID), ("Attributes", wt.DWORD)]


class _TokenGroups(ct.Structure):
    _fields_ = [("GroupCount", wt.DWORD), ("Groups", _SidAttributes * 1)]


@lru_cache(maxsize=1)
def _api():
    if os.name != "nt":
        raise NotImplementedError("Las named pipes requieren Windows")
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    security = ct.WinDLL("advapi32", use_last_error=True)
    declarations = (
        (kernel, "GetCurrentProcess", [], wt.HANDLE),
        (kernel, "LocalFree", [wt.HANDLE], wt.HANDLE),
        (kernel, "CloseHandle", [wt.HANDLE], wt.BOOL),
        (kernel, "OpenEventW", [wt.DWORD, wt.BOOL, wt.LPCWSTR], wt.HANDLE),
        (kernel, "SetEvent", [wt.HANDLE], wt.BOOL),
        (kernel, "OpenProcess", [wt.DWORD, wt.BOOL, wt.DWORD], wt.HANDLE),
        (kernel, "CreateEventW", [wt.LPVOID, wt.BOOL, wt.BOOL, wt.LPCWSTR], wt.HANDLE),
        (kernel, "WaitForSingleObject", [wt.HANDLE, wt.DWORD], wt.DWORD),
        (
            kernel,
            "CreateNamedPipeW",
            [
                wt.LPCWSTR,
                wt.DWORD,
                wt.DWORD,
                wt.DWORD,
                wt.DWORD,
                wt.DWORD,
                wt.DWORD,
                wt.LPVOID,
            ],
            wt.HANDLE,
        ),
        (
            kernel,
            "CreateFileW",
            [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE],
            wt.HANDLE,
        ),
        (kernel, "WaitNamedPipeW", [wt.LPCWSTR, wt.DWORD], wt.BOOL),
        (kernel, "ConnectNamedPipe", [wt.HANDLE, wt.LPVOID], wt.BOOL),
        (kernel, "DisconnectNamedPipe", [wt.HANDLE], wt.BOOL),
        (
            kernel,
            "ReadFile",
            [wt.HANDLE, wt.LPVOID, wt.DWORD, wt.LPVOID, wt.LPVOID],
            wt.BOOL,
        ),
        (
            kernel,
            "WriteFile",
            [wt.HANDLE, wt.LPVOID, wt.DWORD, wt.LPVOID, wt.LPVOID],
            wt.BOOL,
        ),
        (
            kernel,
            "GetOverlappedResult",
            [wt.HANDLE, wt.LPVOID, wt.LPVOID, wt.BOOL],
            wt.BOOL,
        ),
        (kernel, "CancelIoEx", [wt.HANDLE, wt.LPVOID], wt.BOOL),
        (kernel, "GetNamedPipeClientProcessId", [wt.HANDLE, wt.LPVOID], wt.BOOL),
        (kernel, "GetNamedPipeServerProcessId", [wt.HANDLE, wt.LPVOID], wt.BOOL),
        (security, "OpenProcessToken", [wt.HANDLE, wt.DWORD, wt.LPVOID], wt.BOOL),
        (
            security,
            "GetTokenInformation",
            [wt.HANDLE, ct.c_int, wt.LPVOID, wt.DWORD, wt.LPVOID],
            wt.BOOL,
        ),
        (security, "ConvertSidToStringSidW", [wt.LPVOID, wt.LPVOID], wt.BOOL),
        (
            security,
            "ConvertStringSecurityDescriptorToSecurityDescriptorW",
            [wt.LPCWSTR, wt.DWORD, wt.LPVOID, wt.LPVOID],
            wt.BOOL,
        ),
        (
            security,
            "GetKernelObjectSecurity",
            [wt.HANDLE, wt.DWORD, wt.LPVOID, wt.DWORD, wt.LPVOID],
            wt.BOOL,
        ),
        (
            security,
            "ConvertSecurityDescriptorToStringSecurityDescriptorW",
            [wt.LPVOID, wt.DWORD, wt.DWORD, wt.LPVOID, wt.LPVOID],
            wt.BOOL,
        ),
    )
    for library, name, args, result in declarations:
        function = getattr(library, name)
        function.argtypes, function.restype = args, result
    return kernel, security


def _check(success):
    if not success:
        raise ct.WinError(ct.get_last_error())
    return success


@lru_cache(maxsize=1)
def logon_sid() -> str:
    kernel, security = _api()
    token = wt.HANDLE()
    _check(
        security.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008, ct.byref(token))
    )
    try:
        size = wt.DWORD()
        security.GetTokenInformation(token, 2, None, 0, ct.byref(size))
        buffer = ct.create_string_buffer(size.value)
        _check(security.GetTokenInformation(token, 2, buffer, size, ct.byref(size)))
        count = ct.cast(buffer, ct.POINTER(wt.DWORD)).contents.value
        groups = (_SidAttributes * count).from_buffer(
            buffer, _TokenGroups.Groups.offset
        )
        for group in groups:
            if group.Attributes & 0xC0000000 == 0xC0000000:
                result = wt.LPWSTR()
                _check(security.ConvertSidToStringSidW(group.Sid, ct.byref(result)))
                try:
                    return result.value
                finally:
                    kernel.LocalFree(ct.cast(result, wt.HANDLE))
        raise RuntimeError("El token no contiene SID de inicio de sesión")
    finally:
        kernel.CloseHandle(token)


def validate_endpoint(endpoint: str) -> str:
    if (
        not isinstance(endpoint, str)
        or not endpoint.startswith(_PREFIX)
        or re.fullmatch(r"[A-Za-z0-9._-]{1,200}", endpoint[len(_PREFIX) :], re.ASCII)
        is None
    ):
        raise ValueError("Se requiere una named pipe local con nombre simple")
    return endpoint


def default_endpoint() -> str:
    return validate_endpoint(f"{_PREFIX}{APP_NAME}-{logon_sid()}-control-v1")


def _milliseconds(seconds: float) -> int:
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("El plazo debe ser positivo y finito")
    return min(0xFFFFFFFE, max(1, math.ceil(seconds * 1000)))


class PipeConnection:
    def __init__(self, handle, *, server=False):
        self.handle, self.server = handle, server

    def _operation(self, operation, buffer, length: int, timeout: float) -> int:
        milliseconds = _milliseconds(timeout)
        kernel, _ = _api()
        event = _check(kernel.CreateEventW(None, True, False, None))
        overlapped = _Overlapped(hEvent=event)
        count = wt.DWORD()
        try:
            if operation == "connect":
                success = kernel.ConnectNamedPipe(self.handle, ct.byref(overlapped))
            else:
                function = kernel.ReadFile if operation == "read" else kernel.WriteFile
                success = function(
                    self.handle, buffer, length, ct.byref(count), ct.byref(overlapped)
                )
            error = ct.get_last_error() if not success else 0
            if operation == "connect" and error == _CONNECTED:
                return 0
            if not success and error != _PENDING:
                if error in _BROKEN:
                    raise EOFError("Pipe desconectada")
                raise ct.WinError(error)
            if not success:
                wait = kernel.WaitForSingleObject(event, milliseconds)
                if wait != 0:
                    kernel.CancelIoEx(self.handle, ct.byref(overlapped))
                    # CancelIoEx no espera; buffer/evento siguen vivos hasta recoger I/O.
                    success = kernel.GetOverlappedResult(
                        self.handle, ct.byref(overlapped), ct.byref(count), True
                    )
                    error = ct.get_last_error() if not success else 0
                    if success:
                        return count.value  # La finalización ganó a la cancelación.
                    if wait == 0xFFFFFFFF:
                        raise OSError("WaitForSingleObject falló")
                    if error == _ABORTED:
                        raise TimeoutError("Plazo de I/O agotado")
                else:
                    success = kernel.GetOverlappedResult(
                        self.handle, ct.byref(overlapped), ct.byref(count), False
                    )
                    error = ct.get_last_error() if not success else 0
                if not success:
                    if error == _ABORTED:
                        raise TimeoutError("I/O cancelada")
                    if error in _BROKEN:
                        raise EOFError("Pipe desconectada")
                    raise ct.WinError(error)
            return count.value
        finally:
            kernel.CloseHandle(event)

    def read(self, size: int, timeout: float) -> bytes:
        if type(size) is not int or size <= 0:
            raise ValueError("Tamaño de lectura inválido")
        buffer = ct.create_string_buffer(size)
        count = self._operation("read", buffer, size, timeout)
        if not count:
            raise EOFError("Pipe cerrada")
        return buffer.raw[:count]

    def write(self, data: bytes, timeout: float) -> None:
        if not isinstance(data, bytes) or not data:
            raise ValueError("Se requieren bytes no vacíos")
        buffer = ct.create_string_buffer(data)
        if self._operation("write", buffer, len(data), timeout) != len(data):
            raise OSError("Escritura parcial: cierre la conexión antes de reintentar")

    def cancel(self) -> None:
        if self.handle is not None:
            _api()[0].CancelIoEx(self.handle, None)

    def peer_pid(self) -> int:
        kernel, _ = _api()
        process = wt.DWORD()
        function = (
            kernel.GetNamedPipeClientProcessId
            if self.server
            else kernel.GetNamedPipeServerProcessId
        )
        _check(function(self.handle, ct.byref(process)))
        return process.value

    def close(self) -> None:
        if self.handle is not None:
            _check(_api()[0].CloseHandle(self.handle))
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class PipeListener(PipeConnection):
    def __init__(self, endpoint: str, *, buffer_bytes: int = 65536):
        self.endpoint = validate_endpoint(endpoint)
        kernel, security = _api()
        descriptor = wt.LPVOID()
        _check(
            security.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                f"D:P(A;;GA;;;{logon_sid()})", 1, ct.byref(descriptor), None
            )
        )
        attributes = _SecurityAttributes(
            ct.sizeof(_SecurityAttributes), descriptor, False
        )
        try:
            # Duplex, OVERLAPPED, primera instancia; bytes y rechazo de clientes remotos.
            handle = kernel.CreateNamedPipeW(
                endpoint,
                3 | _OVERLAPPED_FLAG | 0x00080000,
                0x00000008,
                1,
                buffer_bytes,
                buffer_bytes,
                0,
                ct.byref(attributes),
            )
            if handle == ct.c_void_p(-1).value:
                raise ct.WinError(ct.get_last_error())
            super().__init__(handle, server=True)
        finally:
            kernel.LocalFree(descriptor)

    def accept(self, timeout: float) -> None:
        self._operation("connect", None, 0, timeout)

    def disconnect(self) -> None:
        if not _api()[0].DisconnectNamedPipe(self.handle):
            error = ct.get_last_error()
            if error not in _BROKEN:
                raise ct.WinError(error)

    def security_descriptor(self) -> str:
        kernel, security = _api()
        size = wt.DWORD()
        security.GetKernelObjectSecurity(self.handle, 4, None, 0, ct.byref(size))
        buffer = ct.create_string_buffer(size.value)
        _check(
            security.GetKernelObjectSecurity(
                self.handle, 4, buffer, size, ct.byref(size)
            )
        )
        text = wt.LPWSTR()
        _check(
            security.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                buffer, 1, 4, ct.byref(text), None
            )
        )
        try:
            return text.value
        finally:
            kernel.LocalFree(ct.cast(text, wt.HANDLE))


def connect(endpoint: str, timeout: float) -> PipeConnection:
    validate_endpoint(endpoint)
    _milliseconds(timeout)
    kernel, _ = _api()
    deadline = time.perf_counter() + timeout
    while True:
        # Derechos concretos: GENERIC_WRITE permitiría crear instancias del servidor.
        handle = kernel.CreateFileW(
            endpoint, 0x00100003, 0, None, 3, _OVERLAPPED_FLAG, None
        )
        if handle != ct.c_void_p(-1).value:
            return PipeConnection(handle)
        error = ct.get_last_error()
        if error not in (2, 231):
            raise ct.WinError(error)
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            raise TimeoutError("No se pudo conectar al backend local")
        if error == 231:
            kernel.WaitNamedPipeW(endpoint, _milliseconds(min(remaining, 0.05)))
        else:
            time.sleep(min(remaining, 0.01))


class LocalStopSignal:
    """Evento manual de parada explícita; desconectar un cliente no lo activa."""

    def __init__(self, endpoint: str, *, create=False):
        validate_endpoint(endpoint)
        kernel, security = _api()
        name = "Local\\" + endpoint[len(_PREFIX) :] + "-stop"
        self.handle = None
        if create:
            descriptor = wt.LPVOID()
            _check(
                security.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                    f"D:P(A;;GA;;;{logon_sid()})", 1, ct.byref(descriptor), None
                )
            )
            attributes = _SecurityAttributes(
                ct.sizeof(_SecurityAttributes), descriptor, False
            )
            try:
                handle = _check(
                    kernel.CreateEventW(ct.byref(attributes), True, False, name)
                )
                if ct.get_last_error() == 183:
                    kernel.CloseHandle(handle)
                    raise FileExistsError("Ya existe el evento de parada")
                self.handle = handle
            finally:
                kernel.LocalFree(descriptor)
        else:
            self.handle = _check(kernel.OpenEventW(0x00100002, False, name))

    def set(self):
        _check(_api()[0].SetEvent(self.handle))

    def wait(self, timeout: float) -> bool:
        result = _api()[0].WaitForSingleObject(self.handle, _milliseconds(timeout))
        if result == 0xFFFFFFFF:
            raise ct.WinError(ct.get_last_error())
        return result == 0

    def close(self):
        if self.handle is not None:
            _check(_api()[0].CloseHandle(self.handle))
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def wait_process_exit(pid: int, timeout: float) -> None:
    kernel, _ = _api()
    handle = kernel.OpenProcess(0x00100000, False, pid)
    if not handle:
        if ct.get_last_error() == 87:
            return
        raise ct.WinError(ct.get_last_error())
    try:
        result = kernel.WaitForSingleObject(handle, _milliseconds(timeout))
        if result == 0x102:
            raise TimeoutError("El proceso backend continúa cerrándose")
        if result == 0xFFFFFFFF:
            raise ct.WinError(ct.get_last_error())
    finally:
        kernel.CloseHandle(handle)
