import asyncio
import base64
import io
import json
import tempfile
import unittest
import wave
from pathlib import Path

import studio as s

REV = "a" * 40


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "archive.db"
        self.t = s.Trace(REV, "courier", "it", ["fixture", "fixture"])

    def test_demo_phone_clock(self):
        for side in (0, 1):
            stem = self.root / f"ru-{side}"
            stem.with_suffix(".txt").write_text("line")
            with wave.open(str(stem.with_suffix(".wav")), "wb") as w:
                w.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                w.writeframes(s.array("h", [0, 300, -300, 0] * 800).tobytes())
        trace = s.demo(self.root, REV, "ru")
        first = s.array("h", trace.pcm[:36])
        self.assertEqual(list(first[::2]), [0] * 9)
        self.assertEqual(
            list(first[1::2]), [0, 100, 200, 300, 100, -100, -300, -200, -100]
        )
        self.assertEqual(
            [(x["start_ms"], x["end_ms"]) for x in trace.captions],
            [(0, 400), (800, 1200)],
        )

    def test_order_context_is_role_scoped(self):
        for lang in ("it", "ru"):

            def envelopes(case, lang=lang):
                trace = s.Trace(REV, case, lang, ["gpt-live-1.2"] * 2)
                return [
                    json.loads(s.start(trace, i))["session"]["instructions"]
                    for i in range(2)
                ]

            shop, assistant = envelopes("garage_job")
            _, missing = envelopes("garage_missing")
            for fact in ("Fiat Panda", "12 May", "front brakes"):
                self.assertIn(fact, assistant)
                self.assertIn(fact, shop)
            self.assertIn("R-417", assistant)
            self.assertNotIn("R-417", missing)
            for hidden in ("R-471", "150 euros", "40 extra", "16:30"):
                self.assertIn(hidden, shop)
                self.assertNotIn(hidden, assistant + missing)
            self.assertIn("only when asked", assistant)
            self.assertIn("Never guess", missing)
            self.assertEqual(s.frame_limit("garage_job"), 4500)
            self.assertEqual(s.frame_limit("garage"), 1750)
            self.assertEqual(s.frame_limit("garage_missing"), 4500)

    def test_first_contact_has_no_order_or_leaked_diagnosis(self):
        shop, goal = s.ROLES["brakes"]
        full, alternate = s.ROLES["brakes_full"]
        self.assertEqual(goal, alternate)
        self.assertNotEqual(shop, full)
        for hidden in ["Panda", "2018", "Friday", "low speed"]:
            self.assertIn(hidden, goal)
            self.assertNotIn(hidden, shop + full)
        for hidden in ["35 euros", "165", "09:30"]:
            self.assertIn(hidden, shop)
            self.assertNotIn(hidden, goal)
        self.assertNotIn("order", goal.lower())
        self.assertNotIn("pads", goal.lower())
        self.assertIn("Do not book", goal)
        for case in ("brakes", "brakes_full", "washer", "tailor"):
            self.assertEqual(s.direction(case), "outbound")
            self.assertEqual(s.frame_limit(case), 4500)
            self.assertIn("first", s.ROLES[case][0].lower())

    def test_scenario_matrix(self):
        self.assertEqual(len(s.ROLES), 38)
        self.assertEqual(len(set(s.ROLES) - set(s.EVERYDAY)), 22)
        self.assertEqual(len(set(s.ROLES) - set(s.LONG_ROLES)), 12)
        self.assertEqual(sum(s.direction(case) == "inbound" for case in s.ROLES), 14)
        self.assertEqual(
            sum(
                s.direction(case) == "inbound"
                for case in set(s.ROLES) - set(s.EVERYDAY)
            ),
            6,
        )
        for case, (secret, task) in s.ROLES.items():
            for lang in ("it", "ru"):
                t = s.Trace(REV, case, lang, ["gpt-live-1.2"] * 2)
                peer, assistant = [
                    json.loads(s.start(t, i))["session"] for i in range(2)
                ]
                self.assertIn(secret, peer["instructions"])
                self.assertNotIn(secret, assistant["instructions"])
                self.assertIn(task, assistant["instructions"])
                self.assertNotIn(task, peer["instructions"])
                self.assertNotIn("irina", str(assistant).lower())
                self.assertIn("Do not name", assistant["instructions"])
                self.assertIn("transcription", assistant["instructions"])
                opening = assistant["input"][0]["content"][0]["text"]
                if s.direction(case) == "outbound":
                    self.assertIn("You placed this call", opening)
                    self.assertIn("state the purpose", opening)
                else:
                    self.assertIn("Answer the incoming call", opening)

    def test_quiet_audio_is_not_padding(self):
        import math

        quiet = s.array(
            "h",
            (round(280 * math.sin(2 * math.pi * 440 * i / 24000)) for i in range(9600)),
        )
        self.assertTrue(s.queued_signal(quiet.tobytes()))
        self.assertTrue(s.queued_signal(s.FRAME + s.array("h", [2500]).tobytes()))
        self.assertFalse(s.queued_signal(s.FRAME + b"\x01\x00\xff\xff"))

    def test_end_conditions(self):
        for words in [
            ("Arrivederci.", "Buona giornata!"),
            ("До свидания.", "Всего доброго!"),
        ]:
            self.assertEqual(s.ending(words, 40, False), "farewell")
            self.assertIsNone(s.ending(words, 39, False))
            self.assertIsNone(s.ending(words, 55, True))
            self.assertIsNone(
                s.ending([words[0], words[1] + " Una domanda?"], 55, False)
            )
        self.assertIsNone(s.ending(["Ciao.", "Ciao."], 48, False))
        self.assertIsNone(s.ending(["", ""], 199, False))
        self.assertEqual(s.ending(["", ""], 200, False), "silence")

    def test_roundtrip(self):
        self.t.frame(s.FRAME, b"ab" * 960)
        self.t.frame(b"cd" * 960, s.FRAME)
        self.t.caption(0, "ciao", 0, 40)
        self.t.caption(1, "salve", 40, 80)
        key = s.save(self.path, self.t, 100)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        x = s.get(self.path, key, 101)
        self.assertEqual(x["captions"][1]["text"], "salve")
        self.assertEqual(x["revision"], REV)
        with wave.open(io.BytesIO(x["wav"])) as w:
            self.assertEqual(w.getparams()[:3], (2, 2, 24000))
            self.assertEqual(w.readframes(1), b"\x00\x00ab")
            w.setpos(960)
            self.assertEqual(w.readframes(1), b"cd\x00\x00")
        self.assertFalse(any("salve" in str(r) for r in s.listing(self.path, 101)))
        self.assertEqual(s.listing(self.path, 100 + s.TTL), [])
        self.assertNotIn(b"salve", self.path.read_bytes())

    def test_refusal_and_bounds(self):
        with self.assertRaises(ValueError):
            s.Trace(REV, "I7", "it", ["fixture", "fixture"])
        with self.assertRaises(ValueError):
            self.t.frame(b"x", s.FRAME)
        self.t.frame(s.FRAME, s.FRAME)
        self.t.caption(0, "abc", 0, 40)
        self.t.refuse()
        with self.assertRaises(ValueError):
            s.save(self.path, self.t, 100)
        self.assertFalse(self.t.captions)
        self.assertFalse(self.t.pcm)
        self.assertFalse(self.path.exists())

    def test_limits_and_integrity(self):
        from unittest.mock import patch

        self.t.frame(s.FRAME, s.FRAME)
        self.t.caption(0, "late", 40, 50)
        with self.assertRaises(ValueError):
            self.t.encode()
        self.t.captions.clear()
        with patch.object(s, "CAP", 20), self.assertRaises(ValueError):
            s.save(self.path, self.t, 100)
        self.assertEqual(s.listing(self.path, 100), [])
        key = s.save(self.path, self.t, 100)
        with s.archive(self.path, 100) as db:
            db.execute("update runs set audio=x'00'")
        with self.assertRaises(ValueError):
            s.get(self.path, key, 100)

    def test_input_scope(self):
        for role in ("production", "../path", "real", "refusal"):
            with self.assertRaises(ValueError):
                s.Trace(REV, role, "ru", ["fixture", "fixture"])
        with self.assertRaises(ValueError):
            self.t.caption(0, "x" * 5000, 0, 1)


