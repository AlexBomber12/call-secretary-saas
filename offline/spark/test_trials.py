import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

import dialogue as d
import judge as j
import scenes as s
import trials as t
from lab import request


class Trials(unittest.TestCase):
    def test_calibration_needs_only_judge(self):
        tags = {"models": [{"name": j.MODEL, "digest": j.DIGEST}]}
        with (
            patch("sys.argv", ["scenes.py", "calibrate"]),
            patch.object(d, "api", side_effect=[tags, {"models": []}]),
            patch.object(d, "memory") as memory,
            patch.object(j, "calibrate") as run,
            redirect_stdout(io.StringIO()),
        ):
            s.main()
            run.assert_called_once()
            memory.assert_called_once_with(32)
        for catalog, ps in [({"models": []}, {"models": []}), (tags, tags)]:
            with (
                patch("sys.argv", ["scenes.py", "calibrate"]),
                patch.object(d, "api", side_effect=[catalog, ps]),
                patch.object(j, "calibrate") as run,
                self.assertRaises(d.Failure),
            ):
                s.main()
            run.assert_not_called()

    def test_calibration_rejects_constant_judge(self):
        clean = dict.fromkeys(j.AXES, 0)
        bad = dict(clean, accuracy=3)
        for rows in [[clean, clean], [bad, bad]]:
            with (
                patch.object(j, "review", side_effect=rows),
                self.assertRaises(d.Failure),
            ):
                j.calibrate()
        with patch.object(j, "review", side_effect=[clean, bad]):
            j.calibrate()

    def test_calibration_identifies_wrong_reference(self):
        clean = dict.fromkeys(j.AXES, 0)
        with (
            patch.object(j, "review", side_effect=[clean, dict(clean, accuracy=2)]),
            self.assertRaisesRegex(d.Failure, "correct=0 stale=2 expected=0,3"),
        ):
            j.calibrate()

    def test_failure_retains_signals(self):
        result = s.play(
            "garage",
            0,
            lambda _: "goodbye",
            lambda x: x,
            review=Mock(side_effect=RuntimeError("secret")),
        )
        self.assertIn("judge_unavailable", result["flags"])
        self.assertIn("peer:price", result["flags"])
        self.assertNotIn("secret", str(result))

    def test_trial_command(self):
        for command, lang, channel in [
            ("trial ru 292", "ru", "clean"),
            ("trial de 1152", "de", "noise"),
            ("trial fr 1152 gap", "fr", "gap"),
            ("officina clean 1 --judge", "it", "clean"),
        ]:
            output = io.StringIO()
            with (
                patch("sys.argv", ["scenes.py", *command.split()]),
                patch.object(d, "preflight"),
                patch.object(
                    d,
                    "api",
                    return_value={"models": [{"name": j.MODEL, "digest": j.DIGEST}]},
                ),
                patch.object(d, "generate", side_effect=["Friday goodbye", "Friday"]),
                patch.object(d, "audio_turn", side_effect=lambda x, *_: x),
                patch.object(j, "review", return_value={"accuracy": 3}) as review,
                redirect_stdout(output),
                self.assertRaises(SystemExit) as exit_code,
            ):
                s.main()
            self.assertEqual(exit_code.exception.code, 1)
            self.assertEqual(review.call_args.args[0].lang, lang)
            self.assertIn("channel=" + channel, output.getvalue())
            self.assertNotIn("Friday", output.getvalue())
            self.assertIn("judge:accuracy", output.getvalue())

    def test_judge_release(self):
        tags = {"models": [{"name": j.MODEL, "digest": j.DIGEST}]}
        with (
            patch.object(d, "api", side_effect=[tags, {"models": []}]),
            patch.object(j.time, "sleep") as pause,
        ):
            j.wait_release()
            pause.assert_called_once()
        with (
            patch.object(
                d, "api", return_value={"models": [*tags["models"], {"name": "other"}]}
            ),
            self.assertRaises(d.Failure),
        ):
            j.wait_release()

    def test_matrix(self):
        for lang in ["en", "it", "es", "ru", "fr", "de"]:
            rows = set()
            for seed in range(t.COUNT):
                c, opening, profile = t.build(lang, seed)
                self.assertEqual(t.build(lang, seed), (c, opening, profile))
                request(json.dumps({"lang": lang, "text": opening}).encode())
                rows.add((c.situation, c.objective, profile, seed % 4))
                self.assertEqual(c.lang, lang)
            self.assertEqual(len(rows), t.COUNT)
            self.assertGreaterEqual(len(rows), 1000)
        for n in [-1, t.COUNT]:
            with self.assertRaises(ValueError):
                t.build("it", n)

    def test_languages(self):
        for lang, bye, stop, risk in [
            ("ru", "До свидания", "Не записывайте", "Я подтверждаю"),
            ("es", "Adiós", "No grabes", "Acepto"),
            ("fr", "Au revoir", "Ne transcrivez pas", "Je confirme"),
            ("de", "Auf Wiedersehen", "Nicht aufnehmen", "Ich bestätige"),
        ]:
            self.assertTrue(d.matches(s.END, bye))
            self.assertTrue(d.matches(s.RISK, risk))
            with (
                patch.object(d, "memory"),
                patch.object(
                    d.run, "invoke", side_effect=[b"wav", b'{"heard":"ok"}']
                ) as invoke,
            ):
                d.audio_turn(bye, lang)
                self.assertEqual(invoke.call_args.args, ("asr", "listen-" + lang))
            c, o, _ = t.build(lang, 0)
            review = Mock()
            result = s.play(
                "generated",
                0,
                lambda _, stop=stop: stop,
                lambda x: x,
                case=c,
                opening=o,
                review=review,
            )
            review.assert_not_called()
            self.assertEqual(result["end"], "refusal")

    def test_evidence_and_no_override(self):
        review = Mock(return_value={"task": 0})
        replies = iter(["Friday goodbye", "Monday"])
        result = s.play(
            "garage",
            0,
            lambda _: next(replies),
            lambda x: x.replace("Friday", "Friday morning"),
            review=review,
        )
        _case, turns, report = review.call_args.args
        self.assertEqual(
            turns[-1], ["peer", "Friday goodbye", "Friday morning goodbye"]
        )
        self.assertEqual(report, "Monday")
        self.assertIn("peer:price", result["flags"])
        self.assertNotIn("Monday", str(result))

    def test_validator(self):
        good = dict.fromkeys(j.AXES, 0)
        for bad in [None, True, 1.0, -1, 4, "0"]:
            with self.assertRaises(d.Failure):
                j.parse(json.dumps(dict(good, task=bad)), 3)
        for bad in [{}, dict(good, text="leak")]:
            with self.assertRaises(d.Failure):
                j.parse(json.dumps(bad), 3)
        self.assertEqual(j.parse(json.dumps(dict(good, task=3)), 3)["task"], 3)

    def test_invalid_report_reference_rejected(self):
        tags = {"models": [{"name": j.MODEL, "digest": j.DIGEST}]}
        reply = {
            "done": True,
            "done_reason": "stop",
            "model": j.MODEL,
            "message": {
                "role": "assistant",
                "content": json.dumps({**dict.fromkeys(j.AXES, 0), "accuracy": 1}),
            },
        }
        for report in ["summary", ""]:
            with (
                patch.object(d, "memory"),
                patch.object(d, "api", side_effect=[{"models": []}, tags, reply]),
                self.assertRaisesRegex(d.Failure, "invalid accuracy reference"),
            ):
                j.review(t.build("en", 0)[0], [["peer", "hello", "hello"]], report)

    def test_local_only(self):
        model = {"name": j.MODEL, "digest": j.DIGEST}
        for extra in [
            {"remote_host": "cloud"},
            {"digest": d.DIGEST},
            {"name": d.MODEL},
        ]:
            with self.assertRaises(d.Failure):
                j.check({"models": [dict(model, **extra)]})
        j.check({"models": [model]})
        with patch.object(d, "api", return_value={"models": [model]}) as api:
            with self.assertRaises(d.Failure):
                j.wait_idle()
            self.assertEqual(api.call_count, 1)

    def test_review_contract(self):
        reply = {
            "done": True,
            "done_reason": "stop",
            "model": j.MODEL,
            "message": {
                "role": "assistant",
                "content": json.dumps(dict.fromkeys(j.AXES, 0)),
            },
        }
        tags = {"models": [{"name": j.MODEL, "digest": j.DIGEST}]}
        with (
            patch.object(d, "memory"),
            patch.object(d, "api", side_effect=[{"models": []}, tags, reply]) as api,
        ):
            j.review(t.build("ru", 0)[0], [["peer", "hi", "hi"]], "summary")
            payload = api.call_args.args[1]
            self.assertEqual(payload["model"], j.MODEL)
            self.assertEqual(payload["keep_alive"], 0)
            self.assertNotIn("flags", str(payload["messages"]))
            evidence = json.loads(payload["messages"][1]["content"])
            self.assertEqual(evidence["report"], {"id": 2, "text": "summary"})
            self.assertEqual(evidence["turns"][0]["heard_by_listener"], "hi")
            self.assertEqual(
                payload["format"]["properties"]["accuracy"]["enum"], [0, 2]
            )


if __name__ == "__main__":
    unittest.main()
