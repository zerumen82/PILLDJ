import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtCore import QEvent, QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from audio.deck import AudioTrack
from audio.engine import AudioEngine
from ui.main_window import MainWindow


class JogUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow(AudioEngine())
        self.addCleanup(self.window.close)
        self.window.show()
        self.a = self.window.deck_a_widget
        data = np.tile(np.linspace(-0.2, 0.2, 44100, dtype="float32"), (2, 1))
        self.a.deck.load_track(AudioTrack(data, "jog-ui-fixture.wav"))
        self.a.deck.seek(22050)
        self.a.deck.get_buffer(256)

    def test_drag_across_angle_wrap_moves_a_small_distance(self):
        jog = self.a.jog
        center = jog.rect().center()
        QTest.mousePress(jog, Qt.MouseButton.LeftButton, pos=center + QPoint(-60, 1))
        QTest.mouseMove(jog, center + QPoint(-60, -1))
        self.a.deck.get_buffer(256)
        self.assertGreater(self.a.deck.position, 22050)
        self.assertLess(self.a.deck.position, 23050)
        QTest.mouseRelease(jog, Qt.MouseButton.LeftButton)

    def test_deactivation_releases_mouse_and_preserves_midi_gesture(self):
        self.a.deck.play()
        self.a._on_jog_press()
        self.a._on_jog_turn(-0.02)
        self.a.deck.get_buffer(256)
        self.assertTrue(self.a.deck.jogging)
        self.app.sendEvent(self.window, QEvent(QEvent.Type.WindowDeactivate))
        self.a.deck.get_buffer(256)
        self.assertFalse(self.a.deck.jogging)
        self.assertTrue(self.a.deck.playing)
        self.a.handle_jog("test", {"action": "jog_touch", "pressed": True})
        self.a.deck.get_buffer(256)
        self.app.sendEvent(self.window, QEvent(QEvent.Type.WindowDeactivate))
        self.a.deck.get_buffer(256)
        self.assertTrue(self.a.deck.jogging)
        self.a.handle_jog("test", {"action": "jog_touch", "pressed": False})
        self.a.deck.get_buffer(256)
        self.assertFalse(self.a.deck.jogging)

    def test_cd_mode_does_not_alter_the_pitch_slider(self):
        original = self.a.pitch_slider.value()
        self.a.vinyl_button.setChecked(False)
        self.a.deck.play()
        self.a._on_jog_press()
        self.a._on_jog_turn(0.2)
        self.a.deck.get_buffer(256)
        self.assertGreater(self.a.deck.position, 22050 + 256)
        self.a._on_jog_release()
        self.assertEqual(self.a.pitch_slider.value(), original)
        self.assertEqual(self.a.vinyl_button.text(), "CD")
