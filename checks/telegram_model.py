"""Exercise the SERVER 028 overlay chain without starting any containers."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server"))
import publish
import telegram_release as release


def compose_env(overrides):
    # The fixture renders config as the caller, including CI's per-user plugin.
    # Do not forward the general environment or change the owner installer.
    return publish.ENV | overrides | {"HOME": str(Path.home()), "PATH": os.environ["PATH"]}


def render(root):
    p = SimpleNamespace(
        BASE=["docker", "compose", "--env-file", "/dev/null", "-p", "tgmodel"],
        ENV={"PILOT_KEYS": str(root)},
    )
    discovery = {
        "services": {
            "web": {
                "volumes": [
                    str(root / "proxy") + ":/etc/nginx/nginx.conf:ro",
                    str(root / "ipc") + ":/ipc:ro",
                ]
            }
        }
    }
    for path, model in {
        "carrier.json": {"networks": {"carrier": {"internal": False}}},
        "hello-v1/bridge.json": publish.bridge(),
        "hello-discovery-v1/candidate.json": discovery,
        "invite-2da0c6a/update.json": {
            "services": {
                "web": {
                    "image": release.PRIOR["web"],
                    "build": {
                        "context": str(root / "invite-2da0c6a" / "source"),
                        "target": "siteweb",
                        "dockerfile": "deploy/server/Dockerfile",
                    },
                }
            }
        },
        "backend-028/new.json": {
            "services": {
                "api": {"image": release.PRIOR["api"]},
                "voice": {"image": "cs-operator-voice:b028-new-2da0c6a"},
            }
        },
    }.items():
        (root / path).parent.mkdir(exist_ok=True)
        (root / path).write_text(json.dumps(model))

    def run(cmd, capture):
        assert capture and cmd[-3:] == ["config", "--format", "json"]
        return subprocess.check_output(cmd, env=compose_env(p.ENV))

    p.run = run
    commands = release.compose(p)
    # First attempt may already have written the old release overlay.
    (root / "old.json").write_text(
        json.dumps(
            {
                "services": {
                    "web": {"image": "cs-operator-web:tg1-old"},
                    "api": {"image": "cs-operator-api:tg1-old"},
                }
            }
        )
    )
    stale = json.loads(run(commands["old"] + ["config", "--format", "json"], True))
    assert (
        Path(stale["services"]["web"]["build"]["context"])
        == root / "invite-2da0c6a" / "source"
    )
    try:
        release.validate(stale, "old")
    except RuntimeError as err:
        assert str(err) == "old web source mismatch"
    else:
        raise AssertionError("Previous invitation tree accepted")
    release.prepare_models(p, commands)
    for version, cmd in commands.items():
        cfg = json.loads(run(cmd + ["config", "--format", "json"], True))
        release.validate(cfg, version)
        web = cfg["services"]["web"]
        assert Path(web["build"]["context"]) == release.TREE
        for location, change in (
            (web["build"], {"context": str(root / "invite-2da0c6a" / "source")}),
            (web["build"], {"dockerfile": "other"}),
            (web["build"], {"target": "pilotweb"}),
            (web, {"privileged": True}),
            (web, {"read_only": False}),
            (web, {"ports": [{"target": 443}]}),
            (cfg["services"]["api"], {"ports": [{"target": 443}]}),
        ):
            with patch.dict(location, change):
                try:
                    release.validate(cfg, version)
                except RuntimeError:
                    pass
                else:
                    raise AssertionError(f"Unexpected {change} accepted")
        print("PASS SERVER overlay", version)
    (root / "recovery.json").touch()
    try:
        release.prepare_models(p, commands)
    except RuntimeError:
        return
    raise AssertionError("Existing recovery state ignored")


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as td,
        patch.object(release, "ROOT", Path(td)),
        patch.object(release, "FOLDER", Path(td)),
        patch.object(publish, "DIR", Path(td) / "hello-v1"),
    ):
        render(Path(td))
