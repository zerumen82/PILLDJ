import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from utils.config import get_config


class ConfigurationTests(unittest.TestCase):
    def tearDown(self):
        get_config.cache_clear()

    def test_existing_audio_override_keeps_new_theme_and_eq_defaults(self):
        with tempfile.TemporaryDirectory(prefix="pilldj-config-") as folder:
            path = Path(folder) / "custom.json"
            path.write_text(
                json.dumps({"audio": {"block_size": 512}}), encoding="utf-8"
            )
            with patch.dict(os.environ, {"PILLDJ_CONFIG": str(path)}):
                get_config.cache_clear()
                configuration = get_config()
                self.assertEqual(configuration["audio"]["block_size"], 512)
                self.assertIn("accent_a", configuration["appearance"]["palette"])
                self.assertIn("isolator", configuration["effects"]["eq_modes"])

    def test_invalid_audio_override_still_fails_explicitly(self):
        with tempfile.TemporaryDirectory(prefix="pilldj-config-") as folder:
            path = Path(folder) / "custom.json"
            path.write_text(json.dumps({"audio": {"channels": 0}}), encoding="utf-8")
            with patch.dict(os.environ, {"PILLDJ_CONFIG": str(path)}):
                get_config.cache_clear()
                with self.assertRaises(ValueError):
                    get_config()

    def test_invalid_modulation_transport_and_physical_routes_fail_before_audio(self):
        overrides = [
            {"audio": {"timer_resolution_ms": 0}},
            {"audio": {"python_switch_interval_seconds": 0}},
            {"audio": {"python_switch_interval_seconds": float("nan")}},
            {"audio": {"max_callback_utilization": 1}},
            {"audio": {"output_channels": 0}},
            {"audio": {"master_channels": [0, 0]}},
            {"effects": {"modulation": {"flanger": {"delay_ms": 1}}}},
            {"effects": {"modulation": {"crusher": {"hold_samples": 0}}}},
            {"transport": {"nudge_limit": 1}},
            {"transport": {"vinyl_rpm": float("nan")}},
            {"appearance": {"hardware": {"ready_emission_scale": 1}}},
            {"appearance": {"hardware": {"label_glow_radius": float("nan")}}},
            {"appearance": {"hardware": {"ready_rim_alpha": 256}}},
            {"performance": {"banks": {"slicer": {"color": "unknown"}}}},
            {"library": {"overlay": {"padding": -1}}},
            {"library": {"overlay": {"close_after_load": "yes"}}},
            {"library": {"overlay": {"minimum_search_width": 0}}},
            {"library": {"overlay": {"shortcut": ""}}},
            {"library": {"job_queue_size": True}},
            {"library": {"query_page_size": 0}},
            {"controllers": {"feedback_seconds": 0}},
            {"controllers": {"startup_seconds": True}},
            {"backend": {"protocol": {"max_message_bytes": 0}}},
            {"backend": {"protocol": {"read_chunk_bytes": 3}}},
            {"backend": {"protocol": {"max_depth": True}}},
            {"backend": {"request_history_size": 0}},
            {"backend": {"coordinator": {"queue_size": True}}},
            {"backend": {"coordinator": {"poll_seconds": 0}}},
            {"backend": {"ipc": {"enabled": "true"}}},
            {"backend": {"ipc": {"max_sessions": 0}}},
            {"backend": {"ipc": {"request_timeout_seconds": float("nan")}}},
            {"ui": {"volume_steps_per_unit": 0}},
            {"ui": {"crossfade_steps": False}},
        ]
        with tempfile.TemporaryDirectory(prefix="pilldj-invalid-") as temp:
            path = Path(temp) / "config.json"
            for override in overrides:
                path.write_text(json.dumps(override), encoding="utf-8")
                with patch.dict(os.environ, {"PILLDJ_CONFIG": str(path)}):
                    get_config.cache_clear()
                    with self.assertRaises(ValueError):
                        get_config()


if __name__ == "__main__":
    unittest.main()
