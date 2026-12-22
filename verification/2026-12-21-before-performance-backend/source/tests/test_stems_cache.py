import json
import tempfile
import threading
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from audio.deck import Deck
from audio.stems import SOURCES
from utils.stems import _read_bank, prepare_stems
from utils.stems_worker import fingerprint


class StemCacheTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="pilldj-stems-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        rate = 48000
        time = np.arange(rate // 10) / rate
        data = np.sin(2 * np.pi * 1000 * time).astype("float32") * 0.01
        self.source = self.root / "input.wav"
        sf.write(self.source, data, rate, subtype="FLOAT")
        self.deck = Deck(44100, 256)
        self.deck.load(str(self.source))
        files = {}
        checksums = {}
        for name in SOURCES:
            path = self.root / f"{name}.wav"
            sf.write(path, data / len(SOURCES), rate, subtype="FLOAT")
            files[name] = path.name
            checksums[name] = fingerprint(path)
        self.source_hash = fingerprint(self.source)
        self.manifest = self.root / "manifest.json"
        self.manifest.write_text(
            json.dumps(
                {
                    "source_sha256": self.source_hash,
                    "files": files,
                    "file_sha256": checksums,
                }
            ),
            encoding="utf-8",
        )

    def test_real_cached_files_resample_and_reconstruct_the_playback_track(self):
        bank = _read_bank(self.manifest, self.source_hash, self.deck)
        self.assertEqual(bank.samples.shape, (4, 2, 4410))
        np.testing.assert_allclose(bank.samples.sum(0), self.deck.audio_data, atol=1e-8)

    def test_changed_source_and_corrupt_stem_are_rejected(self):
        with self.assertRaises(ValueError):
            _read_bank(self.manifest, "different", self.deck)
        (self.root / "vocals.wav").write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "dañada"):
            _read_bank(self.manifest, self.source_hash, self.deck)

    def test_manifest_cannot_read_audio_outside_its_directory(self):
        manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
        outside = self.root / "external"
        outside.mkdir()
        (outside / "voice.wav").write_bytes(self.source.read_bytes())
        manifest["files"]["vocals"] = "external/voice.wav"
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "fuera de la caché"):
            _read_bank(self.manifest, self.source_hash, self.deck)

    def test_cancellation_prevents_starting_a_worker(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(InterruptedError):
            prepare_stems(str(self.source), self.deck, cancel)
