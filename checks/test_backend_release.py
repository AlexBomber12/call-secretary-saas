"""An interrupted backend switch must leave a verified pair, never restart the PBX."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server"))
import backend_release as release


class Update(unittest.TestCase):
    def exercise(self, fail=None):
        steps = []

        def action(name):
            steps.append(name)
            if name == fail:
                raise RuntimeError(name)

        try:
            release.cutover(
                lambda: action("stop"),
                lambda: action("migrate"),
                lambda version: action("start " + version),
                lambda version: action("verify " + version),
            )
        except RuntimeError as err:
            self.assertEqual(str(err), fail)
        return steps

    def test_success(self):
        self.assertEqual(
            self.exercise(), ["stop", "migrate", "start new", "verify new"]
        )

    def test_recover(self):
        path = self.exercise()
        for index, step in enumerate(path):
            with self.subTest(step=step):
                self.assertEqual(
                    self.exercise(step), path[: index + 1] + ["start old", "verify old"]
                )

    def test_overlay(self):
        self.assertEqual(set(release.overlay("new")["services"]), {"api", "voice"})
        self.assertEqual(set(release.overlay("old")["services"]), {"api", "voice"})
        self.assertNotEqual(release.overlay("new"), release.overlay("old"))
        self.assertIn("--no-deps", release.UP)
        self.assertIn("--no-build", release.UP)
        self.assertIn("never", release.UP)

    def test_sql(self):
        ddl = "-- synthetic statement"
        script = release.transaction(ddl)
        self.assertLess(script.index(release.BEFORE), script.index(ddl))
        self.assertLess(script.index(ddl), script.index(release.AFTER))
        self.assertTrue(script.rstrip().endswith("commit;"))
        self.assertIn("lock_timeout", script)
        self.assertIn("not enabled", script)
        self.assertIn("cs_outbound_locked", script)
        self.assertIn("ON_ERROR_STOP", script)


if __name__ == "__main__":
    unittest.main()
