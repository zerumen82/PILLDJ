import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import soundfile as sf
from PyQt6.QtCore import QPoint, QPointF, QSettings, Qt
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from audio.engine import AudioEngine
from ui.layout import LayoutManager
from ui.main_window import MainWindow


class PerformanceBanksUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="pilldj-banks-")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "sample.wav"
        seconds = np.arange(44100) / 44100
        sf.write(self.path, 0.1 * np.sin(2 * np.pi * 440 * seconds), 44100)
        self.window = MainWindow(AudioEngine())
        self.addCleanup(self.window.close)
        self.a = self.window.deck_a_widget
        self.a.deck.load(str(self.path))
        self.a.deck.get_buffer(0)
        self.a.deck.set_beat_times(np.arange(0, 1, 0.1))
        self.panel = self.a.performance_pads
        self.window.showMaximized()
        self.app.processEvents()

    def test_four_bank_selectors_change_mode_without_erasing_hotcues(self):
        self.panel.pads[0].click()
        self.a.deck.get_buffer(0)
        for bank in ("loop", "slicer", "sampler", "hotcue"):
            self.panel.bank_buttons[bank].click()
            self.assertEqual(self.panel.bank, bank)
            self.assertTrue(self.panel.bank_buttons[bank].isChecked())
        self.assertEqual(self.a.deck.hotcues[0], 0)

    def test_autoloop_encoder_is_separate_from_banks_and_wheel_does_not_press(self):
        encoder = self.a.autoloop_encoder
        for bank in ("loop", "slicer", "sampler", "hotcue"):
            self.panel.set_bank(bank)
            self.assertTrue(encoder.isVisible())
            self.assertTrue(self.panel.loop_in_button.isVisible())
        event = QWheelEvent(
            QPointF(5, 5),
            QPointF(5, 5),
            QPoint(),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        self.app.sendEvent(encoder, event)
        self.a.deck.get_buffer(0)
        self.assertEqual(self.a.deck.autoloop_beats, 8)
        self.assertIsNone(self.a.deck.loop_region)
        encoder.step_by(-2)
        self.a.deck.get_buffer(0)
        QTest.mouseClick(encoder, Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(0)
        self.assertEqual(self.a.deck.loop_length_beats, 2)
        QTest.mouseClick(encoder, Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(0)
        self.assertIsNone(self.a.deck.loop_region)

    def test_dragging_encoder_changes_size_without_toggling_loop(self):
        encoder = self.a.autoloop_encoder
        center = encoder.rect().center()
        QTest.mousePress(encoder, Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseMove(encoder, center - QPoint(0, 20))
        QTest.mouseRelease(
            encoder, Qt.MouseButton.LeftButton, pos=center - QPoint(0, 20)
        )
        self.a.deck.get_buffer(0)
        self.assertGreater(self.a.deck.autoloop_beats, 4)
        self.assertIsNone(self.a.deck.loop_region)

    def test_last_auto_loop_size_restores_per_deck_without_reactivating_old_loop(self):
        settings = QSettings(
            str(Path(self.directory.name) / "auto.ini"), QSettings.Format.IniFormat
        )
        layout = LayoutManager(settings=settings)
        self.a.deck.set_autoloop_beats(8)
        self.window.deck_b_widget.deck.set_autoloop_beats(16)
        for deck in (self.a.deck, self.window.deck_b_widget.deck):
            deck.get_buffer(0)
        layout.save(self.window)
        other = MainWindow(AudioEngine())
        self.addCleanup(other.close)
        layout.restore(other)
        other.engine.deck_a.get_buffer(0)
        other.engine.deck_b.get_buffer(0)
        self.assertEqual(other.engine.deck_a.autoloop_beats, 8)
        self.assertEqual(other.engine.deck_b.autoloop_beats, 16)
        self.assertIsNone(other.engine.deck_a.loop_region)

    def test_loop_roll_pad_holds_and_release_restores_timeline(self):
        self.a.deck.play()
        self.a.deck.get_buffer(0)
        self.panel.set_bank("loop")
        QTest.mousePress(self.panel.pads[3], Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(1024)
        self.assertTrue(self.a.deck.rolling)
        self.assertIsNone(self.a.deck.loop_region)
        self.panel.refresh()
        self.assertNotIn("puntos guardados", self.panel.context_label.text())
        QTest.mouseRelease(self.panel.pads[3], Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(0)
        self.assertFalse(self.a.deck.rolling)
        self.assertEqual(self.a.deck.get_position_frames(), 1024)

    def test_loop_backlight_tracks_available_active_and_unavailable_regions(self):
        self.panel.set_bank("loop")
        pad = self.panel.pads[3]
        self.assertEqual(pad.illumination_state(), "backlit")
        self.assertEqual(pad.property("accentKey"), "bank_loop")
        self.assertEqual(self.panel.pads[-1].illumination_state(), "backlit")
        self.a.deck.play()
        self.a.deck.get_buffer(0)
        self.panel.refresh()
        QTest.mousePress(pad, Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(1024)
        self.panel.refresh()
        self.assertEqual(pad.illumination_state(), "active")
        QTest.mouseRelease(pad, Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(0)
        self.panel.refresh()
        self.assertEqual(pad.illumination_state(), "ready")

    def test_slicer_backlight_requires_playback_and_follows_real_gesture(self):
        self.panel.set_bank("slicer")
        pad = self.panel.pads[2]
        self.assertEqual(pad.property("accentKey"), "bank_slicer")
        self.assertEqual(pad.illumination_state(), "backlit")
        self.assertFalse(pad.isEnabled())
        self.a.deck.play()
        self.a.deck.get_buffer(0)
        self.panel.refresh()
        self.assertEqual(pad.illumination_state(), "ready")
        QTest.mousePress(pad, Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(1024)
        self.panel.refresh()
        self.assertEqual(pad.illumination_state(), "active")
        QTest.mouseRelease(pad, Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(0)
        self.panel.refresh()
        self.assertEqual(pad.illumination_state(), "ready")
        self.a.deck.pause()
        self.a.deck.get_buffer(0)
        self.panel.refresh()
        self.assertEqual(pad.illumination_state(), "backlit")
        self.assertFalse(pad.isEnabled())

    def test_slicer_backlight_turns_off_during_stationary_jog(self):
        self.a.deck.play()
        self.a.deck.get_buffer(0)
        self.panel.set_bank("slicer")
        self.assertEqual(self.panel.pads[0].illumination_state(), "ready")
        token = self.a.deck.jog_begin("vinyl")
        self.a.deck.get_buffer(1)
        self.panel.refresh()
        self.assertEqual(self.panel.pads[0].illumination_state(), "backlit")
        self.assertFalse(self.panel.pads[0].isEnabled())
        self.a.deck.jog_release(token)
        self.a.deck.get_buffer(0)
        self.panel.refresh()
        self.assertEqual(self.panel.pads[0].illumination_state(), "ready")

    def test_switching_bank_or_losing_focus_releases_real_roll(self):
        self.a.deck.play()
        self.a.deck.get_buffer(0)
        self.panel.set_bank("loop")
        QTest.mousePress(self.panel.pads[3], Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(100)
        self.assertTrue(self.a.deck.rolling)
        self.panel.set_bank("hotcue")
        self.a.deck.get_buffer(0)
        self.assertFalse(self.a.deck.rolling)
        self.assertEqual(self.a.deck.get_position_frames(), 100)

    def test_manual_loop_out_becomes_available_after_moving_past_in_without_grid(self):
        self.a.deck.set_beat_times([])
        self.a.deck.play()
        self.a.deck.get_buffer(0)
        self.panel.set_bank("loop")
        self.panel.loop_in_button.click()
        self.a.deck.get_buffer(0)
        self.panel.refresh()
        self.assertFalse(self.panel.loop_out_button.isEnabled())
        self.a.deck.get_buffer(1024)
        self.panel.refresh()
        self.assertTrue(self.panel.loop_out_button.isEnabled())

    def test_changing_bank_releases_slicer_and_restores_timeline(self):
        self.a.deck.play()
        self.a.deck.get_buffer(0)
        self.panel.set_bank("slicer")
        QTest.mousePress(self.panel.pads[2], Qt.MouseButton.LeftButton)
        self.a.deck.get_buffer(1024)
        self.assertTrue(self.a.deck.slicing)
        self.panel.set_bank("hotcue")
        self.a.deck.get_buffer(0)
        self.assertFalse(self.a.deck.slicing)
        self.assertEqual(self.a.deck.get_position_frames(), 1024)

    def test_sampler_loads_in_worker_then_pad_reaches_real_master(self):
        self.panel.set_bank("sampler")
        self.panel.load_sample(0, str(self.path))
        deadline = time.monotonic() + 5
        while self.a.deck.sampler.samples[0] is None and time.monotonic() < deadline:
            self.panel.refresh()
            self.app.processEvents()
            time.sleep(0.01)
        self.assertIsNotNone(self.a.deck.sampler.samples[0])
        self.panel.refresh()
        self.assertEqual(self.panel.pads[0].illumination_state(), "ready")
        self.assertEqual(self.panel.pads[1].illumination_state(), "off")
        self.panel.pads[0].click()
        self.window.engine._running = True
        output = np.zeros((1024, 2), np.float32)
        self.window.engine._callback(output, 1024, None, None)
        self.assertGreater(float(np.max(np.abs(output))), 0.01)
        self.panel.refresh()
        self.assertEqual(self.panel.pads[0].illumination_state(), "active")
        self.panel.sampler_stop_button.click()
        self.window.engine._callback(output, 1024, None, None)
        np.testing.assert_array_equal(output, 0)
        self.panel.refresh()
        self.assertEqual(self.panel.pads[0].illumination_state(), "ready")
