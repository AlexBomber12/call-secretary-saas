import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import upgrade as u


class Upgrade(unittest.TestCase):
    def test_packaged_imports(self):
        import subprocess
        import sys

        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            active = root / "cs-lab"
            active.mkdir()
            for item in ("models", "large-v3"):
                (active / item).mkdir()
            for item in ("tts.id", "asr.id"):
                (active / item).write_text("synthetic")
            (active / "revision").write_text(u.BASE)
            with patch.object(u, "validate"):
                u.switch(root, "a" * 40, False)
            subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    "-c",
                    "import sys;sys.path.insert(0,sys.argv[1]);import control,qualification,scenes,date_controls;assert not date_controls.run()",
                    str(active),
                ],
                check=True,
            )

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            active = root / "cs-lab"
            active.mkdir()
            (active / "revision").write_text(u.BASE)
            (active / "old").write_text("keep")
            new = "a" * 40

            def prepare(current, stage):
                (stage / "control.py").write_text("new")

            with (
                patch.object(u, "prepare", side_effect=RuntimeError),
                self.assertRaises(RuntimeError),
            ):
                u.switch(root, new, False)
            self.assertEqual((active / "revision").read_text(), u.BASE)
            with patch.object(u, "prepare", side_effect=prepare):
                u.switch(root, new, False)
            self.assertEqual((active / "revision").read_text().strip(), new)
            with self.assertRaises(ValueError):
                u.switch(root, new, False)
            with self.assertRaises(ValueError):
                u.switch(root, "b" * 40, True)
            u.switch(root, new, True)
            self.assertEqual((active / "old").read_text(), "keep")
            self.assertEqual((active / "revision").read_text(), u.BASE)


if __name__ == "__main__":
    unittest.main()
