import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import control
import dialogue as d
import judge

sys.path.append(str(Path(__file__).resolve().parents[2] / "checks"))
import qualification as q


class Qualification(unittest.TestCase):
    def test_commands(self):
        for command in [
            "qualify",
            "qualify qwen25",
            "qualify qwen4",
            "qualify mistral",
            "audio it",
            "audio ru",
        ]:
            self.assertEqual(control.parse(command), command.split())
        for command in [
            "qualify gpt-oss",
            "qualify qwen4 extra",
            "audio en",
            "audio ru x",
            "qualify http://host",
            "audio",
            "seeded",
        ]:
            with self.assertRaises(ValueError):
                control.parse(command)
        self.assertIn("seeded", control.docker(b"seeded", "sha256:" + "a" * 64))

    def test_pins(self):
        for key in ("mistral", "qwen4", "qwen25"):
            model, digest = q.PINS[key]
            self.assertNotEqual(model, d.MODEL)
            good = {"name": model, "digest": digest}
            q.check(key, {"models": [good]})
            for bad in [
                [],
                [good, good],
                [dict(good, digest="stale")],
                [dict(good, remote_model="remote")],
            ]:
                with self.assertRaises(d.Failure):
                    q.check(key, {"models": bad})

    def test_audio(self):
        def echo(service, mode, *, data):
            calls.append(mode)
            if service == "tts":
                return data
            return json.dumps({"heard": json.loads(data)["text"]}).encode()

        for lang in ("it", "ru"):
            calls = []
            with redirect_stdout(io.StringIO()):
                self.assertEqual(q.audio(lang, echo), 0)
            self.assertIn("seeded", calls)
            self.assertIn("listen-" + lang, calls)
            self.assertLessEqual(len(calls), 18)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(q.audio("ru", lambda *a, **k: b'{"heard":"sensitive"}'), 1)
        self.assertNotIn("sensitive", out.getvalue())

    @patch.object(d, "memory")
    def test_reader(self, memory):
        pin = {"name": judge.MODEL, "digest": judge.DIGEST}
        messages = []

        def api(path, payload=None):
            if path == "/api/ps":
                return {"models": []}
            if path == "/api/tags":
                return {"models": [pin]}
            messages.append(payload)
            return {
                "model": judge.MODEL,
                "done": True,
                "done_reason": "stop",
                "message": {"role": "assistant", "content": "A"},
            }

        out = io.StringIO()
        with patch.object(d, "api", api), redirect_stdout(out):
            self.assertEqual(q.qualify(), 1)
            self.assertEqual(len(messages), 84)
            for item in messages:
                self.assertEqual(item["model"], judge.MODEL)
                self.assertEqual(len(item["messages"]), 2)
                self.assertEqual(
                    set(json.loads(item["messages"][1]["content"])),
                    {"language", "message"},
                )
            self.assertLess(len(out.getvalue()), 3800)
            pin["remote_host"] = "forbidden"
            with self.assertRaises(d.Failure):
                q.qualify()
            self.assertEqual(len(messages), 84)


if __name__ == "__main__":
    unittest.main()
