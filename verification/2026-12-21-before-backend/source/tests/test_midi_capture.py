import json
import tempfile
import unittest
from pathlib import Path

import mido

from controllers.capture import MidiCapture


class MidiCaptureTests(unittest.TestCase):
    def test_large_burst_is_written_once_and_close_drains_all_events(self):
        with tempfile.TemporaryDirectory(prefix="pilldj-midi-") as temp:
            path = Path(temp) / "capture.jsonl"
            capture = MidiCapture(path)
            for index in range(10000):
                capture.record(
                    "midi:test",
                    mido.Message("control_change", control=10, value=index % 128),
                )
            capture.close()
            events = [
                json.loads(line)
                for line in path.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual(len(events), 10000)
            self.assertEqual(capture.count, 10000)
            self.assertEqual(events[-1]["message"]["value"], 9999 % 128)
            self.assertTrue(
                all(b["seconds"] >= a["seconds"] for a, b in zip(events, events[1:]))
            )
