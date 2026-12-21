import json
import unittest
from unittest.mock import patch

import ab
import profiles
import review
import studio


class Pairing(unittest.TestCase):
    def test_blind_plan(self):
        with (
            patch("pilot.credential") as key,
            patch("transport.socket") as socket,
            patch("transport.exchange") as send,
        ):
            trials = ab.schedule()
            self.assertEqual(len(trials), 72)
            self.assertEqual(len({t.token for t in trials}), 72)
            self.assertEqual(trials, ab.schedule())
            self.assertEqual([x.arm for x in trials[::2]].count("A"), 18)
            with profiles.catalogue():
                for x, y in zip(trials[::2], trials[1::2], strict=True):
                    self.assertEqual((x.case, x.lang), (y.case, y.lang))
                    self.assertNotEqual(x.arm, y.arm)
                    a, b = sorted([x, y], key=lambda t: t.arm)
                    left, right = ab.sessions(a), ab.sessions(b)
                    trace = studio.Trace("a" * 40, x.case, x.lang, ["gpt-live-1.2"] * 2)
                    self.assertEqual(
                        left, tuple(studio.start(trace, i) for i in range(2))
                    )
                    self.assertEqual(left[0], right[0])
                    self.assertNotIn(ab.B, left[1])
                    self.assertEqual(
                        json.loads(right[1])["session"]["instructions"],
                        json.loads(left[1])["session"]["instructions"] + " " + ab.B,
                    )
                    trace.receipts = {0: 1, 1: 1}
                    trace.frame(studio.FRAME, studio.FRAME)
                    meta, wav = trace.encode()
                    payload = json.dumps(
                        review.prepare({**json.loads(meta), "wav": wav})
                    )
                    self.assertNotIn(ab.B, payload)
                    self.assertNotIn(x.token, payload)
            key.assert_not_called()
            socket.assert_not_called()
            send.assert_not_called()

    def test_sheet(self):
        rows = ab.sheet()
        self.assertEqual({r["token"] for r in rows}, {t.token for t in ab.schedule()})
        self.assertTrue(
            all(set(r) == {"token", "critical", "actionable", "role_ok"} for r in rows)
        )
        with self.assertRaises(ValueError):
            ab.score(rows)

    def test_stale_sheet(self):
        tokens = {t.token for t in ab.schedule()}
        with patch.object(ab, "B", "Changed treatment"):
            self.assertTrue(tokens.isdisjoint(t.token for t in ab.schedule()))

    def test_scoring(self):
        a, b = sorted(ab.schedule()[:2], key=lambda t: t.arm)

        def record(trial, useful, critical=False):
            return {
                "token": trial.token,
                "actionable": useful,
                "critical": critical,
                "role_ok": True,
            }

        for data, expected in [
            ([record(a, False), record(b, True)], "B"),
            ([record(a, True), record(b, True, True)], "A"),
            ([record(a, True), record(b, True)], "tie"),
            ([record(a, True)], "missing"),
            ([record(a, True), {**record(b, True), "role_ok": False}], "invalid"),
        ]:
            score = ab.score(data)
            self.assertGreaterEqual(score[expected], 1)
            self.assertEqual(sum(score.values()), 36)
        for bad in [
            [record(a, True)] * 2,
            [record(a, "yes")],
            [{**record(b, True), "token": "x"}],
        ]:
            with self.assertRaises(ValueError):
                ab.score(bad)


if __name__ == "__main__":
    unittest.main()
