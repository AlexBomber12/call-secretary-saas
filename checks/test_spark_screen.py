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

    def test_carry(self):
        with tempfile.TemporaryDirectory() as d:
            old = Path(d) / "old"
            new = Path(d) / "new"
            rows = s.plan()
            with self.assertRaises(s.Stop):
                s.carry(old, new)
            for i, cost in enumerate((20000, 22500)):
                s.reserve(old, rows[i])
                s.settle(
                    old,
                    rows[i],
                    cost,
                    {},
                    "correct" if i else "inconclusive",
                    845 if i else None,
                )
            s.reserve(old, rows[2])
            retained = old.read_bytes()
            s.carry(old, new)
            self.assertEqual(retained, old.read_bytes())
            self.assertEqual(s.summary(new)["prior_ceiling_micros"], 13042500)
            self.assertEqual(s.summary(new)["remaining_micros"], 86957500)
            with self.assertRaises(s.Stop):
                s.carry(old, new)
            with self.assertRaises(s.Stop):
                s.reserve(new, rows[0])
            next_rows = s.plan(True)
            self.assertEqual(next_rows[0]["model"], s.MODELS[3])
            self.assertEqual(
                len({x["id"] for x in rows} & {x["id"] for x in next_rows}), 0
            )
            for r in next_rows[:6]:
                s.reserve(new, r)
                s.settle(new, r, s.HOLD, {}, "incorrect", 500)
            with self.assertRaises(s.Stop):
                s.reserve(new, next_rows[6])

    def test_follow_on(self):
        with tempfile.TemporaryDirectory() as d:
            old = Path(d) / "second"
            new = Path(d) / "third"
            with s.db(old) as db:
                db.execute("create table prior(ceiling integer)")
                db.execute("insert into prior values(13042500)")
            rows = s.plan(True)
            for i, r in enumerate(rows[:25]):
                s.reserve(old, r)
                s.settle(old, r, 35000, {}, "correct", 750)
            with self.assertRaises(s.Stop):
                s.continuation(old, new)
            s.reserve(old, rows[25])
            raw = old.read_bytes()
            s.continuation(old, new)
            self.assertEqual(old.read_bytes(), raw)
            self.assertEqual(s.summary(old)["held_micros"], s.HOLD)
            self.assertEqual(s.summary(new)["excluded"], [rows[25]["id"]])
            self.assertEqual(
                s.summary(new)["remaining_micros"], s.summary(old)["remaining_micros"]
            )
            self.assertEqual(s.observations(new), s.observations(old))
            for r in rows[:26] + rows[27:28]:
                with self.assertRaises(s.Stop):
                    s.reserve(new, r)
            s.reserve(new, rows[26])
            with self.assertRaises(s.Stop):
                s.reserve(new, rows[27])
            with self.assertRaises(s.Stop):
                s.continuation(old, new)
            for i, row in enumerate(rows[26:]):
                if i:
                    s.reserve(new, row)
                s.settle(new, row, 5000, {}, "incorrect", 100)
            self.assertEqual(len(s.observations(new)), 191)
            self.assertEqual(
                s.summary(new)["remaining_micros"],
                100000000 - 26042500 - 25 * 35000 - 166 * 5000,
            )
            with self.assertRaises(s.Stop):
                s.reserve(new, rows[25])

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
