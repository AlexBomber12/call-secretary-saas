import tempfile
import unittest
from pathlib import Path

import spark_screen as s


class Gate(unittest.TestCase):
    def test_hold_survives_restart(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ledger"
            a, b = s.plan()[:2]
            s.reserve(p, a)
            for row in (a, b):
                with self.assertRaises(s.Stop):
                    s.reserve(p, row)
            with self.assertRaises(s.Stop):
                s.settle(p, b, 123, {}, "incorrect", 400)
            s.settle(p, a, 123, {}, "incorrect", 400)
            with self.assertRaises(s.Stop):
                s.reserve(p, a)
            s.reserve(p, b)
            self.assertEqual(s.summary(p)["spent_upper_micros"], 123)

    def test_cap(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ledger"
            for row in s.plan()[:7]:
                s.reserve(p, row)
                s.settle(p, row, 13_000_000, {}, "incorrect", 1)
            with self.assertRaises(s.Stop):
                s.reserve(p, s.plan()[7])

    def test_usage(self):
        m = s.MODELS[2]
        self.assertEqual(s.tokens(m, {"input_tokens": 100, "output_tokens": 80}), 8320)
        self.assertEqual(s.seconds({"seconds": 12}), 10000)
        for v in (
            {},
            {"seconds": True},
            {"seconds": 0},
            {"seconds": 30, "active_seconds": 90},
            {"seconds": -1},
        ):
            with self.assertRaises(s.Stop):
                s.seconds(v)
        for n in (False, -1, 513, None):
            with self.assertRaises(s.Stop):
                s.tokens(m, {"input_tokens": 1, "output_tokens": n})

    def test_fixed_pack(self):
        rows = s.plan()
        self.assertEqual(len(rows), 192)
        self.assertEqual([r["model"] for r in rows[:4]], list(s.MODELS))
        for r in rows:
            self.assertIn(r["case"], s.LINES)
            self.assertNotIn(s.line(r), s.instructions(r))
            pcm = b"\x00\x10" * 8000
            x = s.channel(pcm, r)
            self.assertEqual(x, s.channel(pcm, r))
            self.assertEqual(len(x), 48000)
            self.assertEqual(x == pcm * 3, r["channel"] == "clean")


if __name__ == "__main__":
    unittest.main()
