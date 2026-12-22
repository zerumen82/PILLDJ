"""Pruebas de traducción de eventos; no afirman validar un controlador físico."""

import unittest

from controllers.manager import ControllerManager, parse_device_id


class ControllerRegressionTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.manager = ControllerManager(
            lambda source, event: self.events.append((source, event))
        )
        self.addCleanup(self.manager.shutdown)
        self.manager._mappings = {
            "test": {
                "type": "midi",
                "port": "Test",
                "verified": True,
                "buttons": {
                    "play": {
                        "type": "note",
                        "code": 7,
                        "channel": 0,
                        "deck": "A",
                        "action": "play_pause",
                    }
                },
                "faders": {
                    "crossfade": {
                        "type": "cc",
                        "code": 8,
                        "action": "crossfade",
                        "range": [0, 127],
                    }
                },
            }
        }

    def test_hexadecimal_and_numeric_identifiers(self):
        self.assertEqual(parse_device_id("0x06f8"), 0x06F8)
        self.assertEqual(parse_device_id("0xb000"), 0xB000)
        self.assertEqual(parse_device_id(1784), 1784)

    def test_note_maps_to_action_only_on_press(self):
        self.manager._route(
            "midi:Test", {"type": "note", "note": 7, "velocity": 127, "channel": 0}
        )
        self.assertEqual(
            self.events, [("midi:Test", {"action": "play_pause", "deck": "A"})]
        )
        self.manager._route(
            "midi:Test", {"type": "note", "note": 7, "velocity": 0, "channel": 0}
        )
        self.assertEqual(len(self.events), 1)

    def test_cc_is_normalized_and_unknown_port_is_ignored(self):
        self.manager._route(
            "midi:Test", {"type": "cc", "cc": 8, "value": 127, "channel": 0}
        )
        self.assertEqual(self.events[-1][1], {"action": "crossfade", "value": 1.0})
        self.manager._route(
            "midi:Other", {"type": "cc", "cc": 8, "value": 0, "channel": 0}
        )
        self.assertEqual(len(self.events), 1)

    def test_unverified_mapping_does_not_claim_hardware_support(self):
        self.manager._mappings["test"]["verified"] = False
        self.manager._route(
            "midi:Test", {"type": "note", "note": 7, "velocity": 127, "channel": 0}
        )
        self.assertEqual(self.events, [])


if __name__ == "__main__":
    unittest.main()
