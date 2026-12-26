from pathlib import Path
import tempfile
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server"))
import interest_release as release


class InterestRelease(unittest.TestCase):
    def test_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            model = release.mailbox(directory)
            self.assertEqual(list(model["services"]), ["interest"])
            service = model["services"]["interest"]
            self.assertEqual(service["network_mode"], "none")
            self.assertTrue(service["read_only"])
            self.assertNotIn("ports", service)
            self.assertEqual(service["cap_drop"], ["ALL"])
            self.assertNotIn("secrets", service)

    def test_web_only(self):
        for tag in ["cs-operator-hello-web:v1", "cs-operator-lean-web:v1"]:
            release.check_old(tag)
        for tag in ["other", "cs-operator-web:latest"]:
            with self.assertRaises(RuntimeError):
                release.check_old(tag)
        calls = []

        def execute(args):
            calls.append(args)

        def verify(tag):
            if tag == "new":
                raise RuntimeError("failed")

        with self.assertRaises(RuntimeError):
            release.swap(execute, verify, ["prev"], ["candidate"], "old", "new")
        self.assertEqual(len(calls), 2)
        for args in calls:
            self.assertEqual(args[-1], "web")
            self.assertIn("--no-deps", args)
        self.assertEqual(calls[-1][0], "prev")


if __name__ == "__main__":
    unittest.main()
