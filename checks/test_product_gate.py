import unittest
from product_gate import evaluate


class Gate(unittest.TestCase):
    def test_incomplete(self):
        for suite in ("quick", "quality", "faults", "paired"):
            for log in [
                "LAB PASS",
                "PASS NIC-less canary\nLAB PASS",
                'VQ {"paired":12,"provider":"closed-vocabulary","release":"BLOCKED"}',
            ]:
                with self.assertRaises(ValueError):
                    evaluate(suite, log)

    def test_missing_duplicates(self):
        data = [
            "PASS NIC-less canary",
            "PASS SIPp denied conflicting destination",
            "PASS O02 ",
            "PASS Q02 ",
            "PASS Q04 ",
            "PASS Q06 ",
            "LAB PASS",
        ]
        evaluate("quick", "\n".join(data))
        for bad in (
            data + ["PASS Q04 "],
            data[:-1],
            data + ["FAIL stale"],
            data[:2] + data[3:],
        ):
            with self.assertRaises(ValueError):
                evaluate("quick", "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
