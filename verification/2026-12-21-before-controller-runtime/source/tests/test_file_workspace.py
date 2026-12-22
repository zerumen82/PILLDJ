import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import soundfile as sf
from PyQt6.QtCore import QMimeData, QModelIndex, QPoint, QPointF, Qt, QUrl
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
from PyQt6.QtWidgets import QApplication

from ui.library import LibraryWidget
from utils.library_store import read_features, write_features


class FileWorkspaceTests(unittest.TestCase):
    def test_external_drag_is_copy_even_when_source_proposes_move(self):
        work = self.library.workspace
        self.wait_for(lambda: work.mix_ready)
        work.tabs.setCurrentIndex(2)
        self.library.show()
        self.addCleanup(self.library.close)
        self.app.processEvents()
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self.first))])
        actions = Qt.DropAction.CopyAction | Qt.DropAction.MoveAction
        enter = QDragEnterEvent(
            QPoint(10, 30),
            actions,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ShiftModifier,
        )
        enter.setDropAction(Qt.DropAction.MoveAction)
        work.mix_view.dragEnterEvent(enter)
        drop = QDropEvent(
            QPointF(10, 30),
            actions,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ShiftModifier,
        )
        drop.setDropAction(Qt.DropAction.MoveAction)
        work.mix_view.dropEvent(drop)
        self.assertTrue(drop.isAccepted())
        self.assertEqual(drop.dropAction(), Qt.DropAction.CopyAction)
        self.assertEqual(
            self.library.model.supportedDragActions(), Qt.DropAction.CopyAction
        )
        self.assertTrue(self.first.exists())
        self.assertEqual(work.mix_model.rowCount(), 1)

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="pilldj-files-")
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.environment = patch.dict(
            os.environ, {"PILLDJ_LIBRARY_DB": str(self.root / "library.sqlite3")}
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.first, self.second = self.root / "one.wav", self.root / "two.wav"
        for path in (self.first, self.second):
            sf.write(path, np.full((4410, 2), 0.1, np.float32), 44100)
        (self.root / "ignore.txt").write_text("not audio", encoding="utf-8")
        self.loaded = []
        self.library = LibraryWidget(
            lambda path, deck: self.loaded.append((path, deck))
        )
        self.addCleanup(self.library.close_worker)

    def wait_for(self, condition, seconds=4):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.app.processEvents()
            if condition():
                return
            time.sleep(0.01)
        self.fail("No se completó el trabajo de archivos")

    def test_selecting_folder_lists_audio_and_keeps_paths_when_sorted(self):
        self.library.workspace.browse_folder(str(self.root))
        self.wait_for(lambda: self.library.proxy.rowCount() == 2)
        self.library.view.sortByColumn(0, Qt.SortOrder.DescendingOrder)
        self.library.view.setCurrentIndex(self.library.proxy.index(0, 0))
        self.library.load_selected("B")
        self.assertEqual(self.loaded, [(str(self.second.resolve()), "B")])

    def test_mix_drop_reorder_duplicates_and_restart_preserve_real_file_order(self):
        work = self.library.workspace
        self.wait_for(lambda: work.mix_ready)
        mime = QMimeData()
        mime.setUrls(
            [QUrl.fromLocalFile(str(self.first)), QUrl.fromLocalFile(str(self.second))]
        )
        self.assertTrue(
            work.mix_model.dropMimeData(
                mime, Qt.DropAction.CopyAction, -1, 0, work.mix_model.index(-1, -1)
            )
        )
        work.mix_model.add_paths([str(self.first)])
        work.mix_model.move_items([work.mix_model.rows[2]["id"]], 0)
        self.assertEqual(
            [r["path"] for r in work.mix_model.rows],
            [str(self.first), str(self.first), str(self.second)],
        )
        self.library.close_worker()
        other = LibraryWidget(lambda path, deck: None)
        self.addCleanup(other.close_worker)
        self.wait_for(lambda: other.workspace.mix_ready)
        self.assertEqual(
            [r["path"] for r in other.workspace.mix_model.rows],
            [str(self.first), str(self.first), str(self.second)],
        )
        self.assertTrue(self.first.exists())

    def test_analysis_cache_invalidates_when_file_changes(self):
        features = dict(bpm=120.0, key="A", beat_times=[0.1, 0.6], analyzed_seconds=1.0)
        write_features(str(self.first), features)
        self.assertEqual(read_features(str(self.first)), features)
        sf.write(self.first, np.zeros((8820, 2), np.float32), 44100)
        self.assertIsNone(read_features(str(self.first)))

    def test_missing_mix_file_stays_visible_and_removing_a_row_keeps_audio_files(self):
        work = self.library.workspace
        self.wait_for(lambda: work.mix_ready)
        missing = str(self.root / "missing.wav")
        work.mix_model.add_paths([missing, str(self.first), str(self.first)])
        self.wait_for(
            lambda: self.library.entries[self.library._key(missing)].status
            == "Error de lectura"
        )
        self.assertEqual(work.mix_model.rows[0]["path"], missing)
        self.assertEqual(work.mix_model.index(0, 5).data(), "Error de lectura")
        work.mix_model.remove_items(
            {work.mix_model.rows[0]["id"], work.mix_model.rows[1]["id"]}
        )
        self.assertEqual(
            [row["path"] for row in work.mix_model.rows], [str(self.first)]
        )
        self.assertTrue(self.first.exists())

    def test_drag_from_sorted_collection_preserves_visible_order(self):
        self.library.add_files([str(self.first), str(self.second)])
        self.wait_for(lambda: self.library.workspace.mix_ready)
        self.library.view.sortByColumn(0, Qt.SortOrder.DescendingOrder)
        mime = self.library.proxy.mimeData(
            [self.library.proxy.index(0, 0), self.library.proxy.index(1, 0)]
        )
        self.assertEqual(
            [str(Path(url.toLocalFile())) for url in mime.urls()],
            [str(self.second), str(self.first)],
        )

    def test_filtering_mix_does_not_sort_away_manual_order_or_load_wrong_file(self):
        work = self.library.workspace
        self.wait_for(lambda: work.mix_ready)
        work.mix_model.add_paths([str(self.first), str(self.second), str(self.first)])
        last = work.mix_model.rows[-1]["id"]
        work.tabs.setCurrentIndex(2)
        self.library.search.setText("one.wav")
        self.assertEqual(work.mix_proxy.rowCount(), 2)
        mime = work.mix_proxy.mimeData([work.mix_proxy.index(1, 0)])
        self.assertTrue(
            work.mix_proxy.dropMimeData(
                mime, Qt.DropAction.MoveAction, 0, 0, QModelIndex()
            )
        )
        self.assertEqual(work.mix_model.rows[0]["id"], last)
        work.mix_view.setCurrentIndex(work.mix_proxy.index(0, 0))
        self.library.load_selected("B")
        self.assertEqual(self.loaded, [(str(self.first), "B")])

    def test_stale_analysis_completion_cannot_replace_current_job_status(self):
        work = self.library.workspace
        service = self.library.service

        def inject():
            service._analysis_generation = 2
            service.progress = "Analizando 0/1"
            service._events.put(("analysis_done", 1, 0))
            service.tick()

        service.coordinator.call(inject)
        work._receive()
        self.assertEqual(work.progress.text(), "Analizando 0/1")
