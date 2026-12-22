"""Servicios sin Qt con WAV reales y coordinación determinista de cargas."""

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

from audio.engine import AudioEngine
from backend.service import BackendService
from utils.hotcues import HotCueStore


class DeckServiceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pilldj-backend-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        environment = patch.dict(
            os.environ, {"PILLDJ_LIBRARY_DB": str(self.root / "library.sqlite3")}
        )
        environment.start()
        self.addCleanup(environment.stop)
        self.paths = [self.root / "one.wav", self.root / "two.wav"]
        seconds = np.arange(44100 * 2) / 44100
        for path, frequency in zip(self.paths, (440, 660)):
            sf.write(path, 0.01 * np.sin(2 * np.pi * frequency * seconds), 44100)
        self.engine = AudioEngine()
        self.backend = BackendService(self.engine, HotCueStore(self.root / "cues"))
        self.addCleanup(self.backend.close)
        self.a = self.backend.decks["A"]

    def wait_events(self, condition, timeout=60):
        deadline = time.perf_counter() + timeout
        events = []
        while time.perf_counter() < deadline:
            events.extend(self.a.poll())
            if condition(events):
                return events
            time.sleep(0.01)
        self.fail("No terminó el trabajo real del servicio")

    def test_importing_backend_and_protocol_does_not_import_qt(self):
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import backend.service, backend.api, protocol.framing; assert not any(n.startswith('PyQt6') for n in sys.modules)",
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_real_background_load_analysis_and_transport_work_without_qt(self):
        generation = self.a.load(str(self.paths[0]))
        events = self.wait_events(
            lambda values: any(e.phase == "analysis" for e in values)
        )
        self.assertEqual([e.phase for e in events], ["loaded", "analysis"])
        self.assertEqual(self.a.generation, generation)
        self.assertEqual(self.engine.deck_a.filename, str(self.paths[0]))
        self.assertIsNotNone(self.a.features)
        self.a.play_pause()
        output = self.engine.deck_a.get_buffer(512)
        self.assertTrue(np.any(output))
        self.a.play_pause()
        self.assertFalse(np.any(self.engine.deck_a.get_buffer(512)))
        self.a.cue()
        self.assertTrue(np.any(self.engine.deck_a.get_buffer(512)))

    def test_new_generation_discards_old_prepared_track_and_analysis(self):
        prepared = threading.Event()
        release = threading.Event()
        original = self.backend.cue_store.prepare_track

        def delayed(deck, path):
            track = original(deck, path)
            if path == str(self.paths[0]):
                prepared.set()
                release.wait(timeout=5)
            return track

        self.addCleanup(release.set)
        with patch.object(self.backend.cue_store, "prepare_track", side_effect=delayed):
            old_generation = self.a.load(str(self.paths[0]))
            self.assertTrue(prepared.wait(timeout=5))
            new_generation = self.a.load(str(self.paths[1]))
            release.set()
            events = self.wait_events(
                lambda values: any(e.phase == "analysis" for e in values)
            )
        self.assertGreater(new_generation, old_generation)
        self.assertTrue(all(e.generation == new_generation for e in events))
        self.assertEqual(self.engine.deck_a.filename, str(self.paths[1]))

    def test_failed_load_preserves_existing_track_and_reports_real_error(self):
        self.a.load(str(self.paths[0]))
        self.wait_events(lambda values: any(e.phase == "analysis" for e in values))
        track = self.engine.deck_a.audio_data
        self.a.load(str(self.root / "missing.wav"))
        events = self.wait_events(
            lambda values: any(e.phase == "error" for e in values)
        )
        self.assertIs(self.engine.deck_a.audio_data, track)
        self.assertIn("missing.wav", events[-1].filepath)
        self.assertTrue(str(events[-1].value))

    def test_load_preserves_gain_eq_volume_and_pitch_values(self):
        self.a.set_gain(0.7)
        self.a.set_eq("high", 0.8)
        self.a.set_eq("low", 0.2)
        self.a.set_volume(0.6)
        self.a.set_pitch(2)
        before = (
            self.engine.deck_a.gain_db,
            self.engine.deck_a.effects.eq.high_db,
            self.engine.deck_a.effects.eq.low_db,
            self.engine.deck_a.volume,
            self.engine.deck_a.get_pitch(),
        )
        self.a.load(str(self.paths[0]))
        self.wait_events(lambda values: any(e.phase == "loaded" for e in values))
        after = (
            self.engine.deck_a.gain_db,
            self.engine.deck_a.effects.eq.high_db,
            self.engine.deck_a.effects.eq.low_db,
            self.engine.deck_a.volume,
            self.engine.deck_a.get_pitch(),
        )
        self.assertEqual(before, after)

    def test_closing_cancels_pending_work_and_cannot_publish_after_close(self):
        entered = threading.Event()

        def wait_until_cancelled(path, cancel):
            entered.set()
            self.assertTrue(cancel.wait(timeout=5))
            return None

        with patch(
            "backend.deck_service.analyze_in_process", side_effect=wait_until_cancelled
        ):
            self.a.load(str(self.paths[0]))
            self.assertTrue(entered.wait(timeout=5))
            self.a.close()
        self.assertTrue(all(not t.is_alive() for t, _ in self.a.workers))
        self.assertEqual(self.a.poll(), [])
        with self.assertRaises(RuntimeError):
            self.a.load(str(self.paths[1]))


if __name__ == "__main__":
    unittest.main()
