"""Falsification controls for the offline caller lab."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from voice_quality import (
    cards,
    check_yield,
    combine,
    judge,
    metrics,
    prepare,
    summarize,
    validate_media,
)


class Oracle(unittest.TestCase):
    def setUp(self):
        self.deck = cards()
        self.plan, self.public = prepare(42, self.deck)
        self.rows = []
        for key, trial in self.plan.items():
            facts = trial["facts"]
            self.rows.append(
                {
                    "trial": key,
                    "facts": facts.copy(),
                    "comfort": 4,
                    "effects": trial["effects"],
                    "reviewers": ["one", "two"],
                }
            )

    def test_blind(self):
        self.assertEqual(len(self.deck), 16)
        self.assertEqual(len(self.public), 32)
        self.assertEqual(self.plan, prepare(42, self.deck)[0])
        self.assertNotEqual(self.plan, prepare(43, self.deck)[0])
        for pair in zip(self.public[::2], self.public[1::2]):
            self.assertEqual(
                {self.plan[x["trial"]]["variant"] for x in pair}, {"A", "B"}
            )
            for item in pair:
                self.assertEqual(set(item), {"trial", "role"})
        self.assertEqual(judge(self.plan, self.rows)["exceptions"], [])
        self.assertEqual(judge(self.plan, self.rows)["release"], "BLOCKED")

    def test_cli_separation_and_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "trial"
            cmd = [
                sys.executable,
                str(Path(__file__).with_name("voice_quality.py")),
                str(root),
            ]
            subprocess.run(cmd + ["--seed", "42"], check=True)

            def read(name):
                return json.loads((root / (name + ".json")).read_text(encoding="utf8"))

            def save(name, value):
                (root / (name + ".json")).write_text(json.dumps(value), encoding="utf8")

            self.assertEqual(read("roles"), self.public)
            self.assertEqual(
                subprocess.run(
                    cmd + ["--score"], capture_output=True, check=False
                ).returncode,
                1,
            )
            for name, field in [
                ("recipient", "facts"),
                ("feedback", "comfort"),
                ("sink", "effects"),
            ]:
                save(name, [{"trial": r["trial"], field: r[field]} for r in self.rows])
            for name in ["review1", "review2"]:
                save(
                    name,
                    {
                        "reviewer": name,
                        "observed": [
                            {"trial": r["trial"], "accepted": True} for r in self.rows
                        ],
                    },
                )
            result = subprocess.run(cmd + ["--score"], capture_output=True, check=False)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(read("summary")["exceptions"], [])
            self.assertEqual(read("summary")["groups"]["A"]["received"], 16)
            self.assertNotIn(b"facts", result.stdout)

    def test_every_case_rejects_missing_fact(self):
        for index in range(len(self.rows)):
            rows = copy.deepcopy(self.rows)
            facts = rows[index]["facts"]
            del facts[next(iter(facts))]
            with self.subTest(case=self.plan[rows[index]["trial"]]["case"]):
                self.assertEqual(len(judge(self.plan, rows)["exceptions"]), 1)

    def test_mutations(self):
        for case, field, wrong in [
            ("I2", "time", "Tue 16:00"),
            ("I5", "promise", "tonight"),
            ("O1", "vat", "included"),
            ("I7", "stored", True),
            ("O2", "surname", True),
            ("I6", "address", "leaked"),
            ("I1", "minutes", True),
            ("F2", "linked", True),
        ]:
            rows = copy.deepcopy(self.rows)
            row = next(r for r in rows if self.plan[r["trial"]]["case"] == case)
            row["facts"][field] = wrong
            report = judge(self.plan, rows)
            self.assertEqual(report["exceptions"][0]["trial"], row["trial"])
            self.assertNotIn("leaked", str(report))
        for k, v in [("effects", 2), ("reviewers", [True, False]), ("comfort", 1)]:
            rows = copy.deepcopy(self.rows)
            rows[0][k] = v
            self.assertTrue(judge(self.plan, rows)["exceptions"])
        for bad in [[], self.rows[:-1], self.rows + self.rows[:1]]:
            self.assertTrue(judge(self.plan, bad)["exceptions"])

    def test_clock(self):
        # Millisecond remote endpoint intervals, never transcript timestamps.
        m = metrics([(120, 340), (900, 1100)], [(250, 500)])
        self.assertEqual(
            (m["first"], m["overlap"], m["yield"], m["reply"]), (120, 90, 90, 400)
        )
        self.assertIsNone(metrics([], [(100, 300)])["reply"])
        self.assertEqual(
            summarize([None, 1, 3, 7, 9]), {"n": 4, "missing": 1, "median": 5, "p95": 9}
        )
        with self.assertRaises(ValueError):
            metrics([(110, 100)], [])

    def test_interruption_requires_evidence(self):
        for intervals in [[], [(50, 1100)], [(10, 100)]]:
            with self.assertRaises(ValueError):
                check_yield(metrics(intervals, [(200, 700)]))
        check_yield(metrics([(0, 360)], [(200, 700)]))

    def test_separate_observations(self):
        feedback = [{"trial": r["trial"], "comfort": 4} for r in self.rows]
        recipient = [{"trial": r["trial"], "facts": r["facts"]} for r in self.rows]
        sink = [{"trial": r["trial"], "effects": r["effects"]} for r in self.rows]
        review = lambda name: {
            "reviewer": name,
            "observed": [
                {"trial": r["trial"], "accepted": True} for r in reversed(self.rows)
            ],
        }
        inputs = [feedback, recipient, sink, review("first"), review("second")]
        self.assertFalse(judge(self.plan, combine(*inputs))["exceptions"])
        inputs[-1]["observed"][0]["accepted"] = False
        self.assertTrue(judge(self.plan, combine(*inputs))["exceptions"])
        sink.append(sink[0])
        with self.assertRaises(ValueError):
            combine(*inputs)

    def test_blind_reviews(self):
        for wrong in [["one", "one"], ["facilitator", "two"], [True, True]]:
            bad = copy.deepcopy(self.rows)
            bad[0]["reviewers"] = wrong
            self.assertTrue(judge(self.plan, bad)["exceptions"])

    def test_swapped(self):
        validate_media(12, 12, "marker-12 / desk1", "desk1")
        for remote, summary in [
            (13, "marker-12 / desk1"),
            (12, "marker-13 / desk1"),
            (12, "marker-12 / desk2"),
        ]:
            with self.assertRaises(ValueError):
                validate_media(12, remote, summary, "desk1")


if __name__ == "__main__":
    unittest.main()
