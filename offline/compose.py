import os, secrets, subprocess, sys, json
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1])
project = "family" + secrets.token_hex(6)
env = {
    k: os.environ[k]
    for k in (
        "SystemRoot",
        "PATH",
        "HOME",
        "USERPROFILE",
        "TEMP",
        "TMP",
        "APPDATA",
        "LOCALAPPDATA",
    )
    if k in os.environ
}
env.update(
    {
        k: secrets.token_hex(32)
        for k in [
            "PG_ADMIN",
            "CHECKPOINT_ADMIN",
            "CHECKPOINT_PASSWORD",
            "API_PASSWORD",
            "VOICE_PASSWORD",
            "CONTROL_KEY",
            "BOT_WEBHOOK",
        ]
    }
)


def run(*args, read=False):
    return subprocess.run(
        [
            "docker",
            "--context",
            "default",
            "compose",
            "--env-file",
            os.devnull,
            "-p",
            project,
            "-f",
            "compose.yaml",
            "--profile",
            "checks",
            *args,
        ],
        check=True,
        capture_output=read,
        env=env,
    ).stdout


assert sys.argv[1:] in [["test"], ["site"]]
spec = json.loads(run("config", "--format", "json", read=True))
assert all(n["internal"] for n in spec["networks"].values())
for name, s in spec["services"].items():
    assert (
        not s.get("privileged")
        and s.get("network_mode", "service:asterisk") == "service:asterisk"
    )
    assert all(
        v["type"] == "volume" and v["source"] in ("family", "spool", "ledger", "receipts")
        for v in s.get("volumes", [])
    )
    assert all(p["host_ip"] == "127.0.0.1" for p in s.get("ports", []))
run("build")
try:
    run(
        "up",
        "--no-build",
        "--pull",
        "never",
        "--wait",
        "api",
        "web",
        "voice",
        "asterisk",
    )
    if sys.argv[1] == "site":
        print("https://localhost:8443 · synthetic identities only")
        while True:
            action = input("verify or call or quit > ").strip()
            if action == "quit":
                break
            if action in ("verify", "call"):
                run(
                    "run",
                    "--rm",
                    "--no-deps",
                    "acceptance",
                    "python3",
                    "/checks/manual.py",
                    action,
                )
    else:
        run("run", "--rm", "--no-deps", "acceptance")
finally:
    run("down", "--volumes")
