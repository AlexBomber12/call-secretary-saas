"""Only config rendering and synthetic owner input. Never touch live services."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server"))
import first_stage as stage
import publish
import telegram_model
import telegram_release as tg


class First(unittest.TestCase):
    def test_isolation(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(tg, "ROOT", Path(td)),
            patch.object(tg, "FOLDER", Path(td)),
            patch.object(publish, "DIR", Path(td) / "hello-v1"),
            patch.object(stage, "FOLDER", Path(td)),
        ):
            root = Path(td)
            telegram_model.render(root)
            p = SimpleNamespace(
                BASE=["docker", "compose", "--env-file", "/dev/null", "-p", "tgmodel"],
                ENV={"PILOT_KEYS": str(root)},
            )
            cmd = stage.compose(p)
            base = json.loads(
                subprocess.check_output(
                    cmd + ["config", "--format", "json"], env=publish.ENV | p.ENV
                )
            )
            stage.validate(base)
            for role, change in [
                ("api", {"ports": [{"target": 80}]}),
                ("asterisk", {"network_mode": "host"}),
                ("models", {"command": ["other"]}),
                ("voice", {"secrets": [{"source": "model-key"}]}),
            ]:
                with (
                    patch.dict(base["services"][role], change),
                    self.assertRaises(RuntimeError),
                ):
                    stage.validate(base)

    def test_build_only(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(stage, "FOLDER", Path(td)),
            patch.object(stage, "compose", return_value=["compose"]),
            patch.object(stage, "validate"),
            patch.object(stage, "baseline", return_value={"voice": "old"}) as before,
        ):

            def run(args, capture=False):
                if args == ["compose", "config", "--format", "json"]:
                    self.assertTrue(capture)
                    return "{}"
                if args[:3] == ["docker", "image", "inspect"]:
                    return "sha256:" + "a" * 64
                self.assertEqual(
                    args, ["compose", "build", "api", "voice", "asterisk", "models"]
                )

            p = SimpleNamespace(run=run, DOCKER=["docker"])
            stage.stage(p)
            result = Path(td) / "built.json"
            self.assertEqual(
                json.loads(result.read_text())["baseline"], {"voice": "old"}
            )
            result.unlink()
            before.side_effect = [{"voice": "old"}, {"voice": "changed"}]
            with self.assertRaises(RuntimeError):
                stage.stage(p)
            self.assertFalse(result.exists())

    def test_private_input(self):
        args = ("operator-lab", "+390600001", "+390600008", "123456")
        pin = stage.route(*args)
        self.assertNotIn(args[2], json.dumps(pin))
        self.assertEqual(len(pin), 4)
        for i, s in [
            (0, "a\nb"),
            (1, "+4412345678"),
            (2, "anonymous"),
            (2, args[1]),
            (3, "bad"),
        ]:
            values = list(args)
            values[i] = s
            with self.assertRaises(RuntimeError):
                stage.route(*values)


if __name__ == "__main__":
    unittest.main()
