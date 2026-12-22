"""Cliente separado y reconexión contra el backend real mediante Win32."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import numpy as np
import soundfile as sf

from audio.engine import AudioEngine
from backend.ipc import BackendServer
from backend.service import BackendService
from protocol.client import BackendClient
from protocol.framing import FrameDecoder, encode_message
from protocol.windows_pipe import connect
from utils.hotcues import HotCueStore


@unittest.skipUnless(os.name == "nt", "Transporte específico de Windows")
class BackendIpcTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pilldj-ipc-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        environment = patch.dict(
            os.environ, {"PILLDJ_LIBRARY_DB": str(self.root / "library.sqlite3")}
        )
        environment.start()
        self.addCleanup(environment.stop)
        self.backend = BackendService(AudioEngine(), HotCueStore(self.root / "cues"))
        self.addCleanup(self.backend.close)
        self.server = BackendServer(
            self.backend, endpoint="\\\\.\\pipe\\pilldj-qa-" + uuid4().hex
        )
        self.server.start()
        self.addCleanup(self.server.close)

    def test_child_process_uses_json_without_qt_or_another_engine(self):
        script = """
import json, os, sys
from protocol.client import BackendClient
with BackendClient(sys.argv[1]) as client:
    hello = client.request('hello')
    changed = client.request('set_control', deck='A', control='gain', value=.8)
    state = client.request('get_state')
    print(json.dumps({'pid': os.getpid(), 'server_pid': client.server_pid,
          'qt': any(name.startswith('PyQt') for name in sys.modules),
          'engine': 'audio.engine' in sys.modules,
          'hello': hello, 'changed': changed, 'state': state}))
"""
        result = subprocess.run(
            [sys.executable, "-c", script, self.server.endpoint],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        evidence = json.loads(result.stdout)
        self.assertNotEqual(evidence["pid"], os.getpid())
        self.assertEqual(evidence["server_pid"], os.getpid())
        self.assertFalse(evidence["qt"])
        self.assertFalse(evidence["engine"])
        self.assertEqual(evidence["changed"]["kind"], "accepted")
        self.assertAlmostEqual(self.backend.engine.deck_a.gain_db, 7.2)
        self.assertFalse(evidence["state"]["payload"]["audio"]["running"])

    def test_retry_after_disconnect_does_not_repeat_load(self):
        path = self.root / "píldora.wav"
        sf.write(path, np.zeros(4410), 44100)
        with BackendClient(self.server.endpoint, session_id="stable") as client:
            client.request("hello")
            first = client.request(
                "load_track", request_id="same", deck="A", path=str(path)
            )
        with BackendClient(self.server.endpoint, session_id="stable") as client:
            client.request("hello")
            retry = client.request(
                "load_track", request_id="same", deck="A", path=str(path)
            )
            conflict = client.request(
                "load_track", request_id="same", deck="B", path=str(path)
            )
        self.assertEqual(first, retry)
        self.assertEqual(first["payload"]["generation"], 1)
        self.assertEqual(self.backend.decks["A"].generation, 1)
        self.assertEqual(conflict["payload"]["code"], "request_id_conflict")
        self.assertFalse(self.backend.closed)

    def test_bad_frame_and_missing_handshake_do_not_break_listener(self):
        with connect(self.server.endpoint, 2) as raw:
            raw.write(b"\x00\x00\x00\x00", 2)
            with self.assertRaises((EOFError, OSError)):
                raw.read(1024, 2)
        with BackendClient(self.server.endpoint) as client:
            reply = client.request("get_state")
            self.assertEqual(reply["payload"]["code"], "handshake_required")
            self.assertEqual(client.request("hello")["kind"], "result")
            self.assertEqual(client.request("get_state")["kind"], "result")

    def test_close_cancels_idle_client_and_leaves_backend_alive(self):
        with BackendClient(self.server.endpoint) as client:
            client.request("hello")
            started = time.perf_counter()
            self.server.close()
            self.assertLess(time.perf_counter() - started, 1)
            self.assertFalse(self.server.is_alive)
            self.assertFalse(self.backend.closed)
            with self.assertRaises((EOFError, OSError)):
                client.request("get_state")

    def test_session_switch_is_rejected(self):
        with BackendClient(self.server.endpoint, session_id="first") as client:
            client.request("hello")
            message = dict(
                version=1,
                session_id="second",
                request_id="other",
                kind="command",
                payload={"action": "get_state"},
            )
            client.connection.write(encode_message(message), 2)
            with self.assertRaises((EOFError, OSError)):
                client.connection.read(1024, 2)

    def test_client_disconnect_before_listener_start_does_not_kill_host(self):
        delayed = BackendServer(
            self.backend, endpoint="\\\\.\\pipe\\pilldj-early-" + uuid4().hex
        )
        self.addCleanup(delayed.close)
        with connect(delayed.endpoint, 1):
            pass
        delayed.start()
        with BackendClient(delayed.endpoint, timeout=1) as client:
            self.assertEqual(client.request("hello")["kind"], "result")
        self.assertTrue(delayed.is_alive)

    def test_fragmented_hello_and_bounded_session_retention(self):
        self.server.settings = {
            **self.server.settings,
            "max_sessions": 1,
            "session_ttl_seconds": 0.02,
        }
        with connect(self.server.endpoint, 2) as raw:
            message = dict(
                version=1,
                session_id="fragment",
                request_id="one",
                kind="command",
                payload={"action": "hello"},
            )
            frame = encode_message(message)
            for byte in frame:
                raw.write(bytes((byte,)), 2)
            decoder, replies = FrameDecoder(), []
            while not replies:
                replies.extend(decoder.feed(raw.read(65536, 2)))
            self.assertEqual(replies[0]["kind"], "result")
        first = self.server._sessions["fragment"][0]
        time.sleep(0.03)
        with BackendClient(self.server.endpoint, session_id="fragment") as client:
            client.request("hello")
        self.assertIsNot(self.server._sessions["fragment"][0], first)
        with BackendClient(self.server.endpoint, session_id="second") as client:
            client.request("hello")
        self.assertEqual(list(self.server._sessions), ["second"])

    def test_saturated_coordinator_reports_busy_without_changing_gain(self):
        with BackendClient(self.server.endpoint) as client:
            client.request("hello")
            entered, release = threading.Event(), threading.Event()
            self.backend.coordinator.submit(lambda: (entered.set(), release.wait(5)))
            self.assertTrue(entered.wait(2))
            try:
                for _ in range(self.backend.coordinator.queue_size):
                    self.backend.coordinator.submit(lambda: None)
                reply = client.request(
                    "set_control", deck="A", control="gain", value=0.9
                )
                self.assertEqual(reply["payload"]["code"], "busy")
                self.assertFalse(reply["payload"]["completion_unknown"])
                self.assertEqual(self.backend.engine.deck_a.gain_db, 0)
            finally:
                release.set()

    def test_abrupt_child_exit_releases_only_connection_hold_and_reconnect_tokens(self):
        self.backend.fx.set_mode("hold")
        self.backend.fx.button(1, True, "mouse")
        script = """
