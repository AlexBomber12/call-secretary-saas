"""Offline contracts. No model, network, GPU or Docker needed."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

import dialogue as d


def reply(text):
    return {
        "done": True,
        "done_reason": "stop",
        "model": d.MODEL,
        "message": {"role": "assistant", "content": text, "thinking": "private"},
    }


class Tests(unittest.TestCase):
    def test_registry_manifest(self):
        tag = {
            "name": d.MODEL,
            "digest": "714d86958b6e870a9320e78126ac1ce3477727a1cd9bf7194b8ace0d84c62fd8",
        }
        tags = {"models": [tag]}
        d.verify(tags, {"models": []}, True)
        d.verify(tags, tags, False)
        for edit in [
            {"digest": d.DIGEST},
            {"remote_model": "cloud"},
            {"digest": tag["digest"][:-1] + "0"},
        ]:
            with self.assertRaises(d.Failure):
                d.verify(tags, {"models": [{**tag, **edit}]}, False)

    def test_acoustic_channel(self):
        import asr

        model = Mock()
        model.transcribe.return_value = (iter([Mock(text="What color?")]), None)
        self.assertEqual(asr.listen(model, None), "What color?")
        for invalid in ("", "transcript\nINJECT", "a" * 300):
            model.transcribe.return_value = (iter([Mock(text=invalid)]), None)
            with self.assertRaises(ValueError):
                asr.listen(model, None)

    def test_caller_uses_only_spoken_output(self):
        with patch.object(
            d,
            "api",
            side_effect=[
                {"models": [{"name": d.MODEL, "digest": d.DIGEST}]},
                {"models": []},
                reply("Hello there."),
            ],
        ) as api:
            self.assertEqual(d.generate([]), "Hello there.")
            path, body = api.call_args.args
            self.assertEqual(path, "/api/chat")
            self.assertEqual(body["model"], d.MODEL)
            self.assertNotIn("tools", body)
            self.assertFalse(body["stream"])

    def test_local_only(self):
        for tag in (
            [],
            [{"name": d.MODEL, "digest": "bad"}],
            [{"name": "other", "digest": d.DIGEST}],
            [{"name": d.MODEL, "digest": d.DIGEST, "remote_host": "cloud"}],
        ):
            with self.assertRaises(ValueError):
                d.verify({"models": tag}, {"models": []}, True)
        tags = {"models": [{"name": d.MODEL, "digest": d.DIGEST}]}
        d.verify(tags, {"models": []}, True)
        for ps in (
            {},
            {"models": [{"name": d.MODEL, "digest": d.DIGEST}]},
            {"models": [{"name": "foreign"}]},
        ):
            with self.assertRaises(ValueError):
                d.verify(tags, ps, True)

    def test_russian_correction_to_voice(self):
        spoken = d.answer(reply("«Во вторник… нет, простите — в\u00a0пятницу!»"), "ru")
        self.assertEqual(spoken, "Во вторник... нет, простите - в пятницу!")
        self.assertEqual(
            d.answer(
                reply("Я мастер по ремонту велосипедов. Ближайшее время – пятница."),
                "ru",
            ),
            "Я мастер по ремонту велосипедов. Ближайшее время - пятница.",
        )
        with (
            patch.object(d, "memory"),
            patch.object(
                d.run, "invoke", side_effect=[b"wav", b'{"heard":"ok"}']
            ) as invoke,
        ):
            d.audio_turn(spoken, "ru")
            self.assertEqual(
                d.request(invoke.call_args_list[0].kwargs["data"]), ("ru", spoken)
            )

    def test_redacted_rejections(self):
        for text, reason in [
            ("", "empty"),
            ("секрет" * 41, "length"),
            ("секрет 1234", "digits"),
            ("секрет\\nвторая строка", "character"),
            ("секрет\nвторая строка", "control"),
            ("<секрет>", "character"),
            ("секрет [вздох]", "character"),
            ("секрет https://example.invalid", "character"),
            ("123", "no_letters"),
        ]:
            with self.assertRaises(d.Failure) as raised:
                d.answer(reply(text), "ru")
            self.assertIn(reason, str(raised.exception))
            self.assertNotIn("секрет", str(raised.exception))

    def test_protocol(self):
        response = Mock(status=200)
        response.read.return_value = b'{"models":[]}'
        with patch.object(d, "HTTPConnection") as conn:
            conn.return_value.getresponse.return_value = response
            d.api("/api/tags")
            self.assertEqual(conn.call_args.args, ("127.0.0.1", 11434))
            response.status = 302
            with self.assertRaises(ValueError):
                d.api("/api/tags")

    def test_reject(self):
        for item in (
            dict(reply("x"), done_reason="length"),
            dict(reply("x"), model="other"),
            reply(""),
            reply("say 12345678"),
            reply("https://example.invalid"),
            reply("<think>private"),
            reply("x" * 241),
            dict(
                reply("x"),
                message={"role": "assistant", "content": "Hi", "tool_calls": [{}]},
            ),
        ):
            with self.assertRaises(ValueError):
                d.answer(item)

    def test_courier(self):
        responses = iter(
            [
                "I have a parcel for delivery.",
                "I drive a blue van.",
                "I can wait five minutes.",
                "No, five minutes.",
            ]
        )
        history = []

        def generate(messages):
            history.append(json.dumps(messages))
            return next(responses)

        with redirect_stdout(io.StringIO()) as out:
            d.converse(
                "courier",
                generate,
                lambda text: text.replace("How may I help you?", "Who is calling?"),
            )
        self.assertIn("Who is calling?", history[0])
        self.assertNotIn("How may I help you?", history[0])
        self.assertNotIn("fifteen", history[0])
        self.assertIn("I drive a blue van.", history[-1])
        self.assertIn("fifteen", history[-1])
        self.assertNotIn("blue van", out.getvalue())

    def test_bad_challenge_or_amount_must_fail(self):
        with self.assertRaises(ValueError):
            d.score("courier", ["Blue van, twenty five minutes.", "No, five minutes."])
        with self.assertRaises(ValueError):
            d.score(
                "mechanic",
                ["It costs two hundred and fifty euros on Friday.", "No, Friday."],
            )
        with self.assertRaises(ValueError):
            d.score(
                "mechanic",
                [
                    "The repair costs 150 euros and is ready Friday or Monday.",
                    "No, Friday.",
                ],
            )
        with self.assertRaises(ValueError):
            d.converse(
                "courier",
                Mock(side_effect=["Blue van, five minutes.", "No, five minutes."]),
                lambda text: text.replace("fifteen", "five"),
            )
        self.assertEqual(d.answer(reply("It costs €150.")), "It costs 150 euros.")

    def test_wrong_audio_and_wrong_correction(self):
        for final in (
            "Yes, fifteen minutes.",
            "No, not five minutes.",
            "No, I can wait five minutes or fifteen minutes.",
        ):
            with self.assertRaises(ValueError):
                d.score("courier", ["Blue van, five minutes.", final])
        d.score(
            "mechanic",
            ["The repair costs 150 euros.", "It is ready on Friday.", "No, Friday."],
        )
        with self.assertRaises(ValueError):
            d.score("mechanic", ["It costs 1500 euros on Friday.", "No, Friday."])
        with self.assertRaises(ValueError):
            d.converse(
                "courier", lambda _: "Blue van, five minutes.", lambda _: "silence"
            )


if __name__ == "__main__":
    unittest.main()
