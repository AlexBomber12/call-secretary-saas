import unittest
from unittest.mock import Mock

import recipient as r
from date_reader import Fact


class Recipient(unittest.TestCase):
    def test_blind_call(self):
        model = Mock(return_value={"choices": [{"finish_reason": "stop", "text": "B"}]})
        read = r.reader(model)
        self.assertIs(read("fr", "Vendredi."), Fact.FRI)
        read("it", "Martedì.")
        args = model.call_args.args[0]
        self.assertNotIn("Vendredi", args)
        self.assertIn("Martedì", args)
        self.assertNotIn("tue_to_fri", args)
        self.assertEqual(model.reset.call_count, 2)

    def test_ambiguous_is_not_unknown(self):
        for stop, text in [
            ("stop", "E."),
            ("length", "A"),
            ("stop", "F"),
            ("stop", ""),
        ]:
            model = Mock(
                return_value={"choices": [{"finish_reason": stop, "text": text}]}
            )
            self.assertIsNone(r.reader(model)("ru", "Тест."))

    def test_qualification_requires_both_sets(self):
        self.assertEqual(len(r.heldout()), 24)
        for fixed in [Fact.UNKNOWN, None, Fact.FRI]:
            rows = r.qualify(lambda *_args, value=fixed: value)
            self.assertEqual({x["pack"] for x in rows}, {"contrast", "transfer"})


if __name__ == "__main__":
    unittest.main()
