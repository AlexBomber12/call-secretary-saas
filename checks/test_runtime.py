import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server/runtime"))
from gateway import registration, render


class Carrier(unittest.TestCase):
    def test_exact_status(self):
        for state in ("Registered", "Rejected", "Unregistered"):
            line = (
                "  pilot/sip:Registered.invalid:5060    credential  "
                + state
                + " (exp. 100s)"
            )
            self.assertEqual(registration(line), state)
            self.assertIsNone(registration(line + "\n" + line))
        self.assertIsNone(registration("other/sip:x credential Registered"))

    def test_strict_template(self):
        config = render("sip.example.org", 5060, "testuser", "A2" * 18)
        self.assertIn("line=yes", config)
        self.assertIn("context=refuse", config)
        self.assertNotIn("identify_by=ip", config)
        for k, bad in enumerate(
            ["foo.invalid\n[auth]", 0, "abc;comment", "secret\n[context]"]
        ):
            args = ["sip.example.org", 5060, "testuser", "A2" * 18]
            args[k] = bad
            with self.assertRaises(ValueError):
                render(*args)


if __name__ == "__main__":
    unittest.main()
