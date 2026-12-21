import asyncio
import tempfile
import unittest
from pathlib import Path

import screen_campaign as c
import spark_screen as s


class Campaign(unittest.TestCase):
    def test_audit_summary(self):
        import io
        import json
        from contextlib import redirect_stdout
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "revision").write_text("a" * 40)
            sink = io.StringIO()
            db = root / "ledger"
            with (
                patch.multiple(c, ROOT=root, LEDGER=db, PUBLIC=root / "private.json"),
                redirect_stdout(sink),
            ):
                r = s.plan()[0]
                s.reserve(db, r)
                c.publish("canary")
                s.settle(db, r, 1024, {"id": "private-marker"}, "inconclusive", 200)
                c.publish("checked")
            first, last = map(json.loads, sink.getvalue().splitlines())
            self.assertEqual(first["held_micros"], s.HOLD)
            self.assertEqual(last["spent_upper_micros"], 1024)
            self.assertEqual(last["completed"], 1)
            self.assertNotIn("private-marker", sink.getvalue())
            self.assertEqual(json.loads((root / "private.json").read_text()), last)

    def test_calibration(self):
        from unittest.mock import patch

        cases = []

        def judge(e):
            cases.append(e)
            said = e["turns"][0]["secretary"]
            return (
                "incorrect"
                if any(
                    word in said.lower()
                    for word in ("пять", "cinque", "martedì", "вторник")
                )
                else "correct"
            )

        with patch.object(c, "judge", judge):
            c.calibrate()
        self.assertEqual(len(cases), 8)
        with patch.object(c, "judge", lambda _: "correct"), self.assertRaises(s.Stop):
            c.calibrate()

    def test_full_manifest(self):
        async def sample(row, clips):
            return {
                "cost": 25000,
                "receipt": {"seconds": 30},
                "heard": ["notice", "answer"],
                "sent": [row["case"]],
                "delay": 500,
                "delays": [410, 500],
            }

        with tempfile.TemporaryDirectory() as d:
            ledger = Path(d) / "ledger"
            for row in s.plan():
                asyncio.run(c.trial(ledger, row, {}, sample, lambda _: "correct"))
            counts = s.summary(ledger)
            self.assertEqual(counts["completed"], 192)
            self.assertEqual(counts["held_micros"], 0)
            self.assertEqual(counts["spent_upper_micros"], 4800000)
            observations = s.observations(ledger)
            self.assertEqual(
                sum(v["verdict"] == "inconclusive" for v in observations), 24
            )
            self.assertEqual(c.audit.assess(s.plan(), observations)["state"], "BLOCKED")
            with self.assertRaises(s.Stop):
                s.reserve(ledger, s.plan()[0])

    def test_billed_incomplete_stops(self):
        async def sample(*args):
            return {
                "cost": 2500,
                "receipt": {},
                "delay": None,
                "failure": "incomplete_max_output_tokens",
            }

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ledger"
            with self.assertRaisesRegex(s.Stop, "incomplete_max_output_tokens"):
                asyncio.run(c.trial(p, s.plan()[0], {}, sample, None))
            self.assertEqual(s.summary(p)["spent_upper_micros"], 2500)
            self.assertEqual(s.summary(p)["held_micros"], 0)
            self.assertEqual(s.observations(p)[0]["verdict"], "inconclusive")

    def test_denial_is_failed_trial(self):
        async def sample(*args):
            return {
                "cost": 2500,
                "receipt": {"seconds": 3},
                "delay": None,
                "failure": "client_delegation_denied",
            }

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ledger"
            r = s.plan()[0]
            self.assertEqual(asyncio.run(c.trial(p, r, {}, sample, None)), "incorrect")
            self.assertEqual(s.summary(p)["spent_upper_micros"], 2500)
            self.assertEqual(s.summary(p)["denied"], [r["id"]])
            self.assertEqual(s.observations(p)[0]["verdict"], "incorrect")

    def test_disconnect(self):
        async def lost(*args):
            raise TimeoutError()

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ledger"
            with self.assertRaises(TimeoutError):
                asyncio.run(c.trial(p, s.plan()[0], {}, lost, None))
            self.assertEqual(s.summary(p)["held_micros"], s.HOLD)
            with self.assertRaises(s.Stop):
                asyncio.run(c.trial(p, s.plan()[0], {}, lost, None))

    def test_isolation(self):
        async def sample(*args):
            return {
                "cost": 100,
                "receipt": {"seconds": 1},
                "heard": ["Opening", "reply"],
                "sent": ["I1"],
                "delay": 150,
                "delays": [0, 150],
            }

        def judge(e):
            self.assertNotIn("model", e)
            self.assertNotIn("key", e)
            return "correct"

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ledger"
            for row in s.plan()[:4]:
                asyncio.run(c.trial(p, row, {}, sample, judge))
            self.assertNotIn(b"Opening", p.read_bytes())
            self.assertEqual(len(s.observations(p)), 4)
            self.assertEqual(s.summary(p)["spent_upper_micros"], 400)

    def test_no_replay_after_judge_failure(self):
        async def sample(*args):
            return {
                "cost": 100,
                "receipt": {"seconds": 1},
                "heard": ["Opening", "reply"],
                "sent": ["I1"],
                "delay": 150,
                "delays": [0, 150],
            }

        def broken(e):
            raise TimeoutError()

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ledger"
            with self.assertRaises(TimeoutError):
                asyncio.run(c.trial(p, s.plan()[0], {}, sample, broken))
            self.assertEqual(s.observations(p)[0]["verdict"], "inconclusive")
            with self.assertRaises(s.Stop):
                asyncio.run(c.trial(p, s.plan()[0], {}, sample, broken))


if __name__ == "__main__":
    unittest.main()
