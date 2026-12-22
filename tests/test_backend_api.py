"""Contrato ejecutable: solicitudes JSON contra el mismo backend que usa PyQt."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf

from audio.engine import AudioEngine
from backend.api import BackendAPI
from backend.service import BackendService
from protocol.framing import FrameDecoder, encode_message
from utils.hotcues import HotCueStore


class BackendApiTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pilldj-api-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        environment = patch.dict(
            os.environ, {"PILLDJ_LIBRARY_DB": str(self.root / "library.sqlite3")}
        )
        environment.start()
        self.addCleanup(environment.stop)
        self.path = self.root / "music.wav"
        sf.write(
            self.path, 0.01 * np.sin(2 * np.pi * 440 * np.arange(44100) / 44100), 44100
        )
        self.backend = BackendService(AudioEngine(), HotCueStore(self.root / "cues"))
        self.addCleanup(self.backend.close)
        self.api = BackendAPI(self.backend, "client-test")
        self.sequence = 0
        self.call("hello")

    def call(self, action, request_id=None, **values):
        self.sequence += 1
        message = {
            "version": 1,
            "session_id": "client-test",
            "request_id": request_id or str(self.sequence),
            "kind": "command",
            "payload": {"action": action, **values},
        }
        # La petición y la respuesta pasan realmente por el codec binario/JSON.
        request = FrameDecoder().feed(encode_message(message))[0]
        reply = self.api.handle(request)
        return FrameDecoder().feed(encode_message(reply))[0]

    def load(self):
        reply = self.call("load_track", deck="A", path=str(self.path))
        self.assertEqual(reply["kind"], "accepted")
        deadline = time.perf_counter() + 10
        while time.perf_counter() < deadline:
            self.backend.decks["A"].poll()
            state = self.call("get_state")["payload"]["decks"]["A"]
            if (
                state["track_id"] is not None
                and state["generation"] == reply["payload"]["generation"]
            ):
                return state
            time.sleep(0.01)
        self.fail("No se publicó la pista real")

    def test_hello_lists_only_implemented_commands_and_ack_limit(self):
        hello = self.call("hello")
        self.assertEqual(hello["kind"], "result")
        self.assertIn("get_state", hello["payload"]["commands"])
        self.assertIn("library_query", hello["payload"]["commands"])
        self.assertFalse(hello["payload"]["applied_ack"])

    def test_transport_ack_is_accepted_until_real_render_state_is_observed(self):
        state = self.load()
        reply = self.call(
            "transport",
            deck="A",
            operation="play",
            generation=state["generation"],
            track_id=state["track_id"],
        )
        self.assertEqual(reply["kind"], "accepted")
        before = self.call("get_state")["payload"]["decks"]["A"]
        self.assertTrue(before["requested_playing"])
        self.assertIsNone(before["rendered_playing"])
        output = self.backend.engine.deck_a.get_buffer(512)
        self.assertTrue(np.any(output))
        after = self.call("get_state")["payload"]["decks"]["A"]
        self.assertTrue(after["rendered_playing"])
        self.assertGreater(after["position_seconds"], 0)

    def test_repeated_load_request_does_not_start_a_second_generation(self):
        first = self.call(
            "load_track", request_id="repeat", deck="A", path=str(self.path)
        )
        second = self.call(
            "load_track", request_id="repeat", deck="A", path=str(self.path)
        )
        self.assertEqual(first, second)
        self.assertEqual(self.backend.decks["A"].generation, 1)
        conflict = self.call("get_state", request_id="repeat")
        self.assertEqual(conflict["kind"], "error")
        self.assertEqual(conflict["payload"]["code"], "request_id_conflict")

    def test_old_track_command_is_rejected_after_new_load(self):
        state = self.load()
        self.load()
        reply = self.call(
            "transport",
            deck="A",
            operation="cue",
            generation=state["generation"],
            track_id=state["track_id"],
        )
        self.assertEqual(reply["kind"], "error")
        self.assertEqual(reply["payload"]["code"], "stale_track")

    def test_channel_values_can_change_without_a_track_and_survive_load(self):
        for control, value in (
            ("gain", 0.8),
            ("high", 0.7),
            ("volume", 0.6),
            ("pitch", 2),
        ):
            reply = self.call("set_control", deck="A", control=control, value=value)
            self.assertEqual(reply["kind"], "accepted")
        self.load()
        state = self.call("get_state")["payload"]["decks"]["A"]["requested_controls"]
        self.assertAlmostEqual(state["volume"], 0.6)
        self.assertAlmostEqual(state["pitch"], 2)
        self.assertAlmostEqual(self.backend.engine.deck_a.gain_db, 7.2)

    def test_waveform_comes_from_loaded_samples_and_has_bounded_points(self):
        state = self.load()
        with patch.object(
            self.backend.engine.deck_a,
            "get_waveform_data",
            side_effect=AssertionError("No recorrer PCM en una solicitud"),
        ):
            reply = self.call(
                "get_waveform",
                deck="A",
                generation=state["generation"],
                track_id=state["track_id"],
                max_points=64,
            )
        self.assertEqual(reply["kind"], "result")
        values = reply["payload"]["values"]
        self.assertLessEqual(len(values), 64)
        self.assertGreater(max(values), 0)
        self.assertAlmostEqual(reply["payload"]["duration_seconds"], 1)

    def test_bad_values_missing_fields_and_unimplemented_commands_are_errors(self):
        requests = [
            ("set_control", {"deck": "A", "control": "gain", "value": 2}),
            ("set_control", {"deck": "A", "control": "volume", "value": True}),
            ("load_track", {"deck": "A", "path": "relative.wav"}),
            ("get_state", {"extra": 1}),
            ("library_unknown", {}),
            ("transport", {"deck": "A", "operation": "play"}),
        ]
        for action, values in requests:
            with self.subTest(action=action, values=values):
                self.assertEqual(self.call(action, **values)["kind"], "error")

    def test_request_history_is_bounded_and_cached_results_cannot_be_mutated(self):
        count = self.backend.settings["request_history_size"]
        for _ in range(count + 3):
            self.call("get_state")
        self.assertLessEqual(self.api.cached_requests, count)
        message = {
            "version": 1,
            "session_id": "client-test",
            "request_id": "copy-test",
            "kind": "command",
            "payload": {"action": "hello"},
        }
        first = self.api.handle(message)
        first["payload"]["commands"].clear()
        self.assertTrue(self.api.handle(message)["payload"]["commands"])

    def test_fx_commands_publish_real_state_and_keep_toggle_on_disconnect(self):
        self.assertIn("fx", self.call("hello")["payload"]["commands"])
        for values in (
            dict(operation="amount", deck="A", value=1),
            dict(operation="button", slot=0, pressed=True),
        ):
            self.assertEqual(self.call("fx", **values)["kind"], "accepted")
        state = self.call("get_state")["payload"]["fx"]
        self.assertIn("delay", state["selected"])
        self.assertEqual(state["amounts"]["A"], 1)
        self.api.disconnect()
        self.assertIn("delay", self.backend.fx.snapshot()["selected"])

    def test_navigation_context_belongs_to_connection_and_loads_real_catalog_path(self):
        self.backend.library.add_files([str(self.path)])
        published = self.call(
            "navigation",
            operation="publish",
            collection=[str(self.path)],
            mix=[],
            active="collection",
        )
        self.assertEqual(published["kind"], "accepted")
        selected = self.call(
            "navigation", operation="select", scope="collection", key=str(self.path)
        )
        self.assertEqual(selected["kind"], "accepted")
        loaded = self.call("navigation", operation="load", deck="A")
        self.assertEqual(loaded["payload"]["load"]["path"], str(self.path))
        self.api.disconnect()
        self.assertIsNone(self.call("get_state")["payload"]["navigation"]["owner"])

    def test_fx_hold_release_requires_current_token_and_cannot_release_mouse(self):
        self.call("fx", operation="mode", mode="hold")
        mouse = self.backend.fx.button(1, True, "mouse")
        first = self.call("fx", operation="button", slot=0, pressed=True)
        self.assertEqual(first["kind"], "accepted")
        old = first["payload"]["gesture_id"]
        newer = self.call("fx", operation="button", slot=0, pressed=True)
        self.call("fx", operation="button", slot=0, pressed=False, gesture_id=old)
        self.assertIn("delay", self.backend.fx.snapshot()["selected"])
        self.api.disconnect()
        self.assertEqual(self.backend.fx.snapshot()["selected"], ["reverb"])
        self.backend.fx.button(1, False, "mouse", mouse)
        self.assertNotEqual(old, newer["payload"]["gesture_id"])

    def test_jog_and_pad_tokens_are_scoped_to_connection_and_track(self):
        state = self.load()
        scope = dict(
            deck="A", generation=state["generation"], track_id=state["track_id"]
        )
        first = self.call("performance", operation="jog_begin", **scope)
        self.assertEqual(first["kind"], "accepted")
        token = first["payload"]["gesture_id"]
        self.call(
            "performance", operation="jog_move", turns=0.01, gesture_id=token, **scope
        )
        self.backend.engine.deck_a.get_buffer(256)
        self.assertTrue(self.backend.engine.deck_a.jogging)
        self.api.disconnect()
        self.backend.engine.deck_a.get_buffer(0)
        self.assertFalse(self.backend.engine.deck_a.jogging)
        self.load()
        stale = self.call("performance", operation="jog_begin", **scope)
        self.assertEqual(stale["payload"]["code"], "stale_track")

    def test_sampler_without_deck_track_and_async_error_are_observable(self):
        self.call("performance", deck="A", operation="bank", bank="sampler")
        self.assertEqual(
            self.call(
                "performance",
                deck="A",
                operation="load_sample",
                slot=0,
                path=str(self.path),
            )["kind"],
            "accepted",
        )
        deadline = time.perf_counter() + 5
        while (
            self.backend.engine.deck_a.sampler.samples[0] is None
            and time.perf_counter() < deadline
        ):
            time.sleep(0.01)
        pressed = self.call(
            "performance", deck="A", operation="pad_press", bank="sampler", slot=0
        )
        self.assertEqual(pressed["kind"], "accepted")
        output = self.backend.engine.deck_a.sampler.get_buffer(512)
        self.assertGreater(float(np.max(np.abs(output))), 0)
        self.call(
            "performance",
            deck="A",
            operation="load_sample",
            slot=1,
            path=str(self.root / "absent.wav"),
        )
        while time.perf_counter() < deadline:
            view = self.call("get_state")["payload"]["decks"]["A"]["performance"]
            if "1" in view["sample_errors"]:
                break
            time.sleep(0.01)
        self.assertIn("1", view["sample_errors"])

    def test_mixer_crossfade_and_sync_commands(self):
        hello = self.call("hello")
        self.assertIn("mixer", hello["payload"]["commands"])
        self.assertIn("sync", hello["payload"]["commands"])

        reply = self.call("mixer", control="crossfade", value=0.25)
        self.assertEqual(reply["kind"], "accepted")
        self.assertAlmostEqual(
            self.call("get_state")["payload"]["mixer"]["crossfade"], 0.25
        )

        bad = self.call("mixer", control="crossfade", value=2)
        self.assertEqual(bad["payload"]["code"], "bad_request")

        self.load()
        sync = self.call("sync", deck="A")
        self.assertEqual(sync["kind"], "accepted")
        self.assertEqual(sync["payload"]["deck"], "A")
        self.assertIn(
            self.call("get_state")["payload"]["decks"]["A"]["sync_status"],
            {None, "pending", "unavailable", "stale", "range", "tempo", "phase", "jog"},
        )

    def test_malformed_gestures_are_bad_requests_and_do_not_mutate_state(self):
        before = self.backend.fx.snapshot()
        for action, values in (
            ("fx", dict(operation="assign", slot=True, effect="delay")),
            ("fx", dict(operation="mode", mode=[])),
            ("fx", dict(operation="button", slot=0, pressed=False)),
            ("fx", dict(operation="button", slot=0, pressed=True, owner="mouse")),
            ("performance", dict(deck="A", operation="bank", bank=[])),
            (
                "performance",
                dict(deck="A", operation="pad_release", slot=0, gesture_id=None),
            ),
            (
                "performance",
                dict(deck="A", operation="loop", command="step", delta=True),
            ),
        ):
            with self.subTest(action=action, values=values):
                self.assertEqual(
                    self.call(action, **values)["payload"]["code"], "bad_request"
                )
        self.assertEqual(self.backend.fx.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
