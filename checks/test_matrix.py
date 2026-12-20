"""Regression probes for selection, shared failures and unavailable dependencies."""

import unittest
from matrix import commands, results, select


class Acceptance(unittest.TestCase):
    def test_extension_commands(self):
        for mode in ("quick", "sip", "identity", "mcp"):
            self.assertEqual(commands(None)[mode][-1], mode)

    def test_select(self):
        self.assertEqual(len(select([])), 17)
        self.assertEqual(select(["T16"]), {"T16": ("faults", "full", "reference")})
        with self.assertRaises(ValueError):
            select(["L00"])

    def test_failure_is_never_hidden(self):
        selected = select(["T07", "T16"])
        self.assertEqual(
            results(
                selected, {"faults": "FAIL", "full": "PASS", "reference": "BLOCKED"}
            ),
            {"T07": "FAIL", "T16": "FAIL"},
        )
        self.assertEqual(
            results(selected, {"faults": "PASS", "full": "PASS"}),
            {"T07": "PASS", "T16": "BLOCKED"},
        )
        self.assertIsNone(commands(None)["reference"])


if __name__ == "__main__":
    unittest.main()
