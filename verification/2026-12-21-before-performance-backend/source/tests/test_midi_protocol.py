"""Regresiones del protocolo, separadas de la comprobación con la mesa real."""

import unittest

from controllers.manager import ControllerManager


class MidiProtocolTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.manager = ControllerManager(
            lambda source, event: self.events.append(event)
        )
        self.addCleanup(self.manager.shutdown)
        self.mapping = {
            "type": "midi",
            "port_prefix": "DJControl Inpulse 500",
            "verified": True,
            "buttons": {
                "fx1": {
                    "type": "note",
                    "channel": 0,
                    "code": 20,
                    "action": "fx_button",
                    "edges": "both",
                    "args": {"slot": 0},
                }
            },
            "faders": {
                "filter_a": {
                    "type": "cc14",
                    "channel": 1,
                    "code": 1,
                    "lsb": 33,
                    "range": [0, 16383],
                    "center": 8192,
                    "center_deadband": 64,
                    "deck": "A",
                    "action": "filter_fx",
                }
            },
        }
        self.manager._mappings = {"inpulse": self.mapping}

    def send(self, **event):
        self.manager._route("midi:DJControl Inpulse 500 0", event)

    def test_exact_model_prefix_and_press_release_are_preserved(self):
        for velocity in (127, 127, 0):
            self.send(type="note", note=20, channel=0, velocity=velocity)
        self.assertEqual(
            self.events,
            [
                {"action": "fx_button", "slot": 0, "pressed": True},
                {"action": "fx_button", "slot": 0, "pressed": False},
            ],
        )
        self.manager._route(
            "midi:DJControl Inpulse 5000 0",
            {"type": "note", "note": 20, "channel": 0, "velocity": 127},
        )
        self.assertEqual(len(self.events), 2)

    def test_14bit_pairs_keep_source_channel_and_center(self):
        for cc, value in ((1, 64), (33, 0), (1, 127), (33, 127)):
            self.send(type="cc", cc=cc, value=value, channel=1)
        self.assertEqual([event["value"] for event in self.events], [0.5, 1.0])
        self.send(type="cc", cc=33, value=0, channel=2)
        self.assertEqual(len(self.events), 2)

    def test_unverified_controls_remain_disabled_inside_verified_device(self):
        self.mapping["buttons"]["fx1"]["verified"] = False
        self.send(type="note", note=20, channel=0, velocity=127)
        self.assertFalse(self.events)

    def test_relative_encoder_uses_signed_delta_not_absolute_fader(self):
        self.mapping["encoders"] = {
            "browse": {
                "type": "cc",
                "channel": 0,
                "code": 6,
                "encoding": "twos_complement_7bit",
                "action": "browse",
            }
        }
        for value in (1, 127, 0, 2, 126):
            self.send(type="cc", cc=6, value=value, channel=0)
        self.assertEqual([event["delta"] for event in self.events], [1, -1, 2, -2])
