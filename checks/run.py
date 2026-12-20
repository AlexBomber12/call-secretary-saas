"""Independent suites. Summary results apply to probes, not all SPEC rows."""

import json, os, subprocess, sys, time, shutil
from pathlib import Path

assert __debug__ and set(sys.argv[1:]) <= {
    "quality",
    "paired",
    "sip",
    "identity",
    "mcp",
    "quick",
    "limits",
    "browser",
    "full",
    "faults",
    "vm",
    "fast",
}
root = Path(__file__).resolve().parents[1]
os.chdir(root)
revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
out = Path(".run") / revision / ("-".join(sys.argv[1:]) or "fast")
out.mkdir(parents=True, exist_ok=True)
checks = {}


def probe(name, cmd, cwd=root):
    print(name, flush=True)
    start = time.monotonic()
    try:
        r = subprocess.run(
            cmd, cwd=cwd, check=False, text=True, capture_output=True, errors="replace"
        )
        status = "PASS" if not r.returncode else "FAIL"
        lines = [
            line
            for line in r.stdout.splitlines()
            if line.startswith(
                (
                    "VQ ",
                    "PASS ",
                    "LAB PASS",
                    "test result",
                    "return time",
                    "  6 passed",
                    "svelte-check found",
                    "postgres (",
                    "Asterisk ",
                    " SIPp v",
                )
            )
        ]
    except FileNotFoundError:
        status = "BLOCKED"
        lines = ["missing " + cmd[0]]
    checks[name] = dict(
        status=status, seconds=round(time.monotonic() - start, 2), evidence=lines
    )
    print(status, *lines, sep="\n", flush=True)
    (out / "checks.json").write_text(
        json.dumps(dict(revision=revision, checks=checks), indent=2)
    )


if not sys.argv[1:] or "fast" in sys.argv:
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm") or "npm"
    for name, args in [
        ("fmt", "fmt --check"),
        (
            "clippy",
            "clippy --offline --locked --all-targets --all-features -- -D warnings",
        ),
        ("rust", "test --offline --locked"),
        ("release", "build --offline --locked --release"),
    ]:
        probe(name, ["cargo", *args.split()])
    probe(
        "release-guard",
        [
            sys.executable,
            "checks/release.py",
            str(Path(os.getenv("CARGO_TARGET_DIR", "target")) / "release"),
        ],
    )
    probe("voice-quality-oracle", [sys.executable,"checks/test_voice_quality.py"])
    probe("sql", ["node", "sql.mjs"], root / "web")
    for name in ["client", "check", "lint", "build"]:
        probe(name, [npm, "run", name], root / "web")
    probe("types", ["git", "diff", "--exit-code", "HEAD", "--", "web/src/api.d.ts"])
    probe(
        "viewport", [npm, "exec", "--offline", "--", "playwright", "test"], root / "web"
    )
for mode in ("quality","paired","sip","identity","mcp", "quick", "browser", "full", "faults", "limits"):
    if mode in sys.argv or "vm" in sys.argv:
        probe(mode, [sys.executable, "offline/vm/run.py", mode])
assert checks
sys.exit(any(v["status"] != "PASS" for v in checks.values()))
