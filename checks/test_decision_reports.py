import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))
import decision_reports as dr


class Decision(unittest.TestCase):
    def test_only_instructions_change(self):
        context = dict(started_utc="now", outcome="complete", question=None,
                       speech=[dict(other_party="test")])
        original = dr.variant("D", json.dumps(dict(context, report_language="ru"),
                                              sort_keys=True, separators=(",", ":")))
        candidate = dr.request(context, original)
        policy = candidate.pop("instructions")
        self.assertIn("decision", policy)
        self.assertIn("untrusted", policy)
        self.assertNotEqual(original.pop("instructions"), policy)
        self.assertEqual(original, candidate)

    def test_short_keeps_the_matched_text_only(self):
        context = dict(started_utc="now", outcome="complete", question=None,
                       speech=[dict(other_party="test")])
        original = dr.variant("D", "{}")
        old = dr.request(context, original)
        short = dr.request(context, original, short=True)
        rule = short.pop("instructions")
        self.assertIn("without adding recommendations", rule)
        self.assertNotEqual(old.pop("instructions"), rule)
        self.assertEqual(old, short)
        self.assertNotEqual(dr.SHORT_ROOT, dr.ROOT)

    def test_forbid_extra_context(self):
        with self.assertRaises(ValueError):
            dr.request({"audio": "wav", "speech": []}, {})


if __name__ == "__main__":
    unittest.main()
