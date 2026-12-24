"""Owner-run disposable Compose stack. No upstream or credential in rehearsal."""

import json
import os
from pathlib import Path
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MODELS = ("gpt-live-1.2", "gpt-realtime-2.1")


def validate(config):
    nets = config["networks"]
    if set(nets) != {"default", "checkpoints"} or any(
        n.get("internal") is not True
        or n.get("external")
        or n.get("driver", "bridge") != "bridge"
        for n in nets.values()
    ):
        raise ValueError("isolated networks required")
    if any(
        v.get("external") or v.get("driver_opts")
        for v in config.get("volumes", {}).values()
    ):
        raise ValueError("private volumes required")
    services = config["services"]
    if set(services) != set(
        "postgres witness api voice asterisk peer acceptance web".split()
    ):
        raise ValueError("unexpected service")
    for name, s in services.items():
        mode = "service:asterisk" if name == "acceptance" else None
        if (
            s.get("network_mode") != mode
            or any(
                s.get(k)
                for k in (
                    "privileged",
                    "devices",
                    "ports",
                    "cap_add",
                    "pid",
                    "ipc",
                    "extra_hosts",
                    "secrets",
                    "configs",
                )
            )
            or any(v["type"] != "volume" for v in s.get("volumes", []))
        ):
            raise ValueError("unexpected access")


class Stack:
    def __init__(self, root=ROOT):
        self.root = root
        self.env = {k: os.environ[k] for k in ("PATH", "HOME")}
        for k in (
            "PG_ADMIN CHECKPOINT_ADMIN CHECKPOINT_PASSWORD API_PASSWORD VOICE_PASSWORD "
            "CONTROL_KEY PBX_KEY API_ROOT VOICE_ROOT BOT_WEBHOOK MCP_FIXTURE_KEY"
        ).split():
            self.env[k] = secrets.token_hex(32)
        self.cmd = [
            "docker",
            "--context",
            "default",
            "compose",
            "--env-file",
            os.devnull,
            "--project-directory",
            str(self.root),
            "-p",
            "csp" + secrets.token_hex(8),
            "--profile",
            "checks",
            "-f",
        ]
        self.config = json.loads(
            subprocess.check_output(
                [*self.cmd, "compose.yaml", "config", "--format", "json"],
                cwd=self.root,
                env=self.env,
            )
        )
        validate(self.config)
        s = self.config["services"]
        del s["web"]
        s["peer"]["environment"]["PRODUCT_PILOT"] = "1"
        s["api"]["environment"]["PRODUCT_PILOT"] = "1"
        s["voice"]["environment"]["VOICE_PROBE"] = "1"
        s["acceptance"]["environment"].update(PYTHONPATH="/checks", FULL="no")
        s["asterisk"]["command"] = [
            "sh",
            "-ec",
            "sed -i '/^contact=/s/:5060/:5098/' /gateway/lab-endpoint.inc; exec sh /gateway/start.sh",
        ]

    def configure(self, model, directory=None):
        if model not in MODELS:
            raise ValueError("unknown arm")
        s = self.config["services"]
        for name in ("voice", "acceptance"):
            s[name]["environment"]["VOICE_BENCH_MODEL"] = model
        mount = {"target": "/run/cs-product", "source": "pilot", "type": "volume"}
        if directory is None:
            self.config["volumes"]["pilot"] = {}
            s["acceptance"]["environment"]["REHEARSAL"] = "yes"
        else:
            mount.update(type="bind", source=str(directory), read_only=True)
            s["acceptance"]["environment"].pop("REHEARSAL", None)
        s["acceptance"]["volumes"] = [mount]
        s["peer"]["volumes"] = [dict(mount, read_only=True)]

    def run(self, *args, timeout=300):
        if getattr(self, "diagnostics", None) and args[0] == "run":
            import tempfile
            from product_diagnostics import scrub, write, MAX_TEXT

            view, index = self.diagnostics
            with tempfile.TemporaryFile() as output:
                try:
                    subprocess.run(
                        [*self.cmd, "-", *args],
                        cwd=self.root,
                        env=self.env,
                        check=True,
                        timeout=timeout,
                        input=json.dumps(self.config).encode(),
                        stdout=output,
                        stderr=subprocess.STDOUT,
                    )
                finally:
                    output.seek(0)
                    data = output.read(MAX_TEXT + 1)
                    if len(data) > MAX_TEXT:
                        data = data[:MAX_TEXT].rpartition(b"\n")[0] + b"\n[truncated]"
                    write(view, f"{index}-acceptance.log", scrub(data))
            return
        subprocess.run(
            [*self.cmd, "-", *args],
            cwd=self.root,
            env=self.env,
            check=True,
            timeout=timeout,
            input=json.dumps(self.config).encode(),
        )

    def call(self, rehearsal=True):
        args = ["python3", "-u", "/checks/product_call.py"]
        if rehearsal:
            args = [
                "sh",
                "-ec",
                "python3 -u /checks/pilot_fixture.py & fixture=$!; "
                'python3 -u /checks/product_call.py; wait "$fixture"',
            ]
        try:
            self.run("up", "--wait", "--no-build", "--pull", "never", "api", "asterisk")
            self.run("run", "--rm", "-T", "--no-deps", "acceptance", *args)
        finally:
            try:
                if getattr(self, "diagnostics", None):
                    from product_diagnostics import capture

                    view, index = self.diagnostics
                    capture(
                        view,
                        f"{index}-compose.log",
                        [
                            *self.cmd,
                            "-",
                            "logs",
                            "--no-color",
                            "--timestamps",
                            "--tail",
                            "3000",
                        ],
                        input=json.dumps(self.config).encode(),
                        cwd=self.root,
                        env=self.env,
                    )
            finally:
                self.run("down", "--volumes", "--timeout", "5")


if __name__ == "__main__":
    if sys.argv[1:] not in (["check"], ["rehearse"]):
        raise SystemExit("use check or rehearse")
    stack = Stack()
    for model in MODELS:
        stack.configure(model)
        stack.run("config", "--quiet")
        if sys.argv[1] == "rehearse":
            if model == MODELS[0]:
                stack.run("build", timeout=2400)
            stack.call()
    if sys.argv[1] == "rehearse":
        stack.config["services"]["acceptance"]["environment"]["WRONG_REPORT"] = "1"
        stack.call()
