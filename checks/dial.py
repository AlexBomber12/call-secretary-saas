"""Offline contract of the PJSIP channel compiler. No Asterisk process started."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gateway"))
from dial import target, dispatch_valid


class Dial(unittest.TestCase):
    def test_handoff(self):
        q = {"deadline": 110, "dispatch_until": 102000}
        self.assertTrue(dispatch_valid(q, 100))
        self.assertFalse(dispatch_valid(q, 102))
        self.assertFalse(dispatch_valid(q, 99))
        self.assertFalse(dispatch_valid(dict(q, deadline=100), 100))

    def test_exact_permissions(self):
        number = "+15145550123"
        routes = {"line1": frozenset([number])}
        self.assertEqual(
            target(number, "line1", carrier_routes=routes), f"PJSIP/{number}@out-line1"
        )
        self.assertEqual(target(number, "line2"), f"PJSIP/{number}@lab-line2")
        for other, line in [
            (number, "line2"),
            ("+15145550124", "line1"),
            ("700", "line1"),
        ]:
            with self.assertRaises(ValueError):
                target(other, line, carrier_routes=routes)
        with self.assertRaises(ValueError):
            target(number, "line1", carrier_routes={"line1": number})

    def test_deployment_routes_are_independent_of_lab_names(self):
        for size in (3, 10, 100, 1000):
            routes = {f"trunk_{i}": frozenset({"+15145550123" if i % 2 else "+390600001"})
                      for i in range(size)}
            for name, numbers in routes.items():
                number = next(iter(numbers))
                self.assertEqual(target(number, name, carrier_routes=routes), f"PJSIP/{number}@out-{name}")
                with self.assertRaises(ValueError):
                    target(number, name)
                with self.assertRaises(ValueError):
                    target("+390600001" if number.startswith("+1") else "+15145550123",
                           name, carrier_routes=routes)
        for key in ["", "trunk/2", "out@trunk", "trunk\n", "a" * 49]:
            with self.assertRaises(ValueError):
                target("+15145550123", key, carrier_routes={key: frozenset({"+15145550123"})})

    def test_syntax(self):
        for bad in [
            "+112",
            "700@trunk",
            "+15145550123\n",
            "+15145550123,1",
            "SIP/user",
            "+15145550123&Local/700",
        ]:
            with self.assertRaises(ValueError):
                target(bad, "line1")
        with self.assertRaises(ValueError):
            target("+15145550123", "line1@external")


if __name__ == "__main__":
    unittest.main()
