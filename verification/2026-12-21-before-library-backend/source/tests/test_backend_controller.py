"""MIDI verificado hacia el coordinador, sin procesar eventos Qt."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import mido
import numpy as np

from audio.deck import AudioTrack
from audio.engine import AudioEngine
from backend.controller import ControllerBridge
from backend.service import BackendService
from controllers.manager import ControllerManager
from utils.hotcues import HotCueStore


class BackendControllerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="pilldj-controller-owner-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.backend = BackendService(AudioEngine(), HotCueStore(self.root / "cues"))
        self.addCleanup(self.backend.close)
        data = np.tile(
            0.01 * np.sin(2 * np.pi * 440 * np.arange(44100) / 44100), (2, 1)
        ).astype(np.float32)
        for deck in (self.backend.engine.deck_a, self.backend.engine.deck_b):
            deck.load_track(AudioTrack(data, "labeled-controller-fixture.wav"))
            deck.bpm = 120
            deck.set_beat_times(np.arange(0, 1, 0.1))
            deck.get_buffer(0)
        self.fallback = []
        self.bridge = ControllerBridge(
            self.backend, lambda source, action: self.fallback.append((source, action))
        )

    def flush(self):
        self.backend.coordinator.call(lambda: None)

    def test_controls_execute_on_owner_thread_while_caller_does_not_run_qt(self):
        def send():
            self.bridge("midi:test", {"action": "gain", "deck": "A", "value": 0.8})
            self.bridge("midi:test", {"action": "play_pause", "deck": "A"})

        producer = threading.Thread(target=send)
        producer.start()
        producer.join(timeout=2)
        self.flush()
        self.assertAlmostEqual(self.backend.engine.deck_a.gain_db, 7.2)
        self.assertTrue(np.any(self.backend.engine.deck_a.get_buffer(512)))
        self.assertEqual(
            self.backend.controller_router.last_thread_id,
            self.backend.coordinator.thread_id,
        )
        self.assertEqual(self.fallback, [])

    def test_legacy_volume_scale_and_pitch_are_preserved(self):
        self.bridge("midi:test", {"action": "volume", "deck": "A", "value": 0.25})
        self.bridge("midi:test", {"action": "pitch", "deck": "A", "value": 0.75})
        self.flush()
        self.assertAlmostEqual(self.backend.engine.deck_a.volume, 0.5)
        self.assertAlmostEqual(self.backend.engine.deck_a.get_pitch(), 6)

    def test_unextracted_action_uses_only_the_explicit_fallback(self):
        action = {"action": "browse", "delta": 1}
        self.bridge("midi:test", action)
        self.assertEqual(self.fallback, [("midi:test", action)])

    def test_fx_jog_and_hotcue_execute_without_qt_or_fallback(self):
        self.backend.fx.set_mode("hold")
        for action in (
            dict(action="fx_button", slot=0, pressed=True),
            dict(action="filter_fx", deck="A", value=1),
            dict(action="jog_touch", deck="A", pressed=True),
            dict(action="jog_move", deck="A", delta=1, ticks_per_turn=100),
        ):
            self.bridge("midi:test", action)
        self.flush()
        self.backend.engine.deck_a.get_buffer(256)
        self.assertIn("delay", self.backend.fx.snapshot()["selected"])
        self.assertTrue(self.backend.engine.deck_a.jogging)
        self.bridge("midi:test", dict(action="jog_touch", deck="A", pressed=False))
        self.bridge("midi:test", dict(action="fx_button", slot=0, pressed=False))
        self.bridge("midi:test", dict(action="hotcue", deck="A", slot=0, pressed=True))
        self.flush()
        self.backend.engine.deck_a.get_buffer(256)
        self.assertFalse(self.backend.engine.deck_a.jogging)
        self.assertIsNotNone(self.backend.engine.deck_a.hotcues[0])
        self.assertFalse(self.backend.fx.snapshot()["selected"])
        self.assertFalse(self.fallback)

    def test_midi_modes_reflect_canonical_state_without_qt(self):
        performance = self.backend.decks["A"].performance
        initial = performance.snapshot()
        self.bridge("midi:test", dict(action="vinyl", deck="A"))
        self.bridge("midi:test", dict(action="slip", deck="A"))
        self.flush()
        current = performance.snapshot()
        self.assertEqual(current["vinyl"], not initial["vinyl"])
        self.assertEqual(current["slip"], not initial["slip"])

    def test_real_captured_sync_message_reaches_backend_and_callback(self):
        recorded = json.loads(
            Path("tests/fixtures/inpulse500-midi-observed.json").read_text(
                encoding="utf-8"
            )
        )["messages"]
        manager = ControllerManager(self.bridge)
        self.addCleanup(manager.shutdown)
        self.backend.engine.deck_a.play()
        self.backend.engine.deck_b.play()
        self.backend.engine.deck_a.seek(1000)
        self.backend.engine.deck_b.seek(5000)
        manager.midi._on_message(
            mido.Message.from_bytes(recorded["note_1_5_127"]), "DJControl Inpulse 500 0"
        )
        self.flush()
        self.backend.engine._running = True
        self.backend.engine._callback(np.zeros((256, 2), np.float32), 256, None, None)
        self.assertEqual(self.backend.engine.last_sync["target"], "A")
        self.assertAlmostEqual(
            self.backend.engine.last_sync["master_phase"],
            self.backend.engine.last_sync["target_phase"],
        )

    def test_rejected_queue_work_is_not_rerouted_and_does_not_change_controls(self):
        from backend.coordinator import CoordinatorFull

        with patch.object(
            self.backend.coordinator, "submit", side_effect=CoordinatorFull("full")
        ):
            self.bridge("midi:test", {"action": "gain", "deck": "A", "value": 0.9})
        self.assertEqual(self.fallback, [])
        self.assertEqual(self.backend.engine.deck_a.gain_db, 0)
        self.assertTrue(self.bridge.last_error)


if __name__ == "__main__":
    unittest.main()
