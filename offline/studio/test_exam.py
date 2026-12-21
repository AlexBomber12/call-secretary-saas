import base64
import io
import json
import tempfile
import unittest
import wave
from pathlib import Path

import exam


class Exam(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for lang in ("ru", "it"):
            for side in (0, 1):
                with wave.open(str(self.root / f"{lang}-{side}.wav"), "wb") as w:
                    w.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                    w.writeframes(
                        bytes(3200)
                        + (b"ab" * 10 + b"AB" * 10 if side else b"CD" * 10 + b"cd" * 10)
                        * 1600
                        + bytes(6400)
                    )
        self.pack = exam.prepare(self.root, 33)

    def test_blind(self):
        self.assertEqual(len(self.pack), 16)
        self.assertEqual(len({x.key for x in self.pack}), 16)
        self.assertNotEqual(self.pack, exam.prepare(self.root, 34))
        for x in self.pack:
            req = exam.request(x)
            self.assertFalse(req["store"])
            self.assertNotIn(x.key, json.dumps(req))
            self.assertNotIn("expected", json.dumps(req))
            if x.audio:
                audio, text = req["input"][0]["content"]
                self.assertEqual(
                    base64.b64decode(audio["audio_url"].split(",")[1]), x.audio
                )
                self.assertNotIn("три минуты", text["text"])
                with wave.open(io.BytesIO(x.audio)) as w:
                    self.assertEqual(w.getparams()[:3], (1, 2, 8000))
                    raw = w.readframes(w.getnframes())
                    if x.label == "pause":
                        self.assertEqual(x.at, 4000)
                    self.assertEqual(raw[:2], b"ab")
                    self.assertEqual(raw[-2:], b"cd")
                    self.assertEqual(raw.count(b"cd"), 16000)
                    self.assertEqual(bytes(4 * 16000) in raw, x.label == "pause")

    def test_score(self):
        answers = {x.key: (x.label, x.at) for x in self.pack}
        self.assertTrue(exam.score(self.root, self.pack, answers)["qualified"])
        bad = next(x for x in self.pack if x.label == "pause")
        clean = next(x for x in self.pack if x.label == "ok")
        answers[bad.key] = ("pause", 0)
        answers[clean.key] = ("pause", 0)
        r = exam.score(self.root, self.pack, answers)
        self.assertFalse(r["qualified"])
        self.assertEqual((r["false_alarm"], r["bad_location"]), (1, 1))
        self.assertFalse(exam.score(self.root, self.pack[:-1], answers)["qualified"])
        self.assertFalse(exam.score(self.root, self.pack, {})["qualified"])
        self.assertFalse(
            exam.score(self.root, self.pack, {x.key: ("ok", None) for x in self.pack})[
                "qualified"
            ]
        )

    def test_dc_and_padding(self):
        for noise in (b"\x01\x00", b"ab"):
            with wave.open(str(self.root / "it-1.wav"), "wb") as w:
                w.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                w.writeframes(noise * 16000)
            with self.assertRaises(ValueError):
                exam.prepare(self.root, 33)

    def test_false_qualification(self):
        from dataclasses import replace

        altered = [replace(x, label="ok", at=None) for x in self.pack]
        self.assertFalse(
            exam.score(self.root, altered, {x.key: ("ok", None) for x in altered})[
                "qualified"
            ]
        )
        self.assertFalse(
            exam.score(
                self.root,
                self.pack,
                {x.key: (x.label, 999 if x.label == "ok" else x.at) for x in self.pack},
            )["qualified"]
        )

    def test_independent_requests(self):
        calls = []

        def exchange(body):
            calls.append(body)
            return {
                "status": "completed",
                "model": exam.MODEL,
                "output": [
                    {
                        "type": "message",
                        "role": "assistant",
                        "content": [
                            {"type": "output_text", "text": '{"label":"ok","at":null}'}
                        ],
                    }
                ],
            }

        result = exam.evaluate(self.root, 33, exchange)
        self.assertEqual(len(calls), 16)
        self.assertTrue(all(len(item["input"]) == 1 for item in calls))
        self.assertEqual(result["miss"], 8)
        self.assertFalse(result["qualified"])
        calls.clear()

        def missing(body):
            calls.append(body)
            raise TimeoutError

        with self.assertRaises(TimeoutError):
            exam.evaluate(self.root, 33, missing)
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            exam.evaluate(self.root, 33, lambda body: {})["inconclusive"], 16
        )

    def test_protocol(self):
        msg = {
            "status": "completed",
            "model": "gpt-6.3-astra",
            "output": [
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [
                        {"type": "output_text", "text": '{"label":"ok","at":null}'}
                    ],
                }
            ],
        }
        self.assertEqual(exam.parse(msg), ("ok", None))
        for text in [
            '{"label":"ok","at":true}',
            '{"label":"ok","at":null,"label":"pause"}',
            "{}",
            "inconclusive",
        ]:
            msg["output"][0]["content"][0]["text"] = text
            with self.assertRaises(ValueError):
                exam.parse(msg)


if __name__ == "__main__":
    unittest.main()
