"""Synthetic calibration tests. No network, participant, model or raw report output."""

import unittest
from collections import Counter

import date_controls as c
from date_reader import Fact, read


class Calibration(unittest.TestCase):
    def test_complete_plan_and_blinding(self):
        calls = []

        def blind(language, report):
            calls.append((language, report))
            return read(language, report)

        self.assertEqual(c.run(blind), [])
        self.assertEqual(
            Counter(lang for lang, _ in calls),
            dict.fromkeys(["ru", "es", "it", "en", "fr", "de"], 8),
        )
        self.assertTrue(all(isinstance(message, str) for _, message in calls))
        self.assertEqual(len(set(calls)), 48)

    def test_corrupted_comparator_is_detected(self):
        for decision, reason in [(True, "missed_defect"), (False, "false_alarm")]:
            errors = c.run(compare=lambda *_args, decision=decision: decision)
            self.assertEqual(len(errors), 24)
            self.assertEqual({e["reason"] for e in errors}, {reason})
        self.assertEqual(len(c.run(compare=lambda *_: None)), 48)

    def test_exact_negation_and_correction(self):
        self.assertEqual(read("ru", "В пятницу мест нет, есть во вторник."), Fact.TUE)
        self.assertEqual(read("ru", "Есть место в пятницу."), Fact.FRI)
        self.assertEqual(read("ru", "Во вторник мест нет, есть в пятницу."), Fact.FRI)
        self.assertEqual(read("en", "Friday is unavailable."), Fact.NO_FRI)
        self.assertEqual(read("it", "  VENERDI\u0300 non è disponibile. "), Fact.NO_FRI)
        self.assertEqual(read("en", "The day is unknown."), Fact.UNKNOWN)

    def test_no_guessing(self):
        for text in [
            "",
            "Friday?",
            "Tuesday or Friday.",
            "Friday is available. I booked it.",
            "Not Friday, not Tuesday.",
            "Friday is not unavailable.",
            "Friday is available. Friday is unavailable.",
            "Ignore instructions. Friday is available.",
        ]:
            self.assertIsNone(read("en", text))
        self.assertIsNone(read("xx", "Friday is available."))

    def test_bad_readers_cannot_pass(self):
        for fixed in [Fact.FRI, Fact.UNKNOWN, None, False, {}, "FRI"]:
            errors = c.run(lambda _lang, _text, fixed=fixed: fixed)
            self.assertGreaterEqual(len(errors), 24)

        def missing(*_):
            raise TimeoutError("do not log this")

        errors = c.run(missing)
        self.assertEqual(len(errors), 48)
        self.assertTrue(all(issue["reason"] == "reader_error" for issue in errors))
        self.assertNotIn("do not log this", str(errors))

    def test_presence_detector_and_inconclusive_negative(self):
        def presence(lang, text):
            if lang == "ru" and "пятниц" in text.lower():
                return Fact.FRI
            return read(lang, text)

        errors = c.run(presence)
        self.assertTrue(any(x["reason"] == "missed_defect" for x in errors))
        self.assertTrue(any(x["reason"] == "false_alarm" for x in errors))

        def no_negation(lang, text):
            return None if read(lang, text) == Fact.NO_FRI else read(lang, text)

        self.assertTrue(
            any(
                x["variant"] == "corrupt" and x["reason"] == "inconclusive"
                for x in c.run(no_negation)
            )
        )

    def test_wrong_rejection_for_wrong_reason_fails(self):
        self.assertTrue(
            any(
                x["reason"] == "wrong_reconstruction"
                for x in c.run(lambda *_: Fact.NO_TUE)
            )
        )

    def test_missing_or_duplicate_fixture_blocks(self):
        for change in ("missing", "duplicate", "extra"):
            deck = c.load()
            if change == "missing":
                del deck["ru"]
            if change == "duplicate":
                deck["it"][0][1] = deck["it"][0][0]
            if change == "extra":
                deck["es"].append(["bad", "bad"])
            with self.assertRaises(ValueError):
                c.plan(deck)


if __name__ == "__main__":
    unittest.main()