import os, sys
from protocol.client import BackendClient
client = BackendClient(sys.argv[1], session_id='gesture-child')
client.request('hello')
client.request('fx', operation='amount', deck='A', value=.9)
reply = client.request('fx', operation='button', slot=0, pressed=True, request_id='held')
print(reply['payload']['gesture_id'], flush=True)
os._exit(0)
"""
        process = subprocess.run(
            [sys.executable, "-c", script, self.server.endpoint],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        old = process.stdout.strip()
        self.assertTrue(old)
        with BackendClient(self.server.endpoint, session_id="gesture-child") as client:
            client.request("hello")
            self.assertEqual(self.backend.fx.snapshot()["selected"], ["reverb"])
            self.assertEqual(self.backend.fx.snapshot()["amounts"]["A"], 0.9)
            replay = client.request(
                "fx", operation="button", slot=0, pressed=True, request_id="held"
            )
            self.assertEqual(replay["payload"]["gesture_id"], old)
            self.assertEqual(self.backend.fx.snapshot()["selected"], ["reverb"])
            current = client.request("fx", operation="button", slot=0, pressed=True)
            client.request(
                "fx", operation="button", slot=0, pressed=False, gesture_id=old
            )
            self.assertIn("delay", self.backend.fx.snapshot()["selected"])
            client.request(
                "fx",
                operation="button",
                slot=0,
                pressed=False,
                gesture_id=current["payload"]["gesture_id"],
            )
            self.assertEqual(self.backend.fx.snapshot()["selected"], ["reverb"])

    def test_disconnect_cleanup_survives_saturated_command_queue(self):
        self.backend.fx.set_mode("hold")
        client = BackendClient(self.server.endpoint)
        self.addCleanup(client.close)
        client.request("hello")
        client.request("fx", operation="button", slot=0, pressed=True)
        entered, release = threading.Event(), threading.Event()
        self.backend.coordinator.submit(lambda: (entered.set(), release.wait(5)))
        self.assertTrue(entered.wait(2))
        try:
            for _ in range(self.backend.coordinator.queue_size):
                self.backend.coordinator.submit(lambda: None)
            client.close()
            # El listener debe detectar EOF incluso con la cola de órdenes llena.
            time.sleep(0.05)
        finally:
            release.set()
        with BackendClient(self.server.endpoint) as reconnected:
            self.assertEqual(reconnected.request("hello")["kind"], "result")
            self.assertFalse(
                reconnected.request("get_state")["payload"]["fx"]["selected"]
            )

    def test_child_process_changes_persistent_mix_without_qt_events(self):
        path = self.root / "library-qa.wav"
        sf.write(path, np.full(4410, 0.01, np.float32), 44100)
        deadline = time.perf_counter() + 5
        while (
            not self.backend.library.snapshot()["mix_ready"]
            and time.perf_counter() < deadline
        ):
            time.sleep(0.01)
        script = """
import json, sys, time
from protocol.client import BackendClient
with BackendClient(sys.argv[1]) as client:
    client.request('hello')
    revision = client.request('get_state')['payload']['library']['mix_revision']
    changed = client.request('library', operation='mix_add', paths=[sys.argv[2]]*2, mix_revision=revision)
    end = time.perf_counter()+5
    while time.perf_counter()<end:
        page = client.request('library_query', scope='mix')
        state = client.request('get_state')['payload']['library']
        if state['saved_mix_revision']==state['mix_revision']:
            break
        time.sleep(.01)
    print(json.dumps({'changed':changed, 'page':page, 'state':state, 'qt': any(name.startswith('PyQt') for name in sys.modules)}))
"""
        result = subprocess.run(
            [sys.executable, "-c", script, self.server.endpoint, str(path)],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        response = json.loads(result.stdout)
        self.assertFalse(response["qt"])
        self.assertEqual(response["changed"]["kind"], "accepted")
        self.assertEqual(response["page"]["payload"]["total"], 2)
        self.assertEqual(
            response["state"]["mix_revision"], response["state"]["saved_mix_revision"]
        )
