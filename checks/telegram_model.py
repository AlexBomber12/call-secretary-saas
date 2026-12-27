"""Exercise the SERVER 028 overlay chain without starting any containers."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server"))
import publish
import telegram_release as release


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
            "services": {"web": {"image": release.PRIOR["web"]}}
        },
        "backend-028/new.json": {"services": {"api": {"image": release.PRIOR["api"]}}},
        "new.json": release.release_overlay("new"),
        "old.json": release.release_overlay("old"),
    }.items():
        (root / path).parent.mkdir(exist_ok=True)
        (root / path).write_text(json.dumps(model))
    for version, cmd in release.compose(p).items():
        cfg = json.loads(
            subprocess.check_output(
                cmd + ["config", "--format", "json"], env=publish.ENV | p.ENV
            )
        )
        release.validate(cfg, version)
        cfg["services"]["api"]["ports"] = [{"target": 443}]
        try:
            release.validate(cfg, version)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Published API accepted")
        print("PASS SERVER overlay", version)


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as td,
        patch.object(release, "ROOT", Path(td)),
        patch.object(release, "FOLDER", Path(td)),
        patch.object(publish, "DIR", Path(td) / "hello-v1"),
    ):
        render(Path(td))
