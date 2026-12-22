"""Los FX secos no calculan audio; las rampas y el reinicio siguen siendo reales."""

import unittest
from contextlib import ExitStack
from unittest.mock import patch

import numpy as np

from audio.effects import EffectsChain


class FxIdleTests(unittest.TestCase):
    def setUp(self):
        self.chain = EffectsChain(44100, 2)
        seconds = np.arange(1024) / 44100
        self.data = np.tile(
            (0.2 * np.sin(2 * np.pi * 997 * seconds)).astype("float32"), (2, 1)
        )

    def test_inactive_and_zero_depth_processors_do_not_run(self):
        with ExitStack() as stack:
            calls = {
                name: stack.enter_context(
                    patch.object(processor, "process", wraps=processor.process)
                )
                for name, processor in self.chain._processors.items()
            }
            for active in ((), self.chain.fx_names):
                self.chain.configure_fx(active, 0)
                np.testing.assert_allclose(
                    self.chain.process(self.data), self.data, atol=1e-6
                )
            self.assertTrue(all(call.call_count == 0 for call in calls.values()))

    def test_only_selected_processor_runs(self):
        with ExitStack() as stack:
            calls = {
                name: stack.enter_context(
                    patch.object(processor, "process", wraps=processor.process)
                )
                for name, processor in self.chain._processors.items()
            }
            self.chain.configure_fx(("tremolo",), 1)
            output = self.chain.process(self.data)
            self.assertGreater(float(np.max(np.abs(output - self.data))), 0.01)
            self.assertEqual(calls["tremolo"].call_count, 1)
            self.assertTrue(
                all(
                    call.call_count == 0
                    for name, call in calls.items()
                    if name != "tremolo"
                )
            )

    def test_release_finishes_before_the_processor_sleeps(self):
        self.chain.configure_fx(("tremolo",), 1)
        self.chain.process(self.data)
        self.chain.all_fx_off()
        with patch.object(
            self.chain.tremolo, "process", wraps=self.chain.tremolo.process
        ) as call:
            first = self.chain.process(self.data[:, :64])
            self.assertGreater(float(np.max(np.abs(first - self.data[:, :64]))), 0.01)
            for _ in range(20):
                self.chain.process(self.data[:, :64])
            count = call.call_count
            self.assertLess(count, 21)
            np.testing.assert_allclose(
                self.chain.process(self.data), self.data, atol=1e-6
            )
            self.assertEqual(call.call_count, count)

    def test_effect_memory_cannot_replay_old_audio_after_reactivation(self):
        for effect in ("delay", "reverb"):
            for off in ("selection", "depth", "bypass"):
                with self.subTest(effect=effect, off=off):
                    chain = EffectsChain(44100, 2)
                    chain.delay.time = 4096 / 44100
                    chain.delay.mix = 1
                    chain.delay.feedback = 0
                    chain.reverb.mix = 1
                    chain.configure_fx((effect,), 1)
                    impulse = np.zeros_like(self.data)
                    impulse[:, 0] = 1
                    chain.process(impulse)
                    if off == "selection":
                        chain.all_fx_off()
                    elif off == "depth":
                        chain.set_fx_depth(0)
                    else:
                        chain.bypass = True
                    silence = np.zeros_like(self.data)
                    chain.process(silence)
                    for _ in range(8):
                        chain.process(silence)
                    chain.bypass = False
                    chain.configure_fx((effect,), 1)
                    output = np.concatenate(
                        [chain.process(silence) for _ in range(6)], axis=1
                    )
                    np.testing.assert_allclose(output, 0, atol=1e-8)

    def test_eq_remains_audible_when_all_launcher_fx_sleep(self):
        self.chain.eq.set_band("low", 12)
        seconds = np.arange(8192) / 44100
        data = np.tile(
            (0.1 * np.sin(2 * np.pi * 120 * seconds)).astype("float32"), (2, 1)
        )
        output = self.chain.process(data)
        self.assertGreater(
            float(np.sqrt(np.mean(output[:, 4096:] ** 2))),
            2 * float(np.sqrt(np.mean(data[:, 4096:] ** 2))),
        )


if __name__ == "__main__":
    unittest.main()
