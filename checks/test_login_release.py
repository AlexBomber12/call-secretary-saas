"""Exercise upgrade boundaries without credentials, network or Docker."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server"))
import upgrade_login as release


class Upgrade(unittest.TestCase):
    def setUp(self):
        self.p = Mock()
        self.p.need.side_effect = lambda ok, msg: self.assertTrue(ok, msg)
        self.p.UPDATE = ["up", "api", "web"]
        self.p.NEW = ["previous"]
        self.p.preflight.return_value = "0|f|off"

    def test_owner_confirmed_before_secrets(self):
        with patch("builtins.input", side_effect=["a@example.invalid", "b@example.invalid"]):
            with self.assertRaisesRegex(AssertionError, "Email mismatch"):
                release.configure(self.p)
        self.p.private_input.assert_not_called()

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            self.p.KEYS = Path(d)
            old = Path(d) / "google-A"
            old.write_text("previous")
            self.p.private_input.side_effect = ["x"*22, "test.apps.googleusercontent.com", "y"*20]
            with patch("builtins.input", return_value="a@example.invalid"):
                with self.assertRaisesRegex(AssertionError, "Refusing overwrite"):
                    release.configure(self.p)
            self.assertEqual(list(Path(d).iterdir()), [old])
            self.assertEqual(old.read_text(), "previous")

    def test_rollback_on_migration_error_or_interrupted_switch(self):
        for error in (RuntimeError("transaction aborted"), SystemExit("disconnect")):
            with patch.object(release, "migrate", side_effect=error):
                with self.assertRaises(type(error)):
                    release.switch(self.p, None, ["next"], "0|f|off", "owner", "sender")
            commands = [c.args[0] for c in self.p.run.call_args_list]
            self.assertEqual(commands[0], ["next", "stop", "api"])
            self.assertEqual(commands[1][-1], "owner-checkpoint")
            self.assertEqual(commands[2:], [["next", "stop", "api"], ["previous", "up", "api", "web"],
                                           ["next", "stop", "identity-relay"]])
            self.assertIn("delete from sessions", self.p.sql.call_args.args[0])
            self.p.reset_mock()

    def test_no_switch_after_route_change(self):
        with self.assertRaisesRegex(AssertionError, "Operator changed"):
            release.switch(self.p, None, [], "1|f|off", "owner", "sender")
        self.p.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
