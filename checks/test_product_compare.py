import json
import unittest
from collections import Counter

import controlled
import product_compare as p


class Comparison(unittest.TestCase):
    def test_schedule(self):
        for pilot, size in ((True, 12), (False, 72)):
            rows = list(p.plan(pilot))
            self.assertEqual(len(rows), size)
            self.assertEqual(len({r["id"] for r in rows}), size)
            self.assertEqual(len({r["lang"] for r in rows}), 6)
            self.assertEqual(
                Counter(r["direction"] for r in rows),
                {"inbound": size // 2, "outbound": size // 2},
            )
            self.assertEqual(len({r["style"] for r in rows}), 3)
            for a, b in zip(rows[::2], rows[1::2]):
                self.assertEqual({a["profile"], b["profile"]}, set(p.ARMS.values()))
                for key in ("caller", "product", "scenario", "lang", "direction"):
                    self.assertEqual(a[key], b[key])
                self.assertEqual(a["caller"]["session"]["model"], "gpt-live-1.2")
                self.assertNotIn("instructions", a["product"])
                if a["direction"] == "inbound":
                    self.assertNotIn("title", a["product"])
                else:
                    self.assertTrue(0 < len(a["product"]["title"]) <= 500)
                    self.assertNotIn(a["product"]["title"], str(a["caller"]))

    def test_no_false_matches(self):
        model = p.ARMS["duplex-live"]
        rows = []
        for lang in controlled.LINES:
            for case in controlled.CASES:
                marker = {"case": case, "lang": lang}
                rows.extend(
                    [
                        {**marker, "phase": "start"},
                        {
                            **marker,
                            "caller": "gpt-live-1.2",
                            "synthetic": True,
                            "seconds": 5,
                        },
                        {**marker, "phase": "checked"},
                    ]
                )
        rows.extend(
            [
                {"profile": model, "receipts": 12, "paid": False},
                {"paired": 12, "provider": "closed-vocabulary", "release": "BLOCKED"},
            ]
        )

        def audit(events):
            log = "PASS NIC-less canary\nPASS SIPp denied conflicting destination\n"
            return p.audit(
                model,
                log
                + "".join("VQ " + json.dumps(e) + "\n" for e in events)
                + "LAB PASS\n",
            )

        self.assertEqual(audit(rows), 12)
        for mutation in [
            dict(rows[1], synthetic=False),
            rows[4],
            dict(rows[1], seconds=True),
            dict(rows[1], caller="other"),
        ]:
            with self.assertRaises(ValueError):
                audit([rows[0], mutation, *rows[2:]])
        for bad in (rows[1:], rows + [rows[1]], rows[:1] + rows[2:]):
            with self.assertRaises(ValueError):
                audit(bad)


if __name__ == "__main__":
    unittest.main()
