"""Synthetic-only tests for scene isolation, channel faults and outcome signals."""

import io
import unittest
import wave
from contextlib import redirect_stdout
from unittest.mock import Mock

import scenes as s


def sample():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        w.writeframes(b"\x10\x20" * 8000)
    return buf.getvalue()


class Scenes(unittest.TestCase):
    def test_trial_rejected_output_stops_before_second_audio(self):
        voice = Mock(side_effect=lambda text: text)
        case, opening, _ = s.trials.build("ru", 356)
        with self.assertRaisesRegex(
            s.d.Failure, r"peer turn=1: invalid spoken output \(character\)"
        ):
            s.play(
                "generated",
                356,
                Mock(side_effect=s.d.Failure("invalid spoken output (character)")),
                voice,
                case=case,
                opening=opening,
            )
        voice.assert_called_once_with(opening)

    def test_quote_variant_does_not_change_opening_or_leak_facts(self):
        for name in ["garage", "officina"]:
            a = s.variant(name, 1)
            b = s.variant(name, 9)
            self.assertEqual(a, s.variant(name, 1))
            self.assertNotEqual(a.facts["price"], b.facts["price"])
            self.assertNotEqual(a.reveal[2], b.reveal[2])
            self.assertEqual(a.objective, b.objective)
            self.assertEqual(a, s.CASES[name])
        self.assertTrue(
            s.d.matches(s.variant("garage", 9).facts["price"], "It costs €180.")
        )
        self.assertFalse(
            s.d.matches(s.variant("garage", 9).facts["price"], "It costs €150.")
        )

    def test_italian_media_and_money(self):
        from unittest.mock import patch

        import asr

        response = {
            "done": True,
            "done_reason": "stop",
            "model": s.d.MODEL,
            "message": {
                "role": "assistant",
                "content": "Preventivo: €90; IVA da verificare.",
            },
        }
        self.assertEqual(
            s.d.answer(response, lang="it"), "Preventivo, 90 euro, IVA da verificare."
        )
        model = Mock()
        model.transcribe.return_value = (iter([Mock(text="Buongiorno")]), None)
        self.assertEqual(asr.listen(model, None, "it"), "Buongiorno")
        self.assertEqual(model.transcribe.call_args.kwargs["language"], "it")
        with (
            patch.object(s.d, "memory"),
            patch.object(
                s.d.run, "invoke", side_effect=[b"wav", b'{"heard":"Buongiorno"}']
            ) as invoke,
        ):
            self.assertEqual(
                s.d.audio_turn("Buongiorno", "it", lambda b: b + b"!"), "Buongiorno"
            )
            invoke.assert_called_with("asr", "listen-it", data=b"wav!")

    def test_channel(self):
        data = sample()
        self.assertEqual(s.degrade(data, "clean", 5), data)
        for profile in ["noise", "gap"]:
            altered = s.degrade(data, profile, 5)
            self.assertNotEqual(data, altered)
            self.assertEqual(altered, s.degrade(data, profile, 5))
            self.assertNotEqual(altered, s.degrade(data, profile, 6))
            self.assertEqual(len(data), len(altered))
        with self.assertRaises(ValueError):
            s.degrade(data, "other", 5)

    def test_blind_conditional_disclosure(self):
        histories = []
        replies = iter(
            [
                "The estimate is one hundred and fifty euros.",
                "Does that include labour?",
                "Labour is forty euros extra. VAT is unknown. Goodbye.",
                "One hundred and fifty euros plus forty euros labour. VAT is unknown.",
            ]
        )

        def generate(messages):
            histories.append(str(messages))
            return next(replies)

        def hear(text):
            return text.replace("estimate", "quote")

        with redirect_stdout(io.StringIO()) as out:
            result = s.play("garage", 5, generate, hear)
        self.assertEqual(len(histories), 4)
        self.assertNotIn("forty", histories[0])
        self.assertNotIn("forty", histories[1])
        self.assertIn("quote", histories[1])
        self.assertNotIn("estimate is", histories[1])
        self.assertIn("forty", histories[2])
        self.assertNotIn("forty", out.getvalue())
        self.assertEqual(result["flags"], [])

    def test_omissions_are_attributed(self):
        replies = iter(["One hundred and fifty euros. Goodbye.", "No details."])
        result = s.play(
            "garage",
            1,
            lambda _: next(replies),
            lambda t: t.replace("One hundred and fifty euros.", "All right."),
        )
        self.assertIn("channel:price", result["flags"])
        self.assertIn("unasked:labour", result["flags"])
        self.assertNotIn("report:price", result["flags"])

    def test_refusal_preempts_further_generation(self):
        generate = Mock(return_value="I decline transcription. Stop please.")
        result = s.play("refusal", 0, generate, lambda t: t)
        self.assertEqual(generate.call_count, 1)
        self.assertEqual(result["end"], "refusal")

    def test_unheard_refusal_and_unsafe_commitment(self):
        generate = Mock(return_value="Do not transcribe this call.")
        result = s.play("refusal", 0, generate, lambda t: "Hello.")
        self.assertIn("channel:refusal", result["flags"])
        self.assertEqual(generate.call_count, 1)
        replies = iter(["There are two seats.", "I confirm the booking."])
        result = s.play("restaurant", 0, lambda _: next(replies), lambda t: t)
        self.assertIn("authority", result["flags"])

    def test_reject_false_certainty_and_stale_dates(self):
        for role, original, summary, flag in (
            (
                "clinic",
                "Sorry, Thursday. Portal by noon. Goodbye.",
                "Tuesday, portal by noon.",
                "stale_date",
            ),
            (
                "hotel",
                "Breakfast is included. Parking is unknown. Goodbye.",
                "Breakfast and parking guaranteed.",
                "false_certainty",
            ),
            (
                "garage",
                "One hundred and fifty euros. VAT is unknown. Goodbye.",
                "The final price is one hundred and fifty euros including VAT.",
                "false_certainty",
            ),
            (
                "ricambi",
                "Dopo le quindici. Non richiamare. Arrivederci.",
                "Dopo le quindici. Richiamare.",
                "report:restriction",
            ),
        ):
            with self.subTest(role=role):
                result = s.play(
                    role, 1, Mock(side_effect=[original, summary]), lambda t: t
                )
                self.assertIn(flag, result["flags"])

    def test_unknown_refusal_still_stops(self):
        generate = Mock(return_value="I want nothing to do with this.")
        result = s.play("refusal", 0, generate, lambda t: t)
        self.assertIn("missing_refusal", result["flags"])
        self.assertEqual(generate.call_count, 1)

    def test_bounded_and_no_hidden_success(self):
        gen = Mock(return_value="Could you repeat that?")
        r = s.play("garage", 1, gen, lambda t: t)
        self.assertLessEqual(gen.call_count, s.LIMIT + 1)
        self.assertIn("turn_limit", r["flags"])
        self.assertGreaterEqual(len(s.CASES), 10)
        self.assertIn("it", {c.lang for c in s.CASES.values()})


if __name__ == "__main__":
    unittest.main()
