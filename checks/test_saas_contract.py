"""Contract runner tests use invented observations only."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from saas_contract import CASES, compare, validate


class Contract(unittest.TestCase):
    def test_cli_rejects_partial_wrong_and_duplicate_results(self):
        with tempfile.TemporaryDirectory() as root:
            data = Path(root) / "observed.json"
            for payload, code in [
                ("{}", 2),
                (json.dumps({"V01": {"due": 1}}), 1),
                ('{"V01": {}, "V01": {}}', 1),
            ]:
                data.write_text(payload, encoding="utf-8")
                result = subprocess.run(
                    [
                        sys.executable,
                        str(Path(__file__).with_name("saas_contract.py")),
                        "--observed",
                        str(data),
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, code)
                if payload == "{}":
                    self.assertEqual(result.stdout.count("BLOCKED"), 20)
                elif "due" in payload:
                    self.assertIn("V01 FAIL", result.stdout)
                else:
                    self.assertIn("duplicate key", result.stderr)

    def test_failed_activation_cannot_be_charged_even_if_refunded(self):
        for field in ("captures_before_ready", "renewals_before_ready"):
            self.assertEqual(CASES["V20"][1][field], 0)
            wrong = {**CASES["V20"][1], field: 1}
            self.assertEqual(compare({"V20": wrong})["V20"], "FAIL")

    def test_phone_only_boundary(self):
        for case, field in [
            ("V14", "unrelated_history_reads"),
            ("V14", "duplicate_dials_after_restart"),
            ("V15", "unauthorized_disclosures"),
            ("V15", "retained_task_secrets"),
        ]:
            self.assertEqual(CASES[case][1][field], 0)
            changed = {**CASES[case][1], field: 1}
            self.assertEqual(compare({case: changed})[case], "FAIL")

    def test_inventory(self):
        validate()
        self.assertEqual(list(CASES), [f"V{i:02}" for i in range(1, 21)])

    def test_missing_is_blocked(self):
        self.assertEqual(set(compare({}).values()), {"BLOCKED"})

    def test_every_observation_matters(self):
        expected = {key: values for key, (_, values) in CASES.items()}
        self.assertEqual(set(compare(expected).values()), {"PASS"})
        for key, values in expected.items():
            for field in values:
                changed = copy.deepcopy(expected)
                changed[key][field] = None
                self.assertEqual(compare(changed)[key], "FAIL", (key, field))

    def test_spurious_and_mistyped_data(self):
        with self.assertRaises(ValueError):
            compare({"L00": {}})
        wrong = dict(CASES["V01"][1], due=False)
        self.assertEqual(compare({"V01": wrong})["V01"], "FAIL")


if __name__ == "__main__":
    unittest.main()
