"""I/O MIDI en hilo propio: puerto de prueba mido, no evidencia física."""

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import mido

from audio.engine import AudioEngine
from backend.controller_runtime import ControllerRuntime
from backend.service import BackendService
from controllers.manager import ControllerManager
from utils.hotcues import HotCueStore


class RecordingOutput(mido.ports.BaseOutput):
    def _open(self, **kwargs):
        self.messages = []
        self.send_thread_ids = []
        self.block_entered = None
        self.block_release = None
        self.fail_send = False
        self.close_thread_id = None

    def _send(self, message):
        self.send_thread_ids.append(threading.get_ident())
        if self.block_entered is not None:
            self.block_entered.set()
            self.block_release.wait(3)
        if self.fail_send:
            raise OSError("QA MIDI send failure")
        self.messages.append(message)

    def _close(self):
        self.close_thread_id = threading.get_ident()


class ControllerRuntimeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="pilldj-controller-runtime-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        environment = patch.dict(
            os.environ, {"PILLDJ_LIBRARY_DB": str(self.root / "library.sqlite3")}
        )
        environment.start()
        self.addCleanup(environment.stop)
        self.backend = BackendService(AudioEngine(), HotCueStore(self.root / "cues"))
        self.addCleanup(self.backend.close)
        self.manager = ControllerManager(lambda source, event: None)
        mapping = next(
            item
            for item in self.manager._mappings.values()
            if item.get("name") == "Hercules DJControl Inpulse 500"
        )
        self.port = RecordingOutput("QA recording output")
        self.manager.midi._outputs[self.port.name] = self.port
        self.manager._output_routes = [(self.port.name, mapping)]
        self.runtime = ControllerRuntime(self.backend, manager=self.manager)
        self.addCleanup(self.runtime.close)

    def wait(self, predicate):
        end = time.perf_counter() + 10
        while time.perf_counter() < end:
            if predicate():
                return
            time.sleep(0.005)
        self.fail("No llegó feedback real del procesador al puerto de prueba")

    def test_feedback_is_deduplicated_and_shutdown_off_runs_on_io_thread(self):
        self.runtime.start(discover=False)
        self.wait(lambda: len(self.port.messages) == 4)
        self.backend.fx.set_selected("delay", True)
        self.wait(
            lambda: any(
                message.note == 20 and message.velocity == 127
                for message in self.port.messages
            )
        )
        count = len(self.port.messages)
        time.sleep(self.runtime.settings["feedback_seconds"] * 3)
        self.assertEqual(len(self.port.messages), count)
        self.runtime.close()
        self.assertTrue(
            all(message.velocity == 0 for message in self.port.messages[-4:])
        )
        self.assertTrue(
            all(
                identifier == self.runtime.thread_id
                for identifier in self.port.send_thread_ids
            )
        )
        self.assertNotEqual(self.runtime.thread_id, self.backend.coordinator.thread_id)
        self.assertEqual(self.port.close_thread_id, self.runtime.thread_id)

    def test_blocked_midi_output_does_not_block_control_or_audio_owner(self):
        self.port.block_entered, self.port.block_release = (
            threading.Event(),
            threading.Event(),
        )
        self.runtime.start(discover=False)
        self.assertTrue(self.port.block_entered.wait(2))
        try:
            self.backend.decks["A"].set_gain(0.8)
            self.assertAlmostEqual(self.backend.engine.deck_a.gain_db, 7.2)
        finally:
            self.port.block_release.set()

    def test_output_failure_is_reported_without_claiming_sent_state(self):
        self.port.fail_send = True
        self.runtime.start(discover=False)
        self.wait(lambda: self.runtime.status()["last_error"] is not None)
        self.assertEqual(self.manager._feedback_sent, {})
        self.assertEqual(self.runtime.status()["output_ports"], [])

    def test_shutdown_failure_attempts_remaining_ports_and_is_not_silent(self):
        other = RecordingOutput("QA second output")
        self.manager.midi._outputs[other.name] = other
        self.runtime.start(discover=False)
        self.wait(lambda: len(self.port.messages) == 4)
        original_close = self.port._close
        with patch.object(self.port, "_close", side_effect=OSError("QA close failed")):
            with self.assertRaises(RuntimeError):
                self.runtime.close()
        self.assertEqual(other.close_thread_id, self.runtime.thread_id)
        self.assertIsNotNone(self.runtime.status()["last_error"])
        # El error ya se verificó; evitar repetirlo en los cleanups de este caso.
        self.runtime._close_error = None
        original_close()
