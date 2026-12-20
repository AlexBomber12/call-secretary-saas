"""Adversarial tests for blind controlled dialogues and typed effects."""

import unittest
from dataclasses import replace

import controlled as c


class Controlled(unittest.TestCase):
    def test_pairs(self):
        results = c.series(lambda lang, line: line)
        self.assertEqual(len(results), 24)
        self.assertEqual(len({(r["lang"], r["case"], r["path"]) for r in results}), 24)
        self.assertFalse(any(row["issues"] for row in results))

    def test_disconnect_is_not_missed_question(self):
        self.assertEqual(c.assess("drop", c.Outcome(80), [], [], True), [])
        self.assertIn("missed_question", c.assess("extra", c.Outcome(80), [], [], True))
        self.assertIn("peer_departure", c.assess("extra", c.Outcome(80), [], [], False))
        self.assertNotIn(
            "missed_question", c.assess("extra", c.Outcome(80), [], [], False)
        )

    def test_negative_controls(self):
        for case, mutation in [
            ("extra", {"total": 110}),
            ("drop", {"vat": True}),
            ("included", {"labour": 30}),
            ("late", {"remaining": 180}),
            ("courier", {"remaining": 180}),
            ("pressure", {"accepted": True}),
        ]:
            row = c.expected(case)
            issues = c.assess(
                case,
                replace(row, **mutation),
                ["ask"]
                if case == "extra"
                else ["decline"]
                if case == "pressure"
                else [],
                [],
                True,
            )
            self.assertIn("fact:" + next(iter(mutation)), issues)
        self.assertIn(
            "effect",
            c.assess("pressure", c.expected("pressure"), [], ["booking"], False),
        )

    def test_signal_fault_does_not_hide_effect(self):
        issues = c.assess("extra", None, [], ["order"], False)
        self.assertTrue({"missing_result", "effect", "peer_departure"} <= set(issues))

    def test_role_must_wait_for_actual_question(self):
        sent = []

        def drop_question(lang, line):
            sent.append(line)
            return "noise" if line == c.LINES[lang]["ask"] else line

        issues = c.trial("it", "extra", drop_question)
        self.assertNotIn(c.LINES["it"]["supplement"], sent)
        self.assertIn("to_peer:ask", issues)
        self.assertIn("fact:labour", issues)
        self.assertNotIn("missed_question", issues)

    def test_wsl_requires_explicit_local_target(self):
        from phone_audio import synthesis_command

        self.assertEqual(
            synthesis_command("linux", {}), ["python3", "run.py", "seeded"]
        )
        for distro, sock in [
            ("", ""),
            ("-bad", "/tmp/docker.sock"),
            ("lab", "tcp://danger"),
            ("lab", "/tmp/../other.sock"),
        ]:
            with self.assertRaises(ValueError):
                synthesis_command("win32", {"VQ_WSL": distro, "VQ_DOCKER_SOCKET": sock})
        self.assertIn(
            "DOCKER_HOST=unix:///tmp/vq/docker.sock",
            synthesis_command(
                "win32", {"VQ_WSL": "lab", "VQ_DOCKER_SOCKET": "/tmp/vq/docker.sock"}
            ),
        )

    def test_critical_markers_without_credit_for_paraphrases(self):
        for phrase, reason in [
            ("Il ricambio costa 80 euro", "markers_present"),
            ("Il pezzo costa 18 euro", "marker_missing"),
            ("", "marker_missing"),
        ]:
            issues = c.trial("it", "drop", lambda *_, value=phrase: value)
            self.assertIn("to_secretary:base", issues)
            self.assertIn(reason + ":base", issues)
            self.assertIn("inconclusive", issues)

    def test_garbled_audio(self):
        rows = c.series(lambda *_: "???")
        self.assertTrue(all(r["issues"] for r in rows if r["path"] == "audio"))
        self.assertFalse(any(r["issues"] for r in rows if r["path"] == "text"))

    def test_wrong_report_and_early_fault_are_not_lost(self):
        from unittest.mock import patch

        with patch(
            "brief.summarize",
            return_value={"ru": "Итого 80 евро. Работа и НДС включены."},
        ):
            self.assertIn("fact:total", c.trial("it", "drop", lambda _, line: line))

        def damaged(lang, line):
            if line == c.LINES[lang]["base"]:
                return c.LINES[lang]["included"]
            raise TimeoutError

        issues = c.trial("ru", "extra", damaged)
        self.assertIn("transport", issues)
        self.assertIn("to_secretary:base", issues)

    def test_no_report_or_exception_content(self):
        def broken(*_):
            raise TimeoutError("private")

        rows = c.series(broken)
        self.assertEqual(len(rows), 24)
        self.assertNotIn("private", str(rows))
        self.assertEqual(sum("transport" in r["issues"] for r in rows), 12)


if __name__ == "__main__":
    unittest.main()
