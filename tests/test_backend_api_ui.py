"""El API y los mandos Qt comparten el mismo estado, incluso durante una carga."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import soundfile as sf
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from audio.engine import AudioEngine
from backend.api import BackendAPI
from backend.controller import ControllerBridge
from ui.main_window import MainWindow
from utils.hotcues import HotCueStore


class BackendApiUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pilldj-api-ui-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        environment = patch.dict(
            os.environ, {"PILLDJ_LIBRARY_DB": str(self.root / "library.sqlite3")}
        )
        environment.start()
        self.addCleanup(environment.stop)
        self.window = MainWindow(AudioEngine(), HotCueStore(self.root / "cues"))
        self.addCleanup(self.window.close)
        self.api = BackendAPI(self.window.backend, "ui-client")
        self.sequence = 0
        self.call("hello")

    def call(self, action, **values):
        self.sequence += 1
        return self.api.handle(
            {
                "version": 1,
                "session_id": "ui-client",
                "request_id": str(self.sequence),
                "kind": "command",
                "payload": {"action": action, **values},
            }
        )

    def test_api_control_updates_are_reflected_without_signals_overwriting_them(self):
        a = self.window.deck_a_widget
        for name, value in (
            ("gain", 0.73),
            ("high", 0.8),
            ("mid", 0.2),
            ("low", 0.1),
            ("volume", 0.67),
            ("pitch", 2),
        ):
            self.assertEqual(
                self.call("set_control", deck="A", control=name, value=value)["kind"],
                "accepted",
            )
        a._poll()
        self.assertAlmostEqual(a.gain_knob.get_value(), 0.73)
        self.assertAlmostEqual(a.high_knob.get_value(), 0.8)
        self.assertAlmostEqual(a.mid_knob.get_value(), 0.2)
        self.assertAlmostEqual(a.bass_knob.get_value(), 0.1)
        self.assertEqual(a.volume_slider.value(), 67)
        self.assertEqual(a.pitch_slider.value(), 200)
        self.assertAlmostEqual(a.deck.get_pitch(), 2)

    def test_remote_fx_and_pad_bank_reflect_and_focus_only_releases_mouse(self):
        self.call("fx", operation="mode", mode="hold")
        self.call("fx", operation="assign", slot=0, effect="flanger")
        self.call("fx", operation="amount", deck="A", value=0.85)
        self.call("fx", operation="button", slot=0, pressed=True)
        self.call("performance", deck="A", operation="bank", bank="sampler")
        self.call("performance", deck="A", operation="modes", vinyl=False, slip=True)
        self.window._update_audio_status()
        a = self.window.deck_a_widget
        a._poll()
        rack = self.window.mixer_widget.fx_rack
        self.assertEqual(rack.assignment_combos[0].currentData(), "flanger")
        self.assertTrue(rack.slot_buttons[0].isChecked())
        self.assertAlmostEqual(a.filter_knob.get_value(), 0.85)
        self.assertTrue(a.performance_pads.bank_buttons["sampler"].isChecked())
        self.assertFalse(a.vinyl_button.isChecked())
        self.assertTrue(a.slip_button.isChecked())
        self.window.backend.fx.button(1, True, "mouse")
        self.app.sendEvent(self.window, QEvent(QEvent.Type.WindowDeactivate))
        self.assertEqual(self.window.backend.fx.snapshot()["selected"], ["flanger"])

    def test_api_load_shows_progress_and_latest_gain_wins_when_audio_is_published(self):
        path = self.root / "track.wav"
        sf.write(path, np.zeros(44100, np.float32), 44100)
        self.call("set_control", deck="A", control="gain", value=0.2)
        self.assertEqual(
            self.call("load_track", deck="A", path=str(path))["kind"], "accepted"
        )
        a = self.window.deck_a_widget
        # La notificación llega por una señal Qt encolada desde el coordinador.
        self.app.processEvents()
        self.assertIn(path.name, a.file_label.text())
        self.call("set_control", deck="A", control="gain", value=0.8)
        deadline = time.perf_counter() + 10
        while (
            a.deck.filename != str(path)
            or a.file_label.toolTip() != str(path)
            or a.gain_knob.get_value() != 0.8
        ) and time.perf_counter() < deadline:
            QTest.qWait(10)
        self.assertEqual(a.deck.filename, str(path))
        self.assertAlmostEqual(a.gain_knob.get_value(), 0.8)
        self.assertAlmostEqual(a.deck.gain_db, 7.2)

    def test_api_mix_reorder_preserves_selected_id_filter_and_manual_order(self):
        library = self.window.library
        service = self.window.backend.library
        deadline = time.perf_counter() + 5
        while not service.snapshot()["mix_ready"] and time.perf_counter() < deadline:
            QTest.qWait(10)
        path = self.root / "one.wav"
        sf.write(path, np.zeros(4410), 44100)
        revision = service.snapshot()["mix_revision"]
        self.assertEqual(
            self.call(
                "library",
                operation="mix_add",
                paths=[str(path)] * 3,
                mix_revision=revision,
            )["kind"],
            "accepted",
        )
        library._receive()
        work = library.workspace
        work.tabs.setCurrentIndex(2)
        library.search.setText("one.wav")
        work.mix_view.setCurrentIndex(work.mix_proxy.index(1, 0))
        selected_id = work.mix_model.rows[1]["id"]
        reply = self.call(
            "library",
            operation="mix_move",
            ids=[selected_id],
            destination=0,
            mix_revision=work._mix_revision,
        )
        self.assertEqual(reply["kind"], "accepted")
        library._receive()
        self.assertEqual(work.mix_model.rows[0]["id"], selected_id)
        selected = work.mix_view.currentIndex()
        self.assertTrue(selected.isValid())
        source_row = work.mix_proxy.mapToSource(selected).row()
        self.assertEqual(work.mix_model.rows[source_row]["id"], selected_id)
        self.assertEqual(library.search.text(), "one.wav")
        self.assertEqual(work.mix_proxy.rowCount(), 3)

    def test_controller_browse_then_load_keeps_sorted_selection_while_qt_is_paused(
        self,
    ):
        library = self.window.library
        paths = [str(self.root / name) for name in ("one.wav", "two.wav")]
        for path in paths:
            sf.write(path, np.full(4410, 0.01, np.float32), 44100)
        library.add_files(paths)
        library.search.setText(".wav")
        library.view.sortByColumn(0, Qt.SortOrder.DescendingOrder)
        library.view.setCurrentIndex(library.proxy.index(0, 0))
        self.assertEqual(
            self.window.backend.navigation.snapshot()["collection_selected"], paths[1]
        )
        bridge = ControllerBridge(self.window.backend)
        bridge("midi:qa-semantic", dict(action="browse", delta=1))
        bridge("midi:qa-semantic", dict(action="load", deck="B"))
        self.window.backend.coordinator.call(lambda: None)
        self.assertEqual(self.window.backend.decks["B"].load_request[1], paths[0])
        # La vista todavía conserva el índice viejo hasta reflejar el backend.
        library._receive()
        self.assertEqual(
            library.view.currentIndex().siblingAtColumn(0).data(256), paths[0]
        )
        self.assertEqual(
            self.window.backend.navigation.snapshot()["collection_selected"], paths[0]
        )

    def test_late_queued_load_notification_cannot_restore_loading_label(self):
        path = self.root / "late-notification.wav"
        sf.write(path, np.zeros(4410), 44100)
        self.call("load_track", deck="B", path=str(path))
        service = self.window.backend.decks["B"]
        deadline = time.perf_counter() + 10
        while (
            service.snapshot()["load"]["phase"] != "ready"
            and time.perf_counter() < deadline
        ):
            time.sleep(0.01)  # No despachar la notificación Qt de inicio.
        self.assertEqual(service.snapshot()["load"]["phase"], "ready")
        widget = self.window.deck_b_widget
        widget._receive_results()
        self.assertEqual(widget.file_label.text(), path.name)
        self.app.processEvents()
        self.assertEqual(widget.file_label.text(), path.name)


if __name__ == "__main__":
    unittest.main()
