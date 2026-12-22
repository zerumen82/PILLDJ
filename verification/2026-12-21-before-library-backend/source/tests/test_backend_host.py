"""Ciclo de vida real del host, separado de clientes y sin abrir audio en CI."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from backend.supervisor import BackendSupervisor
from protocol.client import BackendClient


@unittest.skipUnless(os.name == "nt", "Host específico de Windows")
class BackendHostTests(unittest.TestCase):
    def test_disconnect_and_client_exit_keep_one_host_until_explicit_stop(self):
        with tempfile.TemporaryDirectory(prefix="pilldj-host-") as folder:
            root = Path(folder)
            environment = dict(
                os.environ,
                PILLDJ_LIBRARY_DB=str(root / "library.sqlite3"),
                PILLDJ_DATA_DIR=str(root / "data"),
            )
            supervisor = BackendSupervisor(
                endpoint="\\\\.\\pipe\\pilldj-host-test-" + uuid4().hex,
                environment=environment,
                no_audio=True,
                no_midi=True,
                cue_dir=root / "cues",
            )
            self.addCleanup(supervisor.stop)
            first = supervisor.start()
            with BackendClient(supervisor.endpoint) as client:
                self.assertEqual(client.server_pid, first)
                self.assertEqual(
                    client.request("hello")["payload"]["host_mode"], "standalone"
                )
                self.assertFalse(
                    client.request("get_state")["payload"]["audio"]["running"]
                )
            # Un cliente que termina abruptamente tampoco posee el ciclo del motor.
            script = "from protocol.client import BackendClient; import os,sys; c=BackendClient(sys.argv[1]); c.request('hello'); os._exit(0)"
            subprocess.run(
                [sys.executable, "-c", script, supervisor.endpoint],
                check=True,
                timeout=10,
            )
            attached = BackendSupervisor(endpoint=supervisor.endpoint)
            self.assertEqual(attached.start(), first)
            self.assertIsNone(attached.process)
            self.assertIsNone(supervisor.process.poll())
            attached.stop()
            self.assertEqual(supervisor.process.wait(10), 0)
            supervisor.stop()
