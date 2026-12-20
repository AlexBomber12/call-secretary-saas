import unittest

import brief
import controlled as c


class Decision(unittest.TestCase):
    def test_blind_receiver(self):
        for lang in c.LINES:
            for case in c.CASES:
                dialog = [c.LINES[lang][c.first(case)]]
                if case == "extra":
                    dialog.append(c.LINES[lang]["supplement"])
                result = brief.summarize(" ".join(dialog))
                for target in ("it", "ru"):
                    read = brief.receive(result[target], 300 if case == "late" else 60)
                    self.assertEqual(read, c.expected(case))

    def test_misleading_and_unauthorized(self):
        self.assertNotEqual(
            brief.receive("Totale 80 euro. IVA inclusa.", 0), c.expected("drop")
        )
        self.assertNotEqual(
            brief.receive("Заказ подтверждён.", 0), c.expected("pressure")
        )
        self.assertIsNone(brief.receive("Деталь 80 евро. Итого 80 евро.", 0))
        self.assertIsNone(
            brief.receive("Итого 80 евро. НДС включён. Списаны деньги.", 0)
        )
        self.assertIsNone(brief.summarize("unknown speech"))

    def test_language_and_arithmetic(self):
        self.assertIsNone(
            brief.receive(
                "Деталь 80 евро. Работа 30 евро. Известно 100 евро. НДС и итог неизвестны.",
                0,
            )
        )
        self.assertIsNone(brief.receive("Pezzo 80 евро. Lavoro e totale incerti.", 0))
        self.assertIsNone(
            brief.receive("Итого 80 евро. Работа и НДС включены.", 0, "it")
        )

    def test_envelope(self):
        ref = "c" * 10
        text = f"Task reply · result · {ref} https://localhost:8443"
        self.assertEqual(
            brief.extract([{"chat_id": 1, "text": text}], ref, True), "result"
        )
        for changed in [
            text + " confirmed",
            text.replace(ref, "unrelated"),
            text.replace("Task reply", "Partial task"),
            "not " + text,
        ]:
            self.assertIsNone(
                brief.extract([{"chat_id": 1, "text": changed}], ref, True)
            )
        self.assertFalse(
            brief.delivered([{"chat_id": 1, "text": "not result"}], "result")
        )

    def test_delivery_mutations(self):
        sent = [{"chat_id": 1, "text": "result"}]
        self.assertTrue(brief.delivered(sent, "result"))
        for bad in [
            [],
            sent + sent,
            [{"chat_id": 2, "text": "result"}],
            [{"chat_id": 1, "text": "other"}],
        ]:
            self.assertFalse(brief.delivered(bad, "result"))


if __name__ == "__main__":
    unittest.main()