class Fake:
    def __init__(self, id_, audio):
        self.id = id_
        self.audio = audio
        self.events = asyncio.Queue()
        self.out = []

    async def send(self, data):
        event = json.loads(data)
        self.out.append(event)
        session = {
            "id": self.id,
            "model": "gpt-live-1.2",
            "delegation": {"type": "client"},
        }
        if event["type"] == "session.start":
            for value in [
                {"type": "session.started", "session": session},
                {
                    "type": "session.output_audio.delta",
                    "delta": base64.b64encode(self.audio).decode(),
                },
                {
                    "type": "session.output_transcript.delta",
                    "delta": self.id,
                    "start_ms": 0,
                    "end_ms": 40,
                },
            ]:
                self.events.put_nowait(value)
        if event["type"] == "session.close":
            self.events.put_nowait(
                {
                    "type": "session.closed",
                    "session": session,
                    "reason": "close_requested",
                    "usage": {"seconds": 1},
                }
            )

    async def recv(self):
        return json.dumps(await self.events.get())


class Bridge(unittest.IsolatedAsyncioTestCase):
    async def test_mutual_goodbye_stops_after_audio(self):
        left = Fake("Arrivederci.", b"abAB" * 480)
        right = Fake("Buona giornata!", b"cdCD" * 960)
        trace = s.Trace(REV, "garage", "it", ["gpt-live-1.2"] * 2)
        await s.bridge([left, right], trace, 70)
        self.assertEqual(trace.termination, "farewell")
        self.assertTrue(1680 <= len(trace.pcm) // 96 < 2800)
        self.assertEqual(len(trace.receipts), 2)

    async def test_buffered_silence_after_goodbyes(self):
        # The transport still delivers padded frames after both peers stop talking.
        voiced = b"abAB" * 480
        for trailing in (s.FRAME * 80, b"\x01\x00\xff\xff" * 38400):
            trace = s.Trace(REV, "brakes", "it", ["gpt-live-1.2"] * 2)
            await s.bridge(
                [
                    Fake("Arrivederci!\n\n", voiced + trailing),
                    Fake("arrivederci.\n\n", voiced + trailing),
                ],
                trace,
                50,
            )
            self.assertEqual(trace.termination, "farewell")
            self.assertEqual(len(trace.pcm) // 96, 1640)

    async def test_buffered_speech_must_play(self):
        voiced = b"abAB" * 480
        trace = s.Trace(REV, "brakes", "it", ["gpt-live-1.2"] * 2)
        await s.bridge(
            [
                Fake("Arrivederci!", voiced + s.FRAME * 45 + voiced),
                Fake("Arrivederci.", voiced),
            ],
            trace,
            51,
        )
        self.assertEqual(trace.termination, "time_limit")
        self.assertEqual(len(trace.pcm) // 96, 2040)

    async def test_unheard_goodbyes(self):
        class Future(Fake):
            async def recv(self):
                event = json.loads(await super().recv())
                if "end_ms" in event:
                    event["end_ms"] = 8000
                return json.dumps(event)

        trace = s.Trace(REV, "garage", "it", ["gpt-live-1.2"] * 2)
        await s.bridge(
            [Future("Arrivederci.", s.FRAME), Future("Buona serata!", s.FRAME)],
            trace,
            44,
        )
        self.assertEqual(trace.termination, "time_limit")
        self.assertEqual(trace.omitted_captions, 2)

    async def test_no_self_echo(self):
        left, right = Fake("caller", b"ab" * 960), Fake("secretary", b"cd" * 960)
        t = s.Trace(REV, "courier", "it", ["gpt-live-1.2"] * 2)
        await s.bridge([left, right], t, 5)
        for peer, other in [(left, right), (right, left)]:
            frames = [base64.b64decode(e["audio"]) for e in peer.out if "audio" in e]
            self.assertIn(other.audio, frames)
            self.assertNotIn(peer.audio, frames)
            self.assertEqual(peer.out[-1]["type"], "session.close")
        self.assertEqual(len(t.receipts), 2)
        self.assertEqual(t.termination, "time_limit")
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "pair.db"
            key = s.save(path, t, 100)
            result = s.get(path, key, 101)
            self.assertEqual(result["source"], "live_pair")
            self.assertEqual(len(result["captions"]), 2)
            t.receipts.pop(0)
            with self.assertRaises(ValueError):
                s.save(path, t, 102)
        self.assertNotIn("three minutes", str(right.out))
        self.assertEqual({x["text"] for x in t.captions}, {"caller", "secretary"})

    async def test_same_id_rejected(self):
        t = s.Trace(REV, "courier", "it", ["gpt-live-1.2"] * 2)
        with self.assertRaises(ValueError):
            await s.bridge([Fake("same", s.FRAME), Fake("same", s.FRAME)], t, 4)


if __name__ == "__main__":
    unittest.main()
