"""Reproducción explícita de bytes físicos capturados: no abre puertos MIDI."""

import json
import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import mido
import numpy as np
from PyQt6.QtWidgets import QApplication

from audio.deck import AudioTrack
from audio.engine import AudioEngine
from controllers.manager import ControllerManager
from ui.main_window import MainWindow


class InpulseProtocolUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.messages = json.loads(
            (
                Path(__file__).parent / "fixtures/inpulse500-midi-observed.json"
            ).read_text(encoding="utf-8")
        )["messages"]

    def setUp(self):
        self.engine = AudioEngine()
        self.window = MainWindow(self.engine)
        self.addCleanup(self.window.close)
        self.manager = ControllerManager(self.window.handle_controller_action)
        self.addCleanup(self.manager.shutdown)
        data = np.tile(
            np.sin(2 * np.pi * 440 * np.arange(441000) / 44100).astype("float32") * 0.1,
            (2, 1),
        )
        for deck in (self.engine.deck_a, self.engine.deck_b):
            deck.load_track(AudioTrack(data, "protocol-fixture.wav"))
            deck.bpm = 120
            deck.set_beat_times(np.arange(0, 10, 0.5))
            deck.get_buffer(256)

    def send(self, key):
        self.manager.midi._on_message(
            mido.Message.from_bytes(self.messages[key]), "DJControl Inpulse 500 0"
        )

    def test_recorded_autoloop_turns_reach_the_correct_deck_in_both_directions(self):
        recorded = json.loads(
            Path("verification/inpulse500-capture-controls.json").read_text(
                encoding="utf-8"
            )
        )["events"]
        for channel, deck in ((1, self.engine.deck_a), (2, self.engine.deck_b)):
            for value, expected in ((1, 8), (127, 4)):
                event = next(
                    item
                    for item in recorded
                    if item["message"].get("type") == "control_change"
                    and item["message"].get("channel") == channel
                    and item["message"].get("control") == 14
                    and item["message"].get("value") == value
                )
                self.manager.midi._on_message(
                    mido.Message.from_bytes(event["bytes"]), "DJControl Inpulse 500 0"
                )
                deck.get_buffer(0)
                self.assertEqual(deck.autoloop_beats, expected)
        self.assertEqual(self.engine.deck_a.autoloop_beats, 4)

    def test_captured_sync_messages_reach_correct_deck_and_align_real_positions(self):
        for channel, name in ((1, "A"), (2, "B")):
            self.engine.deck_a.play()
            self.engine.deck_b.play()
            self.engine.deck_a.seek(12345)
            self.engine.deck_b.seek(32345)
            self.send(f"note_{channel}_5_127")
            self.engine._running = True
            self.engine._callback(np.zeros((256, 2), np.float32), 256, None, None)
            result = self.engine.last_sync
            self.assertEqual(result["target"], name)
            self.assertAlmostEqual(result["master_phase"], result["target_phase"])

    def test_every_physical_fx_address_can_hold_and_release_a_reassigned_effect(self):
        rack = self.window.mixer_widget.fx_rack
        rack.restore_assignments(["flanger", "tremolo", "gate", "crusher"])
        rack.mode_combo.setCurrentIndex(rack.mode_combo.findData("hold"))
        rack.amount_knobs["A"].set_value(1)
        for slot, effect in enumerate(rack.assignments):
            self.send(f"note_0_{20+slot}_127")
            self.assertTrue(self.engine.deck_a.effects.is_fx_active(effect))
            self.send(f"note_0_{20+slot}_0")
            self.assertFalse(self.engine.deck_a.effects.is_fx_active(effect))

    def test_captured_touch_and_reverse_movement_render_without_changing_pitch(self):
        deck = self.engine.deck_a
        deck.seek(20000)
        deck.get_buffer(256)
        self.send("note_1_8_127")
        self.send("jog_1_10_negative")
        output = deck.get_buffer(256)
        self.assertTrue(np.any(output))
        self.assertLess(deck.position, 20000)
        self.assertEqual(deck.get_pitch(), 0)
        self.send("note_1_8_0")
        deck.get_buffer(256)
        self.assertFalse(deck.jogging)

    def test_captured_pad_releases_temporary_audition(self):
        deck = self.engine.deck_a
        deck.seek(1000)
        self.send("note_6_1_127")
        self.send("note_6_1_0")
        deck.get_buffer(256)
        self.assertEqual(deck.hotcues[1], 1000)
        self.send("note_6_1_127")
        deck.get_buffer(256)
        self.assertTrue(deck.playing)
        self.send("note_6_1_0")
        np.testing.assert_array_equal(deck.get_buffer(256), 0)
        self.assertFalse(deck.playing)
