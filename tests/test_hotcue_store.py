"""Persistencia con archivos reales, sin simular el disco ni el callback."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from audio.deck import Deck
from utils.hotcues import HotCueStore


class HotCueStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pilldj-cues-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "track.wav"
        sf.write(self.path, np.linspace(-0.2, 0.2, 4410), 44100, subtype="FLOAT")
        self.store = HotCueStore(self.root / "cues")
        self.addCleanup(self.store.close)
        self.deck = Deck(44100, 128)

    def load(self, deck=None, path=None):
        deck = deck or self.deck
        deck.load_track(self.store.prepare_track(deck, str(path or self.path)))
        deck.get_buffer(128)

    def mark(self, slot, frame, deck=None, clear=False):
        deck = deck or self.deck
        deck.seek(frame)
        deck.hotcue_release(deck.hotcue_press(slot, clear=clear))
        deck.get_buffer(128)

    def test_restart_rename_resample_and_clear(self):
        self.load()
        self.mark(0, 882)
        self.mark(7, 2205)
        self.store.collect(self.deck)
        self.store.close()
        renamed = self.path.with_name("renamed.wav")
        self.path.rename(renamed)
        self.store = HotCueStore(self.root / "cues")
        self.addCleanup(self.store.close)
        other = Deck(48000, 128)
        self.load(other, renamed)
        self.assertEqual(other.hotcues, (960, None, None, None, None, None, None, 2400))
        self.mark(0, 0, other, clear=True)
        self.store.collect(other)
        self.store.close()
        self.store = HotCueStore(self.root / "cues")
        self.addCleanup(self.store.close)
        self.load(other, renamed)
        self.assertIsNone(other.hotcues[0])
        self.assertEqual(other.hotcues[7], 2400)

    def test_track_replacement_before_poll_keeps_old_edits(self):
        self.load()
        self.mark(2, 500)
        old_key = self.deck._track.cue_key
        sf.write(self.path, np.zeros(4410), 44100, subtype="FLOAT")
        self.load()
        self.assertNotEqual(self.deck._track.cue_key, old_key)
        self.assertEqual(self.deck.hotcues, (None,) * 8)
        self.store.collect(self.deck)
        self.store.flush()
        record = json.loads((self.root / "cues" / f"{old_key}.json").read_text())
        self.assertAlmostEqual(record["points_seconds"][2], 500 / 44100)

    def test_two_decks_merge_slots_and_late_load_gets_latest_memory(self):
        self.load()
        b = Deck(44100, 128)
        self.load(b)
        prepared = self.store.prepare_track(b, str(self.path))
        self.mark(0, 100)
        self.mark(1, 200, b)
        self.store.collect(self.deck)
        self.store.collect(b)
        b.load_track(self.store.refresh(prepared, b.sample_rate))
        b.get_buffer(128)
        self.assertEqual(b.hotcues[:2], (100, 200))
        self.store.flush()
        doc = json.loads(next((self.root / "cues").glob("*.json")).read_text())
        self.assertEqual(doc["points_seconds"][:2], [100 / 44100, 200 / 44100])

    def test_corrupt_file_does_not_break_audio_or_get_overwritten(self):
        self.load()
        key = self.deck._track.cue_key
        self.store.close()
        folder = self.root / "cues"
        folder.mkdir(exist_ok=True)
        path = folder / f"{key}.json"
        original = json.dumps(
            {"version": 1, "key": key, "points_seconds": [float("nan")] + [None] * 7}
        )
        path.write_text(original, encoding="utf-8")
        self.store = HotCueStore(folder)
        self.addCleanup(self.store.close)
        self.load()
        self.mark(0, 200)
        self.store.collect(self.deck)
        self.store.flush()
        self.assertEqual(path.read_text(encoding="utf-8"), original)
        self.assertTrue(self.store.pop_errors())
        self.assertEqual(self.deck.hotcues[0], 200)

    def test_restore_preserves_token_protection(self):
        self.load()
        self.mark(0, 100)
        self.store.collect(self.deck)
        self.load()
        token = self.deck.hotcue_press(0)
        self.deck.get_buffer(128)
        self.load()
        self.deck.play()
        self.deck.hotcue_release(token)
        self.deck.get_buffer(128)
        self.assertTrue(self.deck.playing)
        self.assertEqual(self.deck.hotcues[0], 100)

    def test_out_of_track_positions_are_not_restored(self):
        self.load()
        key = self.deck._track.cue_key
        self.store.close()
        self.store.directory.mkdir(exist_ok=True)
        (self.store.directory / f"{key}.json").write_text(
            json.dumps(
                {
                    "version": 1,
                    "key": key,
                    "points_seconds": [0, 0.02, 0.1, 1e308, None, None, None, None],
                }
            ),
            encoding="utf-8",
        )
        self.store = HotCueStore(self.root / "cues")
        self.addCleanup(self.store.close)
        self.load()
        self.assertEqual(
            self.deck.hotcues, (0, 882, None, None, None, None, None, None)
        )

    def test_real_write_failure_is_reported_and_can_be_retried(self):
        self.load()
        self.store.directory.write_text("obstacle", encoding="utf-8")
        self.mark(3, 300)
        self.store.collect(self.deck)
        self.store.flush()
        self.assertTrue(self.store.pop_errors())
        self.assertEqual(self.deck.hotcues[3], 300)
        self.store.directory.rename(self.root / "preserved-obstacle")
        self.store.flush()
        record = json.loads(next(self.store.directory.glob("*.json")).read_text())
        self.assertEqual(record["points_seconds"][3], 300 / 44100)

    def test_verifier_reuses_identical_bytes_and_rejects_different_samples(self):
        from utils.verification_fx import write_fixture

        original = self.path.read_bytes()
        samples, rate = sf.read(self.path, dtype="float32")
        write_fixture(self.path, samples, rate, reuse=True)
        self.assertEqual(self.path.read_bytes(), original)
        for audio, sample_rate in ((samples * 0, rate), (samples, 48000)):
            with self.assertRaises(ValueError):
                write_fixture(self.path, audio, sample_rate, reuse=True)
        self.assertEqual(self.path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
