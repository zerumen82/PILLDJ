"""Tramas JSON reales, fragmentación y límites del contrato independiente de Qt."""

import json
import struct
import unittest

from protocol.framing import (
    FrameDecoder,
    ProtocolError,
    ProtocolLimits,
    encode_message,
)


def command(**changes):
    value = {
        "version": 1,
        "session_id": "test-session",
        "request_id": "request-1",
        "kind": "command",
        "payload": {"action": "load_track", "path": "D:/Música/夜.wav"},
    }
    value.update(changes)
    return value


class UiProtocolTests(unittest.TestCase):
    def test_fragmented_header_and_unicode_payload_round_trip(self):
        expected = command()
        wire = encode_message(expected)
        decoder = FrameDecoder()
        found = []
        for byte in wire:
            found.extend(decoder.feed(bytes([byte])))
        decoder.finish()
        self.assertEqual(found, [expected])
        self.assertEqual(struct.unpack("<I", wire[:4])[0], len(wire) - 4)

    def test_multiple_frames_and_a_partial_next_frame(self):
        first, second = command(), command(request_id="request-2")
        wire = encode_message(first) + encode_message(second)
        decoder = FrameDecoder()
        self.assertEqual(decoder.feed(wire[:-3]), [first])
        self.assertEqual(decoder.feed(wire[-3:]), [second])
        decoder.finish()

    def test_zero_and_oversized_lengths_fail_before_buffering_body(self):
        limits = ProtocolLimits(max_message_bytes=200, read_chunk_bytes=64)
        for size in (0, 201, 2**32 - 1):
            decoder = FrameDecoder(limits)
            with self.subTest(size=size), self.assertRaises(ProtocolError):
                decoder.feed(struct.pack("<I", size))
            self.assertEqual(decoder.buffered_bytes, 0)
            with self.assertRaises(ProtocolError):
                decoder.feed(b"anything")

    def test_incomplete_stream_is_not_silently_accepted(self):
        wire = encode_message(command())
        for end in (1, 3, 5, len(wire) - 1):
            decoder = FrameDecoder()
            decoder.feed(wire[:end])
            with self.subTest(end=end), self.assertRaises(ProtocolError):
                decoder.finish()

    def test_invalid_unicode_duplicate_fields_and_nonfinite_numbers_are_rejected(self):
        payloads = [
            b"\xff",
            b'{"version":1,"version":1}',
            json.dumps(command(payload={"number": float("nan")})).encode(),
            json.dumps(command(payload={"number": float("inf")})).encode(),
            json.dumps(command(payload={"number": 1}))
            .replace('"number": 1', '"number": 1e500')
            .encode(),
            json.dumps(command(payload={"name": "\ud800"})).encode(),
        ]
        for body in payloads:
            with self.subTest(body=repr(body)), self.assertRaises(ProtocolError):
                FrameDecoder().feed(struct.pack("<I", len(body)) + body)

    def test_envelope_validation_does_not_coerce_wrong_types(self):
        for value in (
            command(version=True),
            command(version=2),
            command(session_id=""),
            command(request_id=5),
            command(request_id="request\n1"),
            command(kind="success-maybe"),
            command(payload=[]),
            command(extra=True),
            command(payload={"value": float("nan")}),
            command(payload={3: "numeric key"}),
        ):
            with self.subTest(value=repr(value)), self.assertRaises(ProtocolError):
                encode_message(value)

    def test_large_valid_message_is_streamed_in_bounded_chunks(self):
        limits = ProtocolLimits(max_message_bytes=8192, read_chunk_bytes=64)
        expected = command(payload={"text": "á" * 1500})
        wire = encode_message(expected, limits)
        decoder = FrameDecoder(limits)
        found = []
        for offset in range(0, len(wire), limits.read_chunk_bytes):
            found.extend(decoder.feed(wire[offset : offset + limits.read_chunk_bytes]))
            self.assertLessEqual(decoder.buffered_bytes, limits.max_message_bytes)
        self.assertEqual(found, [expected])
        decoder.finish()

    def test_depth_and_input_chunk_limits_apply(self):
        limits = ProtocolLimits(max_depth=2, read_chunk_bytes=8)
        with self.assertRaises(ProtocolError):
            encode_message(command(payload={"x": {"y": {"z": 1}}}), limits)
        decoder = FrameDecoder(limits)
        with self.assertRaises(ProtocolError):
            decoder.feed(b"x" * 9)
        self.assertEqual(decoder.buffered_bytes, 0)

    def test_limits_reject_booleans_zero_and_negative_values(self):
        for changes in (
            {"max_message_bytes": 0},
            {"max_depth": True},
            {"read_chunk_bytes": 3},
            {"identifier_characters": -1},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ProtocolLimits(**changes)


if __name__ == "__main__":
    unittest.main()
