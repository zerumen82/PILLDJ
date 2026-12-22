import multiprocessing
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import soundfile as sf
from PyQt6.QtWidgets import QApplication

from ui.library import LibraryWidget
from utils import analysis
from utils.library_store import read_features


class FolderAnalysisTests(unittest.TestCase):
    def test_pause_finishes_current_file_and_cancel_stops_the_next_real_process(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory(prefix="pilldj-analysis-cancel-") as folder:
            root = Path(folder)
            seconds = np.arange(44100 * 16) / 44100
            data = (
                0.02
                * (0.1 + np.exp(-(seconds % 0.5) / 0.025))
                * np.sin(2 * np.pi * 440 * seconds)
            )
            paths = [root / f"{index}.wav" for index in range(3)]
            for path in paths:
                sf.write(path, data, 44100)
            with patch.dict(
                os.environ, {"PILLDJ_LIBRARY_DB": str(root / "library.sqlite3")}
            ):
                library = LibraryWidget(lambda path, deck: None)
                try:

                    def wait_for(condition):
                        deadline = time.monotonic() + 40
                        while not condition() and time.monotonic() < deadline:
                            app.processEvents()
                            time.sleep(0.01)
                        self.assertTrue(condition())

                    library.workspace.browse_folder(str(root))
                    wait_for(lambda: library.proxy.rowCount() == 3)
                    started = []
                    original = analysis._set_worker_priority

                    def observe(process):
                        result = original(process)
                        started.append(process.pid)
                        return result

                    # Este caso prueba cancelación, independientemente de la carga
                    # externa que pueda posponer un hijo BELOW_NORMAL en Windows.
                    with (
                        patch.dict(
                            analysis.get_config()["analysis"],
                            {"background_priority": False},
                        ),
                        patch.object(
                            analysis, "_set_worker_priority", side_effect=observe
                        ),
                    ):
                        work = library.workspace
                        work.begin_analysis()
                        wait_for(lambda: len(started) == 1)
                        work.pause_button.click()
                        wait_for(
                            lambda: library.entries[library._key(str(paths[0]))].bpm
                            is not None
                        )
                        self.assertEqual(len(started), 1)
                        work.pause_button.click()
                        wait_for(lambda: len(started) == 2)
                        work.cancel_button.click()
                        wait_for(lambda: work.progress.text() == "Análisis cancelado")
                        self.assertEqual(len(started), 2)
                        self.assertIsNone(
                            library.entries[library._key(str(paths[1]))].bpm
                        )
                        self.assertFalse(
                            any(
                                process.pid in started
                                for process in multiprocessing.active_children()
                            )
                        )
                finally:
                    library.close_worker()

    def test_folder_analysis_uses_real_samples_and_reuses_persistent_cache(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory(prefix="pilldj-analysis-") as folder:
            root = Path(folder)
            path = root / "rhythm.wav"
            seconds = np.arange(44100 * 16) / 44100
            data = (
                0.02
                * (0.1 + np.exp(-(seconds % 0.5) / 0.025))
                * np.sin(2 * np.pi * 440 * seconds)
            )
            sf.write(path, data, 44100)
            with patch.dict(
                os.environ, {"PILLDJ_LIBRARY_DB": str(root / "library.sqlite3")}
            ):
                library = LibraryWidget(lambda path, deck: None)
                try:
                    library.workspace.browse_folder(str(root))
                    deadline = time.monotonic() + 5
                    while library.proxy.rowCount() != 1 and time.monotonic() < deadline:
                        app.processEvents()
                        time.sleep(0.01)
                    self.assertEqual(library.proxy.rowCount(), 1)
                    with patch.object(
                        analysis,
                        "_run_analysis_process",
                        wraps=analysis._run_analysis_process,
                    ) as run:
                        for attempt in range(2):
                            library.workspace.begin_analysis()
                            deadline = time.monotonic() + 40
                            while (
                                library.workspace.progress.text()
                                != "Análisis terminado"
                                and time.monotonic() < deadline
                            ):
                                app.processEvents()
                                time.sleep(0.01)
                            self.assertEqual(
                                library.workspace.progress.text(), "Análisis terminado"
                            )
                            self.assertEqual(run.call_count, 1)
                    entry = library.entries[library._key(str(path))]
                    self.assertTrue(100 < entry.bpm < 140)
                    self.assertIsNotNone(entry.note)
                    cached = read_features(str(path))
                    self.assertEqual(cached["bpm"], entry.bpm)
                    self.assertGreater(len(cached["beat_times"]), 8)
                finally:
                    library.close_worker()
