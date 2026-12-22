"""Catálogo/MIX con archivos y SQLite reales, sin widgets ni bombeo Qt."""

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

import numpy as np
import soundfile as sf

from backend.library_service import LibraryService
from utils.library_store import read_mix, write_features


class BackendLibraryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="pilldj-library-service-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.database = self.root / "library.sqlite3"
        environment = patch.dict(os.environ, {"PILLDJ_LIBRARY_DB": str(self.database)})
        environment.start()
        self.addCleanup(environment.stop)
        self.paths = [self.root / "one.wav", self.root / "two.WAV"]
        for path in self.paths:
            sf.write(path, np.full((4410, 2), 0.01, np.float32), 44100)
        self.service = LibraryService()
        self.addCleanup(self.service.close)
        self.wait(lambda: self.service.snapshot()["mix_ready"])

    def wait(self, predicate, timeout=5):
        deadline = time.perf_counter() + timeout
        while time.perf_counter() < deadline:
            result = predicate()
            if result:
                return result
            time.sleep(0.01)
        self.fail("No terminó el trabajo real de biblioteca")

    def test_metadata_import_query_and_no_io_on_query(self):
        self.service.add_files([str(path) for path in self.paths] * 2)
        self.wait(
            lambda: all(
                row["duration"] is not None for row in self.service.query()["rows"]
            )
        )
        with patch("soundfile.info", side_effect=AssertionError("No I/O en query")):
            result = self.service.query(text="TWO.wav", limit=1)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["rows"][0]["path"], str(self.paths[1]))
        self.assertAlmostEqual(result["rows"][0]["duration"], 0.1)
        self.assertEqual(self.service.query()["total"], 2)

    def test_mix_duplicates_manual_order_persist_without_qt_and_restart(self):
        self.service.mix_add(
            [str(self.paths[0]), str(self.paths[1]), str(self.paths[0])]
        )
        rows = self.service.query(scope="mix")["rows"]
        self.assertEqual(len({row["id"] for row in rows}), 3)
        self.service.mix_move([rows[2]["id"]], 0)
        expected = [rows[2]["id"], rows[0]["id"], rows[1]["id"]]
        self.wait(lambda: [row["id"] for row in read_mix(self.database)] == expected)
        self.service.close()
        other = LibraryService()
        self.addCleanup(other.close)
        self.wait(lambda: other.snapshot()["mix_ready"])
        self.assertEqual(
            [row["id"] for row in other.query(scope="mix")["rows"]], expected
        )
        self.assertTrue(all(path.exists() for path in self.paths))

    def test_stale_mix_revision_and_bad_ids_do_not_mutate_or_save(self):
        self.service.mix_add([str(self.paths[0])])
        before = self.service.query(scope="mix")
        self.service.mix_add([str(self.paths[1])])
        with self.assertRaises(ValueError):
            self.service.mix_move(
                [before["rows"][0]["id"]], 1, revision=before["mix_revision"]
            )
        current = self.service.query(scope="mix")
        for ids in (["unknown"], [current["rows"][0]["id"]] * 2):
            with self.assertRaises(ValueError):
                self.service.mix_remove(ids)
        self.assertEqual(self.service.query(scope="mix"), current)

    def test_folder_generation_and_recursive_import_without_event_loop(self):
        nested = self.root / "nested"
        nested.mkdir()
        sf.write(nested / "three.wav", np.zeros(4410), 44100)
        self.service.browse_folder(str(self.root), recursive=False)
        self.wait(lambda: not self.service.snapshot()["browsing"])
        self.assertEqual(self.service.query(scope="folder")["total"], 2)
        self.service.browse_folder(str(nested), recursive=True)
        self.wait(lambda: not self.service.snapshot()["browsing"])
        self.assertEqual(self.service.query(scope="folder")["total"], 1)
        self.service.import_folder(str(self.root))
        self.wait(lambda: self.service.snapshot()["scans_pending"] == 0)
        self.assertEqual(self.service.query()["total"], 3)

    def test_cached_analysis_and_progress_without_qt(self):
        for path in self.paths:
            write_features(
                str(path),
                dict(bpm=120.0, key="A", beat_times=[0.01, 0.05], analyzed_seconds=0.1),
            )
        self.service.add_files([str(path) for path in self.paths])
        self.service.begin_analysis("collection")
        self.wait(lambda: self.service.snapshot()["progress"] == "Análisis terminado")
        rows = self.service.query()["rows"]
        self.assertTrue(all(row["bpm"] == 120.0 and row["note"] == "A" for row in rows))
        self.assertEqual(self.service.snapshot()["analysis_completed"], 2)

    def test_pages_are_revision_scoped_and_results_cannot_mutate_service(self):
        self.service.mix_add([str(path) for path in self.paths])
        self.wait(
            lambda: all(
                row["duration"] is not None for row in self.service.query()["rows"]
            )
        )
        page = self.service.query(scope="mix", limit=1)
        self.assertEqual(page["next_offset"], 1)
        second = self.service.query(scope="mix", offset=1, revision=page["revision"])
        self.assertEqual(len(second["rows"]), 1)
        second["rows"][0]["path"] = "changed"
        self.assertEqual(
            self.service.query(scope="mix")["rows"][1]["path"], str(self.paths[1])
        )
        self.service.mix_add([str(self.paths[0])])
        with self.assertRaises(ValueError):
            self.service.query(scope="mix", offset=1, revision=page["revision"])

    def test_subprocess_library_import_does_not_import_qt(self):
        script = """
import json, sys
from backend.library_service import LibraryService
service=LibraryService()
service.close()
print(json.dumps({'qt': any(name.startswith('PyQt') for name in sys.modules)}))
"""
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        self.assertFalse(json.loads(result.stdout)["qt"])

    def test_import_continues_after_unreadable_subfolder_and_keeps_valid_batch(self):
        denied = self.root / "denied"
        denied.mkdir()
        original = os.scandir

        def scan(path):
            if Path(path) == denied:
                raise PermissionError("QA unreadable subfolder")
            return original(path)

        with patch("backend.library_service.os.scandir", side_effect=scan):
            self.service.import_folder(str(self.root))
            self.wait(lambda: self.service.snapshot()["scans_pending"] == 0)
        self.assertEqual(self.service.query()["total"], 2)
        self.assertIn("unreadable", self.service.snapshot()["error"])

    def test_failure_flushing_mix_on_close_is_reported_and_workers_end(self):
        service = LibraryService()
        self.wait(lambda: service.snapshot()["mix_ready"])

        def failing_write(rows, store):
            self.assertTrue(service._closed.wait(3))
            raise OSError("QA final flush failed")

        with patch("backend.library_service.write_mix", side_effect=failing_write):
            service.mix_add([str(self.paths[0])])
            with self.assertRaisesRegex(RuntimeError, "final flush failed"):
                service.close()
        self.assertIn("final flush failed", service.snapshot()["error"])
        self.assertLess(
            service.snapshot()["saved_mix_revision"], service.snapshot()["mix_revision"]
        )
        self.assertFalse(any(worker.is_alive() for worker in service._threads))

    def test_full_scan_queue_does_not_change_folder_or_pending_count(self):
        entered, release = threading.Event(), threading.Event()
        original = os.walk

        def walk(*args, **kwargs):
            entered.set()
            self.assertTrue(release.wait(5))
            return original(*args, **kwargs)

        with patch("backend.library_service.os.walk", side_effect=walk):
            self.service.import_folder(str(self.root))
            self.assertTrue(entered.wait(2))
            try:
                for _ in range(self.service.settings["job_queue_size"]):
                    self.service.import_folder(str(self.root))
                before = self.service.snapshot()
                with self.assertRaises(BufferError):
                    self.service.import_folder(str(self.root))
                with self.assertRaises(BufferError):
                    self.service.browse_folder(str(self.root))
                self.assertEqual(self.service.snapshot(), before)
            finally:
                release.set()

    def test_late_cached_metadata_does_not_overwrite_new_analysis(self):
        def apply():
            path = str(self.paths[0])
            self.service.update_analysis(path, 123.0, "D")
            self.service._events.put(
                ("info", self.service.key(path), (0.1, None, dict(bpm=90.0, key="A")))
            )
            self.service.tick()

        self.service.coordinator.call(apply)
        entry = self.service.query()["rows"][0]
        self.assertEqual((entry["bpm"], entry["note"]), (123.0, "D"))
