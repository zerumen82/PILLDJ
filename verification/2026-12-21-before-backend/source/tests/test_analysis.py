"""El worker CPU se cancela y comunica errores reales de lectura."""

import multiprocessing
import os
import tempfile
import threading
import unittest
from pathlib import Path

from utils.analysis import _set_worker_priority, analyze_in_process


def _wait_for_release(event):
    event.wait()


class AnalysisProcessTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Prioridad específica de Windows")
    def test_analysis_worker_really_runs_below_normal_priority(self):
        context = multiprocessing.get_context("spawn")
        release = context.Event()
        process = context.Process(target=_wait_for_release, args=(release,))
        process.start()
        try:
            self.assertEqual(_set_worker_priority(process), 0x4000)
        finally:
            release.set()
            process.join(timeout=10)
            if process.is_alive():
                process.terminate()
                process.join(timeout=10)
            process.close()

    def test_cancelled_request_does_not_read_file(self):
        cancel = threading.Event()
        cancel.set()
        self.assertIsNone(analyze_in_process("no-se-lee.wav", cancel))

    def test_worker_reports_missing_file_without_hanging(self):
        with tempfile.TemporaryDirectory(prefix="pilldj-analysis-") as folder:
            path = str(Path(folder) / "missing.wav")
            with self.assertRaisesRegex(RuntimeError, "missing.wav"):
                analyze_in_process(path, threading.Event())


if __name__ == "__main__":
    unittest.main()
