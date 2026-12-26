"""Exercise web-only replacement without a host, credentials or Docker."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server"))
import web_release as release


class WebRelease(unittest.TestCase):
    def test_scoped_update_and_rollback(self):
        run = Mock()
        probe = Mock(side_effect=[RuntimeError("unhealthy"), None])
        with self.assertRaisesRegex(RuntimeError, "unhealthy"):
            release.switch(run, probe, ["old"], ["new"])
        flags = ["up", "-d", "--no-deps", "--force-recreate", "--no-build",
                 "--pull", "never", "web"]
        self.assertEqual(run.call_args_list, [call(["new"] + flags), call(["old"] + flags)])
        self.assertEqual(probe.call_args_list, [call(release.NEW), call(release.OLD)])

    def test_interrupted_replacement(self):
        run = Mock(side_effect=[KeyboardInterrupt(), None])
        probe = Mock()
        with self.assertRaises(KeyboardInterrupt):
            release.switch(run, probe, ["old"], ["new"])
        probe.assert_called_once_with(release.OLD)

    def test_interrupted_manual_restore(self):
        for state in [None, ("old", False), ("lean", True), ("lean", False)]:
            run = Mock()
            release.restore(run, state, "old", "lean", ["base"])
            run.assert_called_once_with(["base"] + release.FLAGS)
        run = Mock()
        release.restore(run, ("old", True), "old", "lean", ["base"])
        run.assert_not_called()
        with self.assertRaises(RuntimeError):
            release.restore(run, ("unknown", False), "old", "lean", ["base"])
        run.assert_not_called()

    def test_success_only_replaces_web(self):
        run, probe = Mock(), Mock()
        release.switch(run, probe, ["old"], ["new"])
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][-1], "web")
        probe.assert_called_once_with(release.NEW)


if __name__ == "__main__":
    unittest.main()
