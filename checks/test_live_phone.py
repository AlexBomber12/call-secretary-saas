"""Synthetic Live phone protocol, no provider connection."""

import base64
import struct
import unittest

from live_phone import CALLER, Stream, expand, setup


class Contract(unittest.TestCase):
    def test_phone_profile_uses_a_synthetic_spoken_name(self):
        from product_call import NUMBERS, phone_profile

        for lang in NUMBERS:
            original = {"name": "desk1", "voice": "test"}
            profile = phone_profile(original, lang)
            self.assertEqual(profile["name"], "Mira")
            self.assertEqual(profile["voice"], "test")
            self.assertEqual(profile["summary"], "ru")
            self.assertEqual(original["name"], "desk1")

    def setUp(self):
        self.stream = Stream()
        self.identity = {"model": CALLER, "id": "test"}

    def start(self):
        self.stream.accept({"type": "session.started", "session": self.identity})

    def test_late_packet_does_not_insert_phantom_silence(self):
        from live_phone import SILENCE, Playout

        playout = Playout()
        frames = [bytes([n]) * 160 for n in range(1, 7)]
        observed = [
            playout.tick(batch)
            for batch in (
                frames[:1],
                frames[1:2],
                frames[2:3],
                [],
                frames[3:5],
                frames[5:],
                [],
                [],
            )
        ]
        self.assertEqual(observed, [SILENCE, SILENCE, *frames])
        with self.assertRaises(ValueError):
            playout.tick(frames * 4)

    def test_receipt_replay(self):
        import uuid

        from live_phone import accept_receipt

        ids = set()
        receipt = {"model": CALLER, "id": str(uuid.uuid4())}
        accept_receipt(ids, CALLER, receipt)
        with self.assertRaises(ValueError):
            accept_receipt(ids, CALLER, receipt)
        with self.assertRaises(ValueError):
            accept_receipt(ids, CALLER, dict(receipt, model="wrong"))

    def test_record_only_duplex_phone(self):
        from product_call import Recording
        from live_phone import SILENCE
        import wave, io

        recording = Recording()
        for seq in range(250):
            self.assertFalse(recording.observe(seq * 20, SILENCE, [SILENCE]))
        voice = bytes([0, 128]) * 80
        recording.observe(5000, voice, [SILENCE])
        recording.observe(5020, SILENCE, [voice])
        for i in range(1, 299):
            self.assertFalse(recording.observe(5020 + 20 * i, SILENCE, [SILENCE]))
        self.assertTrue(recording.observe(11020, SILENCE, [SILENCE]))
        self.assertEqual(recording.termination, "silence")
        with wave.open(io.BytesIO(recording.wav())) as f:
            self.assertEqual(f.getparams()[:3], (2, 2, 24000))
            f.setpos(120000)
            self.assertEqual(struct.unpack("<hh", f.readframes(1)), (-32124, 0))
            f.setpos(120480)
            self.assertEqual(struct.unpack("<hh", f.readframes(1)), (0, -32124))

    def test_active_at_limit_closes_before_socket_watchdog(self):
        from product_call import Recording

        recording = Recording()
        speech = bytes([0, 128]) * 80
        self.assertFalse(recording.observe(118960, speech, [speech]))
        self.assertTrue(recording.observe(118980, speech, [speech]))
        self.assertEqual(recording.termination, "time_limit")
        with self.assertRaises(ValueError):
            Recording().observe(118980, speech, [bytes([255]) * 160])

    def test_allow_reply_after_long_greeting_but_bound_one_way_audio(self):
        from product_call import Recording
        from live_phone import SILENCE

        voice = bytes([0, 128]) * 80
        rec = Recording()
        for ms in range(0, 20000, 20):
            self.assertFalse(rec.observe(ms, SILENCE, [voice]))
        self.assertFalse(rec.observe(21500, voice, [SILENCE]))
        self.assertTrue(rec.observe(27500, SILENCE, [SILENCE]))
        self.assertEqual(rec.termination, "silence")
        for remote in (voice, SILENCE):
            with self.assertRaisesRegex(ValueError, "one-sided audio"):
                Recording().observe(18020, remote, [SILENCE])
        with self.assertRaisesRegex(ValueError, "one-sided audio"):
            Recording().observe(18020, SILENCE, [voice])
        stuck = Recording()
        stuck.observe(17980, SILENCE, [voice])
        with self.assertRaisesRegex(ValueError, "one-sided audio"):
            stuck.observe(23980, SILENCE, [SILENCE])
        with self.assertRaisesRegex(ValueError, "one-sided audio"):
            stuck.observe(36000, SILENCE, [voice])

    def test_instruction_boundary(self):
        config = setup("Russian", "inbound", "Call from a shoe shop")["session"]
        self.assertEqual(config["model"], "gpt-live-1.2")
        self.assertIs(config["store"], False)
        self.assertNotIn("tools", config)
        self.assertIn("Call from a shoe shop", config["instructions"])
        self.assertIn("Wait", config["instructions"])

    def test_pcm(self):
        pcm = expand(bytes([255, 0, 128, 255]) * 40)
        self.assertEqual(len(pcm), 960)
        self.assertEqual(
            struct.unpack("<9h", pcm[:18]), (0,) * 3 + (-32124,) * 3 + (32124,) * 3
        )
        self.start()
        for part in (pcm[:2], pcm[2:]):
            self.stream.accept(
                {
                    "type": "session.output_audio.delta",
                    "delta": base64.b64encode(part).decode(),
                }
            )
        self.assertEqual(self.stream.frame(), bytes([255, 0, 128, 255]) * 40)
        self.assertEqual(self.stream.frame(), bytes([255]) * 160)

    def test_untrusted_events(self):
        for event in (
            {"type": "session.started", "session": {"model": "wrong", "id": "x"}},
            {"type": "session.output_audio.delta", "delta": "AAA="},
            {"type": "session.delegation.request"},
            {"type": "error"},
        ):
            with self.assertRaises(ValueError):
                Stream().accept(event)
        self.start()
        for data in (b"x", bytes(240002)):
            with self.assertRaises(ValueError):
                self.stream.accept(
                    {
                        "type": "session.output_audio.delta",
                        "delta": base64.b64encode(data).decode(),
                    }
                )

    def test_nonterminal_usage(self):
        self.start()
        self.stream.accept({"type": "session.usage.updated", "usage": {"seconds": 10}})
        self.assertIsNone(self.stream.seconds)
        for event in (
            {"type": "session.usage.updated", "usage": {"seconds": True}},
            {"type": "session.unknown"},
            {"type": "session.delegation.request"},
        ):
            with self.assertRaises(ValueError):
                self.stream.accept(event)

    def test_close(self):
        self.start()
        event = {
            "type": "session.closed",
            "reason": "close_requested",
            "usage": {"seconds": 4},
            "session": self.identity,
        }
        with self.assertRaises(ValueError):
            self.stream.accept(event)
        self.stream.close()
        for bad in (
            {"usage": {"seconds": True}},
            {"session": {"model": CALLER, "id": "another"}},
        ):
            with self.assertRaises(ValueError):
                self.stream.accept({**event, **bad})
        self.stream.accept(event)
        self.assertEqual(self.stream.seconds, 4)
        with self.assertRaises(ValueError):
            self.stream.accept(event)


if __name__ == "__main__":
    unittest.main()
