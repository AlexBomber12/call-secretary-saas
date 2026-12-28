"""Build the real relay images, then boot offline with disposable secrets and no routes."""

import json
import os
import secrets
import subprocess as sp
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "deploy/server/runtime"
STANDALONE = ("compose", "site", "inbound", "services", "telegram", "standalone-bot")


def run(tmp):
    project = "cssvc" + secrets.token_hex(7)

    def docker(*args, check=True):
        return sp.run(
            ["docker", "--context", "default", *args],
            cwd=ROOT,
            env={
                "PATH": os.environ["PATH"],
                "HOME": tmp,
                "DOCKER_CONFIG": tmp,
                "PILOT_KEYS": tmp,
                "PILOT_ORIGIN": "https://hellofor.me",
            },
            capture_output=True,
            text=True,
            check=check,
            timeout=300,
        )

    files = []
    for f in STANDALONE:
        files.extend(["-f", str(RUNTIME / (f + ".yaml"))])
    spec = json.loads(
        docker(
            "compose",
            "--env-file",
            "/dev/null",
            "-p",
            project,
            *files,
            "--profile",
            "telegram",
            "config",
            "--format",
            "json",
        ).stdout
    )
    services = spec["services"]
    assert {s["source"] for s in services["models"]["secrets"]} == {
        "model-key",
        "model-limits",
    }
    assert not services["bot"].get("secrets")
    for role, service in services.items():
        assert not service.get("ports")
        for s in service.get("secrets", []):
            if s["source"].startswith("telegram-"):
                assert role == "api"
            if s["source"].startswith("model-"):
                assert role == "models"
    for role, target in (("models", "inboundrelay"), ("bot", "telegramrelay")):
        tag = project + "-" + target
        try:
            docker(
                "build",
                "-f",
                "deploy/server/Dockerfile",
                "--target",
                target,
                "-t",
                tag,
                ".",
            )
            # Own tmpfs only. No configured key, host files or inherited mounts.
            opts = [
                "--rm",
                "--network",
                "none",
                "--name",
                tag,
                "--cap-drop=ALL",
                "--read-only",
                "--security-opt=no-new-privileges",
            ]
            for mount in (
                ["live", "report", "state", "run/secrets"]
                if role == "models"
                else ["bot"]
            ):
                opts.extend(
                    ["--tmpfs", "/" + mount + ":rw,noexec,nosuid,nodev,size=2m"]
                )
            command = """set -eu
            test -r /proc/net/route && test -r /proc/net/ipv6_route || exit 1
            if grep -q '00000000 ' /proc/net/route || grep -v ' lo$' /proc/net/ipv6_route | grep -q .; then exit 1; fi
            """
            if role == "models":
                command += """
                printf 'sk-offline-fixture-only' >/run/secrets/model-key
                printf '2 6' >/run/secrets/model-limits
                python3 -IuB /opt/model_relay.py service &
                pid=$!
                ready() { test -S /live/live.sock && test -S /report/report.sock && test -s /state/usage.sqlite; }
                """
            else:
                command += """
                python3 -IuB /opt/bot_transport.py &
                pid=$!
                ready() { test -S /bot/bot.sock; }
                """
            command += """
            deadline=15
            until ready; do
                kill -0 "$pid"
                test "$deadline" -gt 0 || exit 1
                sleep 1
                deadline=$((deadline-1))
            done
            kill "$pid"
            """
            docker("run", *opts, "--entrypoint", "sh", tag, "-c", command)
            if role == "models":
                docker(
                    "run",
                    *opts,
                    "--entrypoint",
                    "sh",
                    tag,
                    "-c",
                    command.replace("printf '2 6'", "printf 'provider'"),
                )
            print("PASS isolated service startup", role, flush=True)
        finally:
            docker("rm", "-f", tag, check=False)
            docker("image", "rm", tag, check=False)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("requires assertions")
    with tempfile.TemporaryDirectory() as tmp:
        run(tmp)
