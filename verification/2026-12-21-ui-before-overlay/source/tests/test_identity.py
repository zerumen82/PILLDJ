import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QLabel

from audio.engine import AudioEngine
from ui.layout import migrate_settings
from ui.main_window import MainWindow
from utils.config import get_config
from utils.identity import APP_NAME, environment_value
from utils.migration import migrate_legacy_data


class IdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        get_config.cache_clear()

    def test_application_window_and_brand_are_pilldj(self):
        window = MainWindow(AudioEngine())
        self.addCleanup(window.close)
        self.assertEqual(APP_NAME, "PILLDJ")
        self.assertTrue(window.windowTitle().startswith("PILLDJ"))
        self.assertEqual(window.findChild(QLabel, "Brand").text(), "PILLDJ")
        self.assertFalse(window.windowIcon().isNull())
        identity = json.loads(Path("branding.json").read_text(encoding="utf-8"))
        expected = "v" + ".".join(map(str, identity["binary_version"]))
        version = window.findChild(QLabel, "Version")
        self.assertIsNotNone(version)
        self.assertEqual(version.text(), expected)

    def test_new_environment_names_take_precedence_and_legacy_still_works(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(environment_value("DATA_DIR", "default"), "default")
            os.environ["VIRTUALIADJ_DATA_DIR"] = "legacy"
            self.assertEqual(environment_value("DATA_DIR"), "legacy")
            os.environ["PILLDJ_DATA_DIR"] = "current"
            self.assertEqual(environment_value("DATA_DIR"), "current")

    def test_new_config_override_is_read_with_legacy_fallback(self):
        with tempfile.TemporaryDirectory(prefix="pilldj-identity-") as folder:
            old = Path(folder) / "old.json"
            new = Path(folder) / "new.json"
            old.write_text(json.dumps({"audio": {"block_size": 256}}), encoding="utf-8")
            new.write_text(json.dumps({"audio": {"block_size": 512}}), encoding="utf-8")
            with patch.dict(
                os.environ, {"VIRTUALIADJ_CONFIG": str(old), "PILLDJ_CONFIG": str(new)}
            ):
                get_config.cache_clear()
                self.assertEqual(get_config()["audio"]["block_size"], 512)
                del os.environ["PILLDJ_CONFIG"]
                get_config.cache_clear()
                self.assertEqual(get_config()["audio"]["block_size"], 256)

    def test_data_migration_preserves_model_bytes_and_never_overwrites_new_data(self):
        with tempfile.TemporaryDirectory(prefix="pilldj-migration-") as folder:
            root = Path(folder)
            old = root / "VIRTUALIADJ"
            new = root / "PILLDJ"
            (old / "stems/models").mkdir(parents=True)
            (old / "stems/models/checkpoint.th").write_bytes(bytes(range(256)))
            (old / "error.log").write_text("old log", encoding="utf-8")
            new.mkdir()
            (new / "error.log").write_text("new log", encoding="utf-8")
            report = migrate_legacy_data(root)
            self.assertEqual(report["copied_files"], 1)
            self.assertEqual(
                (new / "stems/models/checkpoint.th").read_bytes(), bytes(range(256))
            )
            self.assertEqual((new / "error.log").read_text(encoding="utf-8"), "new log")
            self.assertTrue((old / "stems/models/checkpoint.th").exists())
            self.assertEqual(migrate_legacy_data(root)["copied_files"], 0)

    def test_settings_migration_keeps_geometry_and_prefers_existing_pilldj_values(self):
        with tempfile.TemporaryDirectory(prefix="pilldj-settings-") as folder:
            source = QSettings(
                str(Path(folder) / "old.ini"), QSettings.Format.IniFormat
            )
            target = QSettings(
                str(Path(folder) / "new.ini"), QSettings.Format.IniFormat
            )
            source.setValue("geometry", b"real-byte-value")
            source.setValue("splitters/main_splitter", b"splitter-value")
            target.setValue("geometry", b"new-geometry")
            self.assertEqual(migrate_settings(source, target), 1)
            self.assertEqual(target.value("geometry"), b"new-geometry")
            self.assertEqual(target.value("splitters/main_splitter"), b"splitter-value")
