"""Configuration and denial tests. Never read credentials or call a provider."""

import sys
import unittest
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server"))
from routes import plan, review


def example(i):
    return {
        "carrier": "carrier-" + str(i),
        "ingress": "desk_" + str(i),
        "did": "+39060000" + str(i),
        "assignment": str(uuid4()),
        "workspace": str(uuid4()),
        "hold_micro_eur": 100000,
    }


class Plan(unittest.TestCase):
    def test_only_the_necessary_fields_reach_each_process(self):
        a, b = example(1), example(2)
        result = plan([a, b])
        self.assertEqual(result, plan([a, b]))
        self.assertEqual(
            [x["assignment"] for x in result], [a["assignment"], b["assignment"]]
        )
        self.assertTrue(all(x["continuous"] for x in result))
        self.assertNotIn("workspace", result[0])
        self.assertEqual(result[1]["carrier"], b["carrier"])
        self.assertNotIn("continuous", a)
        self.assertEqual(len(plan([a, dict(b, carrier=a["carrier"])])), 2)

    def test_preview_identifies_both_recipients(self):
        a, b = example(1), example(2)
        before = review([a, b])
        a["workspace"], b["workspace"] = b["workspace"], a["workspace"]
        self.assertNotEqual(before[1], review([a, b])[1])

    def test_never_guess_or_merge(self):
        a, b = example(1), example(2)
        for k in ("assignment", "workspace", "ingress", "did"):
            with self.subTest(k=k), self.assertRaises(ValueError):
                plan([a, dict(b, **{k: a[k]})])
        for k, v in (
            ("assignment", str(uuid4()).upper()),
            ("workspace", "0" * 32),
            ("ingress", "bad;"),
            ("carrier", "../secret"),
            ("password", "x"),
            ("did", "+39012345x"),
            ("hold_micro_eur", True),
            ("hold_micro_eur", 200001),
        ):
            with self.subTest(k=k), self.assertRaises(ValueError):
                plan([dict(a, **{k: v})])
        with self.assertRaises(ValueError):
            plan([])


if __name__ == "__main__":
    unittest.main()
