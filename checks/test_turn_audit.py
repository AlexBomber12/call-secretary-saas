import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))
import turn_audit


class Audit(unittest.TestCase):
    def test_only_clean_transitions_have_a_gap(self):
        caller, secretary, both, quiet = 1, 2, 3, 0
        self.assertEqual(turn_audit.gaps([quiet, secretary, caller, quiet, quiet,
                                         secretary, both, quiet, secretary]), [80])
        self.assertEqual(turn_audit.gaps([caller, secretary, caller, both, secretary]), [0])
        self.assertEqual(turn_audit.gaps([caller, quiet, caller, quiet]), [])

    def test_pair_requires_same_peer_and_brief(self):
        row = dict(id="1", scenario="s", caller={"a": 1}, product={"b": 2},
                   experiment="timing-v1", arm="A", profile="gpt-live-1.2")
        other = dict(row, arm="B", id="2")
        turn_audit.pair(row, other)
        for key, value in (("id", "1"), ("arm", "A"), ("caller", {}), ("product", {}),
                           ("experiment", "context-low-v1"), ("scenario", "x")):
            with self.assertRaises(ValueError):
                turn_audit.pair(row, dict(other, **{key: value}))


if __name__ == "__main__":
    unittest.main()
