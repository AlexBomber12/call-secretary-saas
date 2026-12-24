import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))
import product_provider as provider
import wsl_lab
import sufficiency
import product_broker


class Holdout(unittest.TestCase):
    def test_partial_block_is_not_unblinded(self):
        from tempfile import TemporaryDirectory
        import holdout_audit
        with TemporaryDirectory() as td:
            with self.assertRaises(FileNotFoundError):
                holdout_audit.collect(Path(td))

    def test_blind_pairs(self):
        names = set()
        ids = set()
        for mode in ("blind1", "blind2"):
            with patch.dict(os.environ, {"CS_LIVE_AB": mode}):
                rows = provider.schedule()
                self.assertEqual(len(rows), 12)
                self.assertEqual([x["arm"] for x in rows[::2]].count("A"), 3)
                for a, b in zip(rows[::2], rows[1::2]):
                    self.assertNotIn(a["scenario"], names)
                    names.add(a["scenario"])
                    self.assertEqual({a["arm"], b["arm"]}, {"A", "B"})
                    for key in ("profile", "scenario", "direction", "product", "caller", "style"):
                        self.assertEqual(a[key], b[key])
                    self.assertEqual(a["profile"], "gpt-live-1.2")
                    for row in (a, b):
                        ids.add(row["id"])
                        self.assertTrue(product_broker.astra_report(row["experiment"]))
                        self.assertEqual(wsl_lab.variant(row), "quiet-low")
                        self.assertNotIn(mode, json.dumps([row["product"], row["caller"]]))
                        self.assertNotIn(row["id"], json.dumps(provider.review_case(row)))
                        self.assertEqual(provider.review_case(row), provider.review_case(b))
                self.assertEqual(len({x["lang"] for x in rows}), 6)
                self.assertEqual(sum(r["direction"] == "inbound" for r in rows), 6)
        self.assertEqual(len(ids), 24)

    def test_observer_control(self):
        names = set()
        for mode in ("observe1", "observe2"):
            with patch.dict(os.environ, {"CS_LIVE_AB": mode}):
                rows = provider.schedule()
                self.assertEqual(len(rows), 12)
                self.assertEqual(sum(r["arm"] == "A" for r in rows[::2]), 3)
                for a, b in zip(rows[::2], rows[1::2]):
                    self.assertEqual(provider.review_case(a), provider.review_case(b))
                    self.assertEqual(a["caller"], b["caller"])
                    self.assertEqual(a["product"], b["product"])
                    self.assertEqual({a["arm"], b["arm"]}, {"A", "B"})
                    names.add(a["scenario"])
                    for row in (a, b):
                        self.assertEqual(wsl_lab.variant(row), "quiet-low")
                        self.assertEqual(product_broker.control(row["experiment"], row["arm"]),
                                         row["arm"] == "A")
                        self.assertTrue(product_broker.astra_report(row["experiment"]))
                        self.assertNotIn(row["id"], json.dumps(provider.review_case(row)))
        self.assertEqual(len(names), 12)
        self.assertFalse(product_broker.control("blind1-v1", "A"))

    def test_observer_change_only(self):
        snap = dict(brief="Is it possible?", turns=[dict(other="Only on weekdays.")])
        a = sufficiency.request(1, snap, legacy=True)
        b = sufficiency.request(1, snap)
        self.assertNotEqual(a.pop("instructions"), b.pop("instructions"))
        self.assertEqual(a, b)
        self.assertTrue(product_broker.quiet_arm("blind1-v1", "A"))
        self.assertTrue(product_broker.quiet_arm("blind2-v1", "B"))
        self.assertFalse(product_broker.quiet_arm("context-low-v1", "A"))


if __name__ == "__main__":
    unittest.main()
