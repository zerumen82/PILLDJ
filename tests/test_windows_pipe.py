"""Named pipes reales de Windows: aislamiento, bytes y cancelación de I/O."""

import ctypes as ct
import os
import threading
import time
import unittest
from ctypes import wintypes as wt
from uuid import uuid4

from protocol.windows_pipe import PipeListener, connect, logon_sid, validate_endpoint


@unittest.skipUnless(os.name == "nt", "Transporte específico de Windows")
class WindowsPipeTests(unittest.TestCase):
    def endpoint(self):
        return "\\\\.\\pipe\\pilldj-test-" + uuid4().hex

    def test_only_local_endpoints_and_current_logon_dacl(self):
        for path in ("\\\\server\\pipe\\x", "x", "\\\\.\\pipe\\a\\b"):
            with self.assertRaises(ValueError):
                validate_endpoint(path)
        with PipeListener(self.endpoint()) as listener:
            self.assertIn(logon_sid(), listener.security_descriptor())
            self.assertNotIn(";;;WD)", listener.security_descriptor())
            self.assertNotIn(";;;AU)", listener.security_descriptor())
            with self.assertRaises(OSError):
                PipeListener(listener.endpoint)

    def test_real_duplex_fragmented_bytes_and_process_identity(self):
        with PipeListener(self.endpoint()) as listener:
            errors = []

            def serve():
                try:
                    listener.accept(2)
                    data = bytearray()
                    while len(data) < 7:
                        data.extend(listener.read(3, 2))
                    self.assertEqual(bytes(data), "píldor".encode())
                    self.assertEqual(listener.peer_pid(), os.getpid())
                    listener.write(b"ok", 2)
                except BaseException as exc:
                    errors.append(exc)

            worker = threading.Thread(target=serve)
            worker.start()
            with connect(listener.endpoint, 2) as client:
                self.assertEqual(client.peer_pid(), os.getpid())
                client.write("píldor".encode(), 2)
                self.assertEqual(client.read(2, 2), b"ok")
            worker.join(3)
            self.assertFalse(worker.is_alive())
            if errors:
                raise errors[0]

    def test_timeout_and_external_cancel_leave_no_pending_io(self):
        with PipeListener(self.endpoint()) as listener:
            started = time.perf_counter()
            with self.assertRaises(TimeoutError):
                listener.accept(0.03)
            self.assertLess(time.perf_counter() - started, 1)
            ended = threading.Event()

            def wait():
                try:
                    listener.accept(10)
                except TimeoutError:
                    ended.set()

            worker = threading.Thread(target=wait)
            worker.start()
            time.sleep(0.03)
            listener.cancel()
            worker.join(2)
            self.assertTrue(ended.is_set())
            self.assertFalse(worker.is_alive())

    def test_token_without_logon_group_is_denied(self):
        # Impersonar solo este hilo de prueba; restaurar token incluso al fallar.
        from protocol.windows_pipe import _api, _SidAttributes

        kernel, security = _api()
        for name, args in (
            ("ConvertStringSidToSidW", [wt.LPCWSTR, wt.LPVOID]),
            (
                "CreateRestrictedToken",
                [
                    wt.HANDLE,
                    wt.DWORD,
                    wt.DWORD,
                    wt.LPVOID,
                    wt.DWORD,
                    wt.LPVOID,
                    wt.DWORD,
                    wt.LPVOID,
                    wt.LPVOID,
                ],
            ),
            ("ImpersonateLoggedOnUser", [wt.HANDLE]),
            ("RevertToSelf", []),
        ):
            function = getattr(security, name)
            function.argtypes, function.restype = args, wt.BOOL
        token, restricted, sid = wt.HANDLE(), wt.HANDLE(), wt.LPVOID()
        with PipeListener(self.endpoint()) as listener:
            try:
                self.assertTrue(
                    security.OpenProcessToken(
                        kernel.GetCurrentProcess(), 0x000E, ct.byref(token)
                    )
                )
                self.assertTrue(
                    security.ConvertStringSidToSidW(logon_sid(), ct.byref(sid))
                )
                group = _SidAttributes(sid, 0)
                self.assertTrue(
                    security.CreateRestrictedToken(
                        token,
                        0,
                        1,
                        ct.byref(group),
                        0,
                        None,
                        0,
                        None,
                        ct.byref(restricted),
                    )
                )
                self.assertTrue(security.ImpersonateLoggedOnUser(restricted))
                try:
                    with self.assertRaises(OSError) as caught:
                        connect(listener.endpoint, 0.1)
                    self.assertEqual(caught.exception.winerror, 5)
                finally:
                    self.assertTrue(security.RevertToSelf())
            finally:
                if sid:
                    kernel.LocalFree(sid)
                for handle in (restricted, token):
                    if handle:
                        kernel.CloseHandle(handle)
