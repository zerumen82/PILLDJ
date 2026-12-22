import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import soundfile as sf
from PyQt6.QtWidgets import QApplication

from ui.library import LibraryWidget


class FolderLibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="pilldj-library-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        (self.root / "nested").mkdir()
        self.paths = [self.root / "one.wav", self.root / "nested" / "two.WAV"]
        for path in self.paths:
            sf.write(path, np.full((4410, 2), 0.05, np.float32), 44100)
        (self.root / "ignored.txt").write_text("no audio")
        self.loaded = []
        self.library = LibraryWidget(
            lambda path, deck: self.loaded.append((path, deck))
        )
        self.addCleanup(self.library.close_worker)

    def test_recursive_import_uses_real_files_and_preserves_filtered_path(self):
        self.library.add_files([str(self.paths[0])])
        self.library.import_folder(str(self.root))
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            self.app.processEvents()
            if len(self.library.entries) == 2 and all(
                entry.duration is not None for entry in self.library.entries.values()
            ):
                break
            time.sleep(0.01)
        self.assertEqual(len(self.library.entries), 2)
        self.assertTrue(
            all(
                abs(entry.duration - 0.1) < 1e-6
                for entry in self.library.entries.values()
            )
        )
        self.library.search.setText("two.WAV")
        self.app.processEvents()
        self.library.view.setCurrentIndex(self.library.proxy.index(0, 0))
        self.library.load_selected("B")
        self.assertEqual(self.loaded, [(str(self.paths[1].resolve()), "B")])

    def test_invalid_folder_is_reported_without_starting_scan(self):
        with self.assertRaises((ValueError, FileNotFoundError)):
            self.library.import_folder(str(self.root / "missing"))
