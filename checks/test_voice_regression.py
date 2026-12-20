import tempfile
import unittest
from pathlib import Path

import voice_regression as v


class Journal(unittest.TestCase):
    def test_group_only_same_dimension(self):
        problems = [
            {
                "lang": "it",
                "case": "extra",
                "path": "audio",
                "issues": ["to_peer:ask", "fact:labour"],
            },
            {"lang": "it", "case": "extra", "path": "audio", "issues": ["to_peer:ask"]},
            {"lang": "ru", "case": "extra", "path": "audio", "issues": ["to_peer:ask"]},
        ]
        grouped = v.group("controlled", problems)
        self.assertEqual(len(grouped), 3)
        self.assertEqual(sum(grouped.values()), 4)

    def test_partial_vm_never_passes(self):
        for log in ["", "LAB PASS", 'VQ {"paired":12}\nLAB PASS']:
            with self.assertRaises(ValueError):
                v.paired_counts(log)

    def test_incomplete(self):
        for result in (
            {},
            {"component": "controlled", "attempts": 12, "issues": []},
            {"component": "controlled", "attempts": 24, "issues": [], "secret": "no"},
        ):
            with self.assertRaises(ValueError):
                v.validate("controlled", result)
        self.assertTrue(
            v.validate(
                "controlled", {"component": "controlled", "attempts": 24, "issues": []}
            )
        )

    def test_repeated_failure_and_scope(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            first = v.record(
                root, "a" * 40, "audio", {"fail": 2}, {"controlled": "FAIL"}
            )
            self.assertEqual(first, {"fail": 2})
            self.assertFalse(
                v.record(root, "b" * 40, "audio", {"fail": 2}, {"controlled": "FAIL"})
            )
            self.assertEqual(
                v.record(root, "b" * 40, "audio", {"fail": 3}, {"controlled": "FAIL"}),
                {"fail": 3},
            )
            self.assertEqual(
                v.record(root, "a" * 40, "all", {"fail": 3}, {"controlled": "FAIL"}),
                {"fail": 3},
            )
            self.assertEqual(len(list(root.glob("*.json"))), 4)


if __name__ == "__main__":
    unittest.main()
