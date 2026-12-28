"""Deployment failures must leave the saved pair selected and never start SIP."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server"))
import telegram_release as release
from telegram_release import apply, identity, release_overlay


class Release(unittest.TestCase):
    def test_existing_database_gets_inbox_order(self):
        migration = release.upgrade_sql()
        self.assertIn("lock table pilot_route", migration)
        self.assertIn("alter column arrival add generated always as identity", migration)
        self.assertLess(migration.index("lock table pilot_route"), migration.index("lock table calls"))
        self.assertTrue(migration.rstrip().endswith("commit;"))

    def test_api_only(self):
        for version in ["old", "new"]:
            overlay = release_overlay(version)
            self.assertEqual(
                set(overlay["services"]),
                {"web", "api"} if version == "old" else {"web", "api", "bot"},
            )
            self.assertNotIn("inbound", str(overlay))
            self.assertNotIn("model-key", str(overlay))

    def test_rollback(self):
        for failed in ["migrate", "start", "check"]:
            steps = []

            def run(step, steps=steps, failed=failed):
                steps.append(step)
                if step == failed:
                    raise RuntimeError(step)

            with self.assertRaises(RuntimeError):
                apply(run)
            self.assertEqual(steps[-2:], ["restore", "verify-old"])

    def test_rejected_guard_never_swaps(self):
        steps = []

        def stop(step):
            steps.append(step)
            raise RuntimeError(step)

        with self.assertRaises(RuntimeError):
            apply(stop)
        self.assertEqual(steps, ["guard"])

    def test_build_failure_can_reprepare_without_exposing_key(self):
        class Empty:
            def sql(self, query):
                return "t" if query == release.SAFE else "2"

        key = "123456:" + "x" * 35
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(release, "FOLDER", Path(td)),
            patch.object(sys.stdin, "isatty", return_value=True),
            patch.object(release.getpass, "getpass", return_value=key),
            patch.object(
                release,
                "metadata",
                side_effect=[
                    {"id": 123456, "is_bot": True, "username": "ExampleBot"},
                    {"url": ""},
                ],
            ),
            patch.object(release.os, "fchown", create=True),
            patch.object(release.os, "fchmod", create=True),
            patch.object(release.subprocess, "run") as run,
        ):
            for k in release.KEYS:
                (Path(td) / k).touch()
            release.prepare(Empty())
            self.assertEqual((Path(td) / "telegram-A").read_text(), key)
            run.return_value.returncode = 0
            run.return_value.stdout = b"AnotherBot"
            with self.assertRaises(RuntimeError):
                release.verify_relay(SimpleNamespace(DOCKER=["docker"], ENV={}))
            self.assertNotIn(key, str(run.call_args))
            self.assertIn("stdin", run.call_args.kwargs)
            (Path(td) / "recovery.json").touch()
            with self.assertRaises(RuntimeError):
                release.prepare(Empty())

    def test_identity(self):
        details = {"id": 123456, "is_bot": True, "username": "ExampleBot"}
        self.assertEqual(identity(123456, details, {"url": ""}), "ExampleBot")
        for bad in [{"id": 234567}, {"is_bot": False}, {"username": "evil/path"}]:
            with self.assertRaises(RuntimeError):
                identity(123456, details | bad, {"url": ""})
        with self.assertRaises(RuntimeError):
            identity(123456, details, {"url": "https://example.invalid"})


if __name__ == "__main__":
    unittest.main()
