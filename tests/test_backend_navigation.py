"""Selección publicada por vistas, navegación/carga real sin Qt."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf

from audio.engine import AudioEngine
from backend.controller import ControllerBridge
from backend.service import BackendService
from utils.hotcues import HotCueStore


class BackendNavigationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="pilldj-navigation-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        environment = patch.dict(
            os.environ, {"PILLDJ_LIBRARY_DB": str(self.root / "library.sqlite3")}
        )
        environment.start()
        self.addCleanup(environment.stop)
        self.backend = BackendService(AudioEngine(), HotCueStore(self.root / "cues"))
        self.addCleanup(self.backend.close)
        self.paths = [str(self.root / name) for name in ("one.wav", "two.wav")]
        for path in self.paths:
            sf.write(path, np.full(4410, 0.01, np.float32), 44100)
        self.backend.library.add_files(self.paths)
        self.navigation = self.backend.navigation

    def wait(self, predicate):
        end = time.perf_counter() + 5
        while time.perf_counter() < end:
            if predicate():
                return
            time.sleep(0.01)
        self.fail("No terminó la carga/selección real")

    def test_published_sorted_order_browse_and_load_do_not_wait_for_qt(self):
        self.navigation.publish("qa", list(reversed(self.paths)), [], "collection")
        self.navigation.select("qa", "collection", self.paths[1])
        bridge = ControllerBridge(self.backend)
        bridge("midi:qa", dict(action="browse", delta=1))
        bridge("midi:qa", dict(action="load", deck="B"))
        self.backend.coordinator.call(lambda: None)
        self.assertEqual(
            self.navigation.snapshot()["collection_selected"], self.paths[0]
        )
        self.wait(lambda: self.backend.engine.deck_b.filename == self.paths[0])
        self.assertFalse(bridge.unsupported)
        self.assertIsNone(bridge.last_error)

    def test_old_view_publication_does_not_restore_stale_ui_selection(self):
        self.navigation.publish("qa", self.paths, [], "collection")
        self.navigation.select("qa", "collection", self.paths[0])
        self.navigation.browse(1)
        self.navigation.publish("qa", self.paths, [], "collection")
        self.assertEqual(
            self.navigation.snapshot()["collection_selected"], self.paths[1]
        )
        self.navigation.release_owner("unrelated")
        self.assertEqual(self.navigation.snapshot()["collection_count"], 2)
        self.navigation.release_owner("qa")
        self.assertIsNone(self.navigation.load_selected("A"))

    def test_mix_selected_id_is_validated_when_list_changes_and_browse_stays_collection(
        self,
    ):
        self.wait(lambda: self.backend.library.snapshot()["mix_ready"])
        self.backend.library.mix_add([self.paths[0], self.paths[1], self.paths[0]])
        rows = self.backend.library.mix_snapshot()["rows"]
        ids = [row["id"] for row in rows]
        self.navigation.publish("qa", self.paths, ids, "mix")
        self.navigation.select("qa", "collection", self.paths[0])
        self.navigation.select("qa", "mix", ids[1])
        self.navigation.browse(1)
        self.assertEqual(self.navigation.snapshot()["mix_selected"], ids[1])
        self.navigation.load_selected("A")
        self.wait(lambda: self.backend.engine.deck_a.filename == self.paths[1])
        self.backend.library.mix_remove([ids[1]])
        with self.assertRaises(ValueError):
            self.navigation.load_selected("B")
        self.assertEqual(self.backend.decks["B"].generation, 0)

    def test_invalid_publication_is_atomic_and_another_owner_cannot_replace_it(self):
        self.navigation.publish("qa", self.paths, [], "collection")
        before = self.navigation.snapshot()
        for operation in (
            lambda: self.navigation.publish("other", self.paths, [], "collection"),
            lambda: self.navigation.publish("qa", ["unknown"], [], "collection"),
            lambda: self.navigation.publish("qa", self.paths * 2, [], "collection"),
            lambda: self.navigation.browse(True),
        ):
            with self.assertRaises(ValueError):
                operation()
        self.assertEqual(self.navigation.snapshot(), before)
