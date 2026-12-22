"""Biblioteca/MIX por JSON real: revisión, persistencia y reflejo único de UI."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf

from audio.engine import AudioEngine
from backend.api import BackendAPI
from backend.service import BackendService
from protocol.framing import FrameDecoder, encode_message
from utils.config import get_config
from utils.hotcues import HotCueStore
from utils.library_store import read_mix


class BackendLibraryApiTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pilldj-library-api-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.database = self.root / "library.sqlite3"
        environment = patch.dict(os.environ, {"PILLDJ_LIBRARY_DB": str(self.database)})
        environment.start()
        self.addCleanup(environment.stop)
        self.backend = BackendService(AudioEngine(), HotCueStore(self.root / "cues"))
        self.addCleanup(self.backend.close)
        self.api = BackendAPI(self.backend, "library-test")
        self.sequence = 0
        self.call("hello")
        self.path = self.root / "rhythm.wav"
        sf.write(self.path, np.full(4410, 0.01, np.float32), 44100)
        self.wait(lambda: self.backend.library.snapshot()["mix_ready"])

    def call(self, action, **values):
        self.sequence += 1
        request = dict(
            version=1,
            session_id="library-test",
            request_id=str(self.sequence),
            kind="command",
            payload=dict(action=action, **values),
        )
        reply = self.api.handle(FrameDecoder().feed(encode_message(request))[0])
        return FrameDecoder().feed(encode_message(reply))[0]

    def wait(self, predicate):
        deadline = time.perf_counter() + 5
        while time.perf_counter() < deadline:
            value = predicate()
            if value:
                return value
            time.sleep(0.01)
        self.fail("No terminó la operación de biblioteca")

    def test_api_query_reads_real_metadata_without_qt(self):
        self.assertEqual(
            self.call("library", operation="add_files", paths=[str(self.path)])["kind"],
            "accepted",
        )
        self.wait(
            lambda: self.call("library_query")["payload"]["rows"][0]["duration"]
            is not None
        )
        row = self.call("library_query", text="RHYTHM", limit=1)["payload"]["rows"][0]
        self.assertEqual(row["path"], str(self.path))
        self.assertAlmostEqual(row["duration"], 0.1)

    def test_mix_revision_prevents_stale_order_and_persists_ids(self):
        revision = self.backend.library.snapshot()["mix_revision"]
        added = self.call(
            "library",
            operation="mix_add",
            paths=[str(self.path)] * 3,
            mix_revision=revision,
        )
        self.assertEqual(added["kind"], "accepted")
        page = self.call("library_query", scope="mix")["payload"]
        last = page["rows"][-1]["id"]
        moved = self.call(
            "library",
            operation="mix_move",
            ids=[last],
            destination=0,
            mix_revision=page["mix_revision"],
        )
        self.assertEqual(moved["kind"], "accepted")
        stale = self.call(
            "library",
            operation="mix_remove",
            ids=[last],
            mix_revision=page["mix_revision"],
        )
        self.assertEqual(stale["payload"]["code"], "stale_revision")
        self.wait(
            lambda: read_mix(self.database)[0]["id"] == last
            if read_mix(self.database)
            else False
        )
        self.assertTrue(self.path.exists())

    def test_invalid_queries_and_mutations_are_errors_without_changes(self):
        before = self.backend.library.mix_snapshot()
        for action, fields in (
            ("library_query", dict(limit=True)),
            (
                "library_query",
                dict(limit=get_config()["library"]["query_page_size"] + 1),
            ),
            ("library_query", dict(offset=-1)),
            ("library_query", dict(scope=[])),
            ("library_query", dict(revision=True)),
            ("library", dict(operation="add_files", paths=["relative.wav"])),
            (
                "library",
                dict(operation="mix_add", paths=[str(self.path)], mix_revision=True),
            ),
            ("library", dict(operation="pause", paused=1)),
            (
                "library",
                dict(operation="mix_remove", ids=[], mix_revision=before["revision"]),
            ),
        ):
            with self.subTest(action=action, fields=fields):
                reply = self.call(action, **fields)
                self.assertEqual(reply["kind"], "error")
                self.assertIn(
                    reply["payload"]["code"], ("bad_request", "stale_revision")
                )
        self.assertEqual(self.backend.library.mix_snapshot(), before)

    def test_query_page_is_shortened_to_the_real_frame_limit(self):
        self.backend.library.mix_add([str(self.path)] * 8)
        with patch.dict(
            get_config()["backend"]["protocol"], {"max_message_bytes": 1400}
        ):
            page = self.call("library_query", scope="mix")["payload"]
            self.assertTrue(page["rows"])
            self.assertLess(len(page["rows"]), 8)
            self.assertEqual(page["next_offset"], len(page["rows"]))
            self.assertEqual(page["total"], 8)
