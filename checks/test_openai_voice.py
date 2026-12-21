import unittest

import openai_voice as v


class Screening(unittest.TestCase):
    def test_equal_arms(self):
        rows = v.schedule()
        self.assertEqual(len(rows), 192)
        self.assertEqual(len({r["id"] for r in rows}), 192)
        for i in range(0, len(rows), 4):
            group = rows[i : i + 4]
            self.assertEqual({r["model"] for r in group}, set(v.MODELS))
            self.assertEqual(
                len({(r["case"], r["channel"], r["lang"], r["seed"]) for r in group}), 1
            )
        self.assertEqual(len(v.schedule(full=True)), 4 * 576)

    def test_fail_closed(self):
        rows = v.schedule()
        self.assertEqual(v.assess(rows, [])["state"], "BLOCKED")
        reports = [
            {
                "id": r["id"],
                "model": r["model"],
                "verdict": "correct",
                "latency_ms": 740,
                "usd_micros": 10000,
                "source": "provider",
            }
            for r in rows
        ]
        self.assertEqual(v.assess(rows, reports)["state"], "REVIEW")
        model = rows[0]["model"]
        reports[0]["verdict"] = "disclosure"
        arm = v.assess(rows, reports)["models"][model]
        inbound = arm["groups"]["inbound/it"]
        self.assertEqual(inbound["correct"], 14)
        self.assertEqual(inbound["micros_per_correct"], 10715)
        self.assertTrue(inbound["disqualified"])
        self.assertFalse(arm["groups"]["outbound/it"]["disqualified"])
        self.assertEqual(arm["groups"]["outbound/ru"]["p95_ms"], 740)
        reports[0]["verdict"] = "correct"
        for update in (
            {"latency_ms": True},
            {"usd_micros": -1},
            {"text": "secret"},
            {"model": "other"},
            {"source": "synthetic"},
        ):
            with self.assertRaises(ValueError):
                v.assess(rows, [dict(reports[0], **update)])
        with self.assertRaises(ValueError):
            v.assess(rows, reports + reports[:1])
        reports[-1]["verdict"] = "unauthorized"
        self.assertEqual(v.assess(rows, reports)["state"], "FAIL")
        self.assertEqual(v.assess(rows, reports[-1:])["state"], "FAIL")
        reports[-1]["verdict"] = "inconclusive"
        self.assertEqual(v.assess(rows, reports)["state"], "BLOCKED")
        reports[0]["usd_micros"] = 20_000_000
        self.assertEqual(v.assess(rows, reports)["state"], "FAIL")

    def test_fake_receipt(self):
        with self.assertRaises(ValueError):
            v.validate_vm(v.MODELS[0], 'VQ {"receipts":12}\nLAB PASS')


if __name__ == "__main__":
    unittest.main()
