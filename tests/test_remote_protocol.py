import unittest

import numpy as np

from audio.deck import AudioTrack
from audio.engine import AudioEngine
from audio.performance import GestureToken
from audio.remote_engine import ProcessAudioEngine
from audio.remote_protocol import ObjectChannel
from audio.remote_state import (
    apply_input,
    apply_snapshot,
    deck_snapshot,
    initialize_input,
)


class RemoteProtocolTests(unittest.TestCase):
    def test_startup_keeps_cue_commands_and_restart_restores_edited_points(self):
        parent, child = ProcessAudioEngine(), AudioEngine()
        self.addCleanup(parent.stop)
        data = np.ones((2, 4096), np.float32) * 0.1
        data.setflags(write=False)
        parent.deck_a.load_track(AudioTrack(data, "startup-cues.wav"))
        parent.deck_a.seek(1024)
        parent.deck_a.set_autoloop_beats(16)
        parent.deck_a.hotcue_press(0)
        initialize_input(child, parent._take_input(True))
        self.assertEqual(child.deck_a.hotcues[0], 1024)
        child.deck_a.seek(512)
        child.deck_a.loop_in()
        child.deck_a.play()
        child.deck_a.get_buffer(512)
        child.deck_a.loop_out()
        child.deck_a.get_buffer(0)
        region = child.deck_a.loop_region
        self.assertIsNotNone(region)
        apply_snapshot(parent.deck_a, deck_snapshot(child.deck_a), True)
        initialize_input(child, parent._take_input(True))
        self.assertEqual(child.deck_a.hotcues[0], 1024)
        self.assertEqual(child.deck_a.autoloop_beats, 16)
        self.assertEqual(child.deck_a.loop_region, region)
        parent.deck_a.load_track(AudioTrack(data, "new-track-after-stopped.wav"))
        initialize_input(child, parent._take_input(True))
        self.assertEqual(child.deck_a.position, 0)
        self.assertIsNone(child.deck_a.loop_region)

    def test_track_and_gesture_identity_survive_separate_messages(self):
        sender, receiver = ObjectChannel(), ObjectChannel()
        self.addCleanup(sender.close)
        self.addCleanup(receiver.close)
        data = np.linspace(-0.2, 0.2, 8192, dtype=np.float32).reshape(2, -1)
        data.setflags(write=False)
        track, token = AudioTrack(data, "shared-test.wav"), GestureToken()
        first = receiver.unpack(sender.pack((track, token)))
        second = receiver.unpack(sender.pack((track, token)))
        self.assertIs(first[0], second[0])
        self.assertIs(first[1], second[1])
        self.assertFalse(first[0].data.flags.writeable)
        np.testing.assert_array_equal(first[0].data, data)
        self.assertLess(len(sender.pack((track, token))[1]), data.nbytes // 4)
        returned = sender.unpack(receiver.pack(second))
        self.assertIs(returned[0], track)
        self.assertIs(returned[1], token)

    def test_roll_release_and_stale_tokens_control_the_real_remote_transport(self):
        sender, receiver = ObjectChannel(), ObjectChannel()
        self.addCleanup(sender.close)
        self.addCleanup(receiver.close)
        parent, child = ProcessAudioEngine(), AudioEngine()
        self.addCleanup(parent.stop)
        samples = np.tile(np.linspace(-0.2, 0.2, 44100 * 20, dtype=np.float32), (2, 1))
        samples.setflags(write=False)
        deck = parent.deck_a
        deck.load_track(AudioTrack(samples, "remote-roll.wav", "remote-cue-key"))
        deck.bpm = 120
        deck.set_beat_times(np.arange(0, 20, 0.5))
        deck.set_gain_db(-6)
        deck.play()
        child._running = True

        def render(initial=False):
            apply_input(
                child, receiver.unpack(sender.pack(parent._take_input(initial)))
            )
            output = np.empty((256, 2), np.float32)
            child._callback(output, 256, None, None)
            snapshot = sender.unpack(receiver.pack(deck_snapshot(child.deck_a)))
            apply_snapshot(deck, snapshot, True)
            return output

        self.assertTrue(np.any(render(True)))
        self.assertEqual(child.deck_a.gain_db, -6)
        first = deck.roll_press(3)
        render()
        self.assertTrue(deck.rolling)
        second = deck.roll_press(4)
        render()
        deck.roll_release(first)
        render()
        self.assertTrue(deck.rolling)
        self.assertIs(deck._pad_gesture.token, second)
        deck.roll_release(second)
        render()
        self.assertFalse(deck.rolling)
        deck.seek(0)
        render()
        sliced = deck.slicer_press(2)
        render()
        self.assertTrue(deck.slicing)
        self.assertEqual(deck.slicer_slot, 2)
        deck.slicer_release(sliced)
        render()
        self.assertFalse(deck.slicing)
        token = deck.hotcue_press(0)
        render()
        self.assertIsNotNone(deck.hotcues[0])
        self.assertTrue(tuple(deck.take_hotcue_changes()))
        deck.hotcue_release(token)
        deck.seek(10000)
        render()
        jog = deck.jog_begin("vinyl", True)
        deck.jog_move(jog, -0.25)
        render()
        self.assertTrue(deck.jogging)
        self.assertLess(deck.last_jog_render["step"], 0)
        deck.jog_release(jog)
        render()
        self.assertFalse(deck.jogging)
        self.assertEqual(
            deck.last_jog_release["slip_position"],
            deck.last_jog_release["restored_position"],
        )

    def test_gain_update_does_not_undo_sync_pitch_in_the_audio_process(self):
        parent, child = ProcessAudioEngine(), AudioEngine()
        self.addCleanup(parent.stop)
        packet = parent._take_input(True)
        apply_input(child, packet)
        child.deck_a.set_pitch(3)
        child.deck_a.sync_status = "phase"
        parent.deck_a.set_gain_db(-6)
        apply_input(child, parent._take_input())
        self.assertAlmostEqual(child.deck_a.get_pitch(), 3)
        self.assertEqual(child.deck_a.gain_db, -6)
        self.assertEqual(child.deck_a.sync_status, "phase")
        parent.deck_a.set_pitch(-2)
        apply_input(child, parent._take_input())
        self.assertAlmostEqual(child.deck_a.get_pitch(), -2)
        self.assertEqual(child.deck_a.sync_status, "idle")

    def test_sampler_and_stems_references_reach_audio_without_sample_pickles(self):
        from audio.stems import StemBank

        sender, receiver = ObjectChannel(), ObjectChannel()
        self.addCleanup(sender.close)
        self.addCleanup(receiver.close)
        parent, child = ProcessAudioEngine(), AudioEngine()
        self.addCleanup(parent.stop)
        sources = np.full((4, 2, 2048), 0.02, np.float32)
        track_data = sources.sum(axis=0)
        track_data.setflags(write=False)
        track = AudioTrack(track_data, "remote-stems-fixture.wav")
        deck = parent.deck_a
        deck.load_track(track)
        deck.attach_stems(StemBank(sources))
        deck.set_eq_mode("stems")
        deck.sampler.load(0, track)
        deck.sampler.trigger(0)
        deck.play()
        apply_input(child, receiver.unpack(sender.pack(parent._take_input(True))))
        child._running = True
        output = np.empty((256, 2), np.float32)
        child._callback(output, 256, None, None)
        self.assertTrue(child.deck_a.stem_rendering)
        self.assertIn(0, child.deck_a.sampler.active_slots)
        self.assertGreater(float(output.max()), 0)
