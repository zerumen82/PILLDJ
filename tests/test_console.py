import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import soundfile as sf
from PyQt6.QtCore import QPoint, QSettings, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from audio.engine import AudioEngine
from audio.stems import StemBank
from ui.controls import Knob
from ui.layout import LayoutManager
from ui.library import LibraryWidget
from ui.main_window import MainWindow


class ConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="pilldj-console-")
        self.addCleanup(self.directory.cleanup)
        self.paths = [
            str(Path(self.directory.name) / name) for name in ("z.wav", "a.wav")
        ]
        for path in self.paths:
            sf.write(path, np.full((4410, 2), 0.1, np.float32), 44100)

    def test_filter_and_sort_preserve_the_path_loaded_into_b(self):
        loaded = []
        library = LibraryWidget(lambda path, deck: loaded.append((path, deck)))
        self.addCleanup(library.close_worker)
        library.add_files(self.paths)
        library.view.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        library.search.setText("z.wav")
        self.app.processEvents()
        self.assertEqual(library.proxy.rowCount(), 1)
        library.view.setCurrentIndex(library.proxy.index(0, 0))
        library.load_selected("B")
        self.assertEqual(loaded, [(str(Path(self.paths[0]).resolve()), "B")])
        library.search.clear()
        self.app.processEvents()
        self.assertEqual(library.proxy.rowCount(), 2)

    def test_file_information_is_real_and_duplicates_are_not_added(self):
        library = LibraryWidget(lambda path, deck: None)
        self.addCleanup(library.close_worker)
        library.add_files(self.paths + self.paths)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            self.app.processEvents()
            if all(entry.duration is not None for entry in library.entries.values()):
                break
            time.sleep(0.01)
        self.assertEqual(len(library.entries), 2)
        self.assertTrue(
            all(abs(e.duration - 0.1) < 1e-6 for e in library.entries.values())
        )

    def test_manual_controls_use_the_correct_deck_and_waveform_position(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        a = window.deck_a_widget
        a.deck.load(self.paths[0])
        a.gain_knob.set_value(0.75)
        a.bass_knob.set_value(0.75)
        self.assertGreater(a.deck.gain_db, 0)
        self.assertEqual(a.deck.effects.eq.low_db, 12)
        self.assertEqual(window.engine.deck_b.effects.eq.low_db, 0)
        a.filter_knob.set_value(0.1)
        self.assertLess(a.deck.effects.lpf.cutoff, 20000)
        a.deck.play()
        a.deck.get_buffer(1024)
        a._poll()
        self.assertAlmostEqual(a.waveform.position, 1024 / 44100)
        self.assertGreater(a.meter.dbfs, -float("inf"))

    def test_loading_new_track_obeys_current_channel_controls_even_after_stems(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        a = window.deck_a_widget
        a.deck.load(self.paths[0])
        a._display_track()
        a.deck.attach_stems(StemBank(np.stack([a.deck.audio_data / 4] * 4)))
        a.eq_modes_changed.emit()
        combo = window.mixer_widget.eq_mode_combos["A"]
        combo.setCurrentIndex(combo.findData("stems"))
        a.high_knob.set_value(0.75)
        a.mid_knob.set_value(0.25)
        a.bass_knob.set_value(0.1)
        a.gain_knob.set_value(0.7)
        a.volume_slider.setValue(73)
        a.pitch_slider.setValue(200)
        a.filter_knob.set_value(0.15)
        gain, pitch, volume = a.deck.gain_db, a.deck.pitch, a.deck.volume
        cutoff = a.deck.effects.lpf.cutoff
        a.deck.load(self.paths[1])
        a._display_track()
        a.deck.get_buffer(0)
        self.assertAlmostEqual(a.deck.effects.eq.high_db, 12)
        self.assertAlmostEqual(a.deck.effects.eq.mid_db, -12)
        self.assertAlmostEqual(a.deck.effects.eq.low_db, -19.2)
        self.assertEqual(
            (a.deck.gain_db, a.deck.pitch, a.deck.volume), (gain, pitch, volume)
        )
        self.assertEqual(a.deck.effects.lpf.cutoff, cutoff)
        self.assertEqual(combo.currentData(), "traditional")
        self.assertEqual(a.high_knob.get_value(), 0.75)
        self.assertEqual(a.bass_knob.get_value(), 0.1)

    def test_console_fits_a_1280_by_720_window(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        window.resize(1280, 720)
        window.show()
        self.app.processEvents()
        self.assertLessEqual(window.minimumSizeHint().width(), 1280)
        self.assertLessEqual(window.minimumSizeHint().height(), 720)
        self.assertLessEqual(window.height(), 720)
        for widget in (window.deck_a_widget, window.mixer_widget, window.deck_b_widget):
            self.assertTrue(widget.isVisible())
            self.assertGreater(widget.width(), 100)

    def test_eq_mode_controls_and_crossfader_ui_are_connected(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        mixer = window.mixer_widget
        mixer.eq_mode_combo.setCurrentIndex(mixer.eq_mode_combo.findData("four_band"))
        a = window.deck_a_widget
        a.mid_knob.set_value(0.75)
        a.mid2_knob.set_value(0.25)
        self.assertEqual(a.deck.effects.eq.low_mid_db, 12)
        self.assertEqual(a.deck.effects.eq.high_mid_db, -12)
        self.assertEqual(window.engine.deck_b.effects.eq.low_mid_db, 0)
        mixer.setup_button.click()
        mixer.advanced_tabs.setCurrentIndex(
            next(
                index
                for index in range(mixer.advanced_tabs.count())
                if mixer.advanced_tabs.tabText(index) == "EQ adicional"
            )
        )
        self.app.processEvents()
        self.assertTrue(a.mid2_knob.isVisible())
        self.assertTrue(a.mid2_knob.isEnabled())
        self.assertEqual(mixer.auxiliary_functions["A"].text(), "MEDIO ALTO")
        mixer.curve_combo.setCurrentIndex(mixer.curve_combo.findData("scratch"))
        mixer.reverse_checkbox.setChecked(True)
        self.assertEqual(window.engine.mixer.curve, "scratch")
        self.assertTrue(window.engine.mixer.reverse)
        mixer.eq_mode_combo.setCurrentIndex(mixer.eq_mode_combo.findData("traditional"))
        self.assertEqual(a.mid2_knob.window(), mixer.advanced)
        self.assertFalse(a.mid2_knob.isEnabled())
        self.assertTrue(a.mid2_knob.isVisible())
        self.assertEqual(
            mixer.auxiliary_functions["A"].text(), "No se usa en este modo"
        )
        self.assertEqual(a.deck.effects.eq.mid_db, 12)

    def test_all_eq_modes_keep_the_same_eight_physical_knobs_and_geometry(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        mixer = window.mixer_widget
        for widget in (window.deck_a_widget, window.deck_b_widget):
            widget.deck.load(self.paths[0])
            widget.deck.attach_stems(
                StemBank(np.stack([widget.deck.audio_data / 4] * 4))
            )
            widget.eq_modes_changed.emit()
        window.resize(1280, 720)
        window.show()
        QTest.qWait(200)
        controls = [
            getattr(widget, attribute)
            for widget in (window.deck_a_widget, window.deck_b_widget)
            for attribute in ("gain_knob", "high_knob", "mid_knob", "bass_knob")
        ]

        def geometry():
            return [(knob.mapTo(mixer, QPoint()), knob.size()) for knob in controls]

        baseline = geometry()
        baseline_window_size = window.size()
        for deck_name in ("A", "B"):
            combo = mixer.eq_mode_combos[deck_name]
            for mode in (
                "four_band",
                "isolator",
                "ezremix",
                "modern",
                "stems",
                "traditional",
            ):
                with self.subTest(deck=deck_name, mode=mode):
                    combo.setCurrentIndex(combo.findData(mode))
                    QTest.qWait(30)
                    self.assertTrue(all(knob.isVisible() for knob in controls))
                    self.assertEqual(geometry(), baseline)
                    self.assertEqual(window.size(), baseline_window_size)
                    visible = [
                        knob
                        for knob in mixer.findChildren(Knob)
                        if knob.isVisible()
                        and knob.window() is window
                        and knob not in mixer.fx_rack.amount_knobs.values()
                    ]
                    self.assertEqual(set(visible), set(controls))
                    self.assertEqual(len(visible), 8)

    def test_physical_eq_labels_and_positions_survive_isolator_and_stem_modes(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        a = window.deck_a_widget
        a.deck.load(self.paths[0])
        a.deck.attach_stems(StemBank(np.stack([a.deck.audio_data / 4] * 4)))
        a.eq_modes_changed.emit()
        mixer = window.mixer_widget
        a.high_knob.set_value(0.75)
        a.mid_knob.set_value(0.25)
        a.bass_knob.set_value(0.1)
        a.gain_knob.set_value(0.6)
        gain_db = a.deck.gain_db
        for mode in ("isolator", "four_band", "stems", "traditional"):
            mixer.eq_mode_combo.setCurrentIndex(mixer.eq_mode_combo.findData(mode))
            for attribute, label, value in (
                ("high_knob", "HIGH", 0.75),
                ("mid_knob", "MID", 0.25),
                ("bass_knob", "LOW", 0.1),
                ("gain_knob", "GAIN", 0.6),
            ):
                self.assertEqual(mixer._eq_labels[("A", attribute)][0].text(), label)
                self.assertEqual(getattr(a, attribute).get_value(), value)
            self.assertEqual(a.deck.gain_db, gain_db)
            if mode == "stems":
                self.assertEqual(a.deck._stem_controls[1], (0.1, 0.25, 0.75, 0.5))
            else:
                self.assertAlmostEqual(a.deck.effects.eq.high_db, 12)
                self.assertAlmostEqual(a.deck.effects.eq.low_db, -19.2)
        self.assertEqual(window.engine.deck_b.effects.eq.high_db, 0)

    def test_named_splitter_state_is_saved_and_restored(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        window.resize(1280, 720)
        window.show()
        self.app.processEvents()
        settings = QSettings(
            str(Path(self.directory.name) / "layout.ini"), QSettings.Format.IniFormat
        )
        layout = LayoutManager(settings=settings)
        window.main_splitter.setSizes([500, 140])
        layout.save(window)
        expected = window.main_splitter.sizes()
        window.main_splitter.setSizes([200, 400])
        layout.restore(window)
        self.assertEqual(window.main_splitter.sizes(), expected)

    def test_advanced_eq_requires_real_sources_and_is_independent_per_deck(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        a = window.deck_a_widget
        a.deck.load(self.paths[0])
        a._poll()
        combo = window.mixer_widget.eq_mode_combos["A"]
        self.assertEqual(combo.findData("stems"), -1)
        data = np.stack([a.deck.audio_data / 4] * 4)
        a.deck.attach_stems(StemBank(data))
        a.eq_modes_changed.emit()
        combo.setCurrentIndex(combo.findData("ezremix"))
        a.mid_knob.set_value(0)
        self.assertEqual(a.deck._stem_controls, ("ezremix", (0.5, 0, 0.5, 0.5)))
        self.assertEqual(window.engine.deck_b.eq_mode, "traditional")
        self.assertEqual(window.mixer_widget.eq_mode_combos["B"].findData("stems"), -1)
        a.deck.load(self.paths[1])
        a._poll()
        self.assertEqual(combo.findData("ezremix"), -1)


if __name__ == "__main__":
    unittest.main()
