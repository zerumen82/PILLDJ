"""Biblioteca real: geometría, gestos y modelos compartidos con la consola."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import soundfile as sf
from PyQt6.QtCore import QPoint, QSettings, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from audio.engine import AudioEngine
from ui.layout import LayoutManager
from ui.main_window import MainWindow
from utils.hotcues import HotCueStore


class LibraryOverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pilldj-overlay-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        environment = patch.dict(
            os.environ, {"PILLDJ_LIBRARY_DB": str(self.root / "library.sqlite3")}
        )
        environment.start()
        self.addCleanup(environment.stop)
        self.window = MainWindow(
            AudioEngine(), cue_store=HotCueStore(self.root / "cues")
        )
        self.addCleanup(self.window.close)
        self.window.resize(1600, 900)
        self.window.show()
        self.window.activateWindow()
        QTest.qWait(50)

    def geometry(self):
        widgets = [self.window.deck_a_widget, self.window.deck_b_widget]
        widgets += [self.window.mixer_widget, self.window.crossfader]
        for deck in (self.window.deck_a_widget, self.window.deck_b_widget):
            widgets += [deck.jog, deck.waveform, deck.gain_knob, deck.high_knob]
            widgets += [deck.mid_knob, deck.bass_knob, *deck.performance_pads.pads]
        return [
            (widget.mapTo(self.window, QPoint()), widget.size()) for widget in widgets
        ]

    def test_expanding_preserves_console_geometry_and_increases_table_capacity(self):
        before = self.geometry()
        sizes = self.window.main_splitter.sizes()
        height = self.window.library.view.viewport().height()
        for _ in range(3):
            self.window.show_library()
            QTest.qWait(20)
            self.assertTrue(self.window.library_overlay.isVisible())
            self.assertEqual(self.geometry(), before)
            self.assertGreater(self.window.library.view.viewport().height(), height * 2)
            self.window.hide_library()
            QTest.qWait(20)
            self.assertEqual(self.geometry(), before)
            self.assertEqual(self.window.main_splitter.sizes(), sizes)

    def test_mix_search_selection_and_models_survive_expand_and_close(self):
        library = self.window.library
        work = library.workspace
        deadline = time.perf_counter() + 3
        while not work.mix_ready and time.perf_counter() < deadline:
            QTest.qWait(10)
        self.assertTrue(work.mix_ready)
        paths = []
        for name in ("one.wav", "two.wav"):
            path = self.root / name
            sf.write(path, np.zeros(4410, np.float32), 44100)
            paths.append(str(path))
        work.mix_model.add_paths([paths[0], paths[1], paths[0]])
        work.tabs.setCurrentIndex(2)
        library.search.setText("one.wav")
        selected = work.mix_proxy.index(1, 0)
        work.mix_view.setCurrentIndex(selected)
        ids = [row["id"] for row in work.mix_model.rows]
        model = work.mix_view.model()
        self.window.show_library()
        self.window.hide_library()
        self.assertIs(work.mix_view.model(), model)
        self.assertEqual(work.mix_view.currentIndex(), selected)
        self.assertEqual(library.search.text(), "one.wav")
        self.assertEqual([row["id"] for row in work.mix_model.rows], ids)

    def test_escape_clears_search_then_closes_and_menu_opens_requested_tab(self):
        self.window.file_actions["mix"].trigger()
        self.app.processEvents()
        self.assertTrue(self.window.library_overlay.isVisible())
        self.assertEqual(self.window.library.workspace.tabs.currentIndex(), 2)
        self.window.library.search.setText("song")
        QTest.keyClick(self.window.library.search, Qt.Key.Key_Escape)
        self.assertEqual(self.window.library.search.text(), "")
        self.assertTrue(self.window.library_overlay.isVisible())
        QTest.keyClick(self.window.library.search, Qt.Key.Key_Escape)
        self.assertFalse(self.window.library_overlay.isVisible())

    def test_open_releases_mouse_cue_but_retains_a_held_controller_cue(self):
        deck = self.window.deck_a_widget
        path = self.root / "cue.wav"
        sf.write(path, np.full(4410, 0.01, np.float32), 44100)
        deck.deck.load(str(path))
        deck.deck.get_buffer(0)
        deck.performance_pads.pads[0].click()
        deck.deck.get_buffer(0)
        QTest.mousePress(deck.performance_pads.pads[0], Qt.MouseButton.LeftButton)
        deck.deck.get_buffer(128)
        self.assertTrue(deck.deck.auditioning)
        self.window.show_library()
        deck.deck.get_buffer(128)
        self.assertFalse(deck.deck.auditioning)
        self.window.hide_library()
        deck.performance_pads.handle_controller("physical-test", 0, True)
        deck.deck.get_buffer(128)
        self.assertTrue(deck.deck.auditioning)
        self.window.show_library()
        deck.deck.get_buffer(128)
        self.assertTrue(deck.deck.auditioning)
        deck.performance_pads.handle_controller("physical-test", 0, False)
        deck.deck.get_buffer(128)
        self.assertFalse(deck.deck.auditioning)

    def test_layer_intercepts_clicks_above_covered_pads(self):
        pad = self.window.deck_a_widget.performance_pads.pads[0]
        self.window.show_library()
        self.app.processEvents()
        target = self.app.widgetAt(pad.mapToGlobal(pad.rect().center()))
        self.assertIsNotNone(target)
        overlay = self.window.library_overlay
        self.assertTrue(target is overlay or overlay.isAncestorOf(target))

    def test_close_after_load_preference_survives_layout_restore(self):
        settings = QSettings(str(self.root / "layout.ini"), QSettings.Format.IniFormat)
        manager = LayoutManager(settings=settings)
        self.window.library_overlay.close_after_load.setChecked(True)
        self.window.show_library()
        manager.save(self.window)
        self.window.hide_library()
        self.window.library_overlay.close_after_load.setChecked(False)
        manager.restore(self.window)
        self.assertTrue(self.window.library_overlay.close_after_load.isChecked())
        self.assertFalse(self.window.library_overlay.isVisible())

    def test_resize_with_layer_open_keeps_it_inside_window_and_restores_console(self):
        self.window.show_library()
        self.window.resize(1280, 720)
        QTest.qWait(30)
        overlay = self.window.library_overlay
        self.assertTrue(self.window.centralWidget().rect().contains(overlay.geometry()))
        self.assertEqual(self.window.width(), 1280)
        before_close = self.geometry()
        self.window.hide_library()
        QTest.qWait(30)
        self.assertEqual(self.geometry(), before_close)

    def test_escape_closes_an_open_menu_before_the_library(self):
        self.window.show_library()
        menu = self.window.library.options_menu
        menu.popup(self.window.library.options_button.mapToGlobal(QPoint()))
        QTest.qWait(20)
        QTest.keyClick(menu, Qt.Key.Key_Escape)
        self.assertFalse(menu.isVisible())
        self.assertTrue(self.window.library_overlay.isVisible())

    def test_keyboard_shortcut_toggles_the_layer_without_resizing(self):
        before = self.geometry()
        QTest.keyClick(self.window, Qt.Key.Key_L, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(self.window.library_overlay.isVisible())
        QTest.keyClick(
            self.window.library.search,
            Qt.Key.Key_L,
            Qt.KeyboardModifier.ControlModifier,
        )
        self.assertFalse(self.window.library_overlay.isVisible())
        self.assertEqual(self.geometry(), before)


if __name__ == "__main__":
    unittest.main()
