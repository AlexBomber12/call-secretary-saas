"""Contract runner tests use invented observations only."""

import copy
import unittest

from saas_contract import CASES, compare, validate


class Contract(unittest.TestCase):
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
