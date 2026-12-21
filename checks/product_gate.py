"""One offline product gate. No Studio bridge, remote hosts or paid entry point."""

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SUITES = {
    "quality": (),
    "paired": (),
    "quick": ("O02 ", "Q02 ", "Q04 ", "Q06 "),
    "faults": (
        "phone heard local fallback",
        "neutral fallback frames",
        "hangup preserves last words",
        "caller can interrupt the goodbye",
        "forty short turns",
        "idle after message closes normally",
        "hangup with outstanding transcription",
        "upstream timeout, barge-in",
        "graceful voice drain",
        "voice killed mid-stream",
        "frozen worker expired",
        "voice-only DB partition",
        "API down capture, revoke during summary",
    ),
}


def require(condition):
    if not condition:
        raise ValueError("incomplete or inconsistent product evidence")


def evaluate(suite, log):
    lines = log.splitlines()
    require(
        lines.count("LAB PASS") == 1 and not any(l.startswith("FAIL") for l in lines)
    )
    for tag in (
        "NIC-less canary",
        "SIPp denied conflicting destination",
        *SUITES[suite],
    ):
        require(sum(line.startswith("PASS " + tag) for line in lines) == 1)
    events = [json.loads(line[3:]) for line in lines if line.startswith("VQ ")]
    if suite == "quality":
        require(events[-1:] == [{"release": "BLOCKED", "peer": "scripted"}])
        require(
            [e["case"] for e in events[:-1]]
            == ["I1", "I1-burst", "I1-long", "I6", "O1"]
        )
        require(events[1]["ms"]["opening_span"] >= 7800)
    if suite == "paired":
        require(
            events[-1:]
            == [{"paired": 12, "provider": "closed-vocabulary", "release": "BLOCKED"}]
        )
        expected = {
            (l, c)
            for l in ("it", "ru")
            for c in ("extra", "drop", "included", "pressure", "courier", "late")
        }
        require(
            len(events) == 25
            and {(e["lang"], e["case"]) for e in events[:-1] if e["phase"] == "checked"}
            == expected
        )
    return events


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def main():
    require(not sys.argv[1:] and not os.getenv("VOICE_BENCH_MODEL"))
    target = "x86_64-unknown-linux-musl"
    bins = Path(os.environ.get("CARGO_TARGET_DIR", "target")) / target / "debug"
    env = {**os.environ, "LAB_DIAGNOSTICS": "0", "PYTHONOPTIMIZE": "0"}
    subprocess.run(
        [
            "cargo",
            "build",
            "--locked",
            "--offline",
            "--features",
            "sandbox",
            "--target",
            target,
        ],
        env=env,
        check=True,
    )

    def versions():
        return {name: digest(bins / name) for name in ("api", "voice")}

    built = versions()
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    require(not subprocess.check_output(["git", "status", "--porcelain"]))
    print(
        json.dumps(
            {
                "revision": revision,
                "sha256": built,
                "provider": "synthetic",
                "release": "BLOCKED",
            }
        ),
        flush=True,
    )
    for suite in SUITES:
        require(versions() == built)
        started = time.monotonic()
        stage = "guest"
        test = subprocess.run(
            [sys.executable, "offline/vm/run.py", suite],
            env=env,
            capture_output=True,
            text=True,
            timeout=720,
        )
        try:
            require(test.returncode == 0 and versions() == built)
            stage = "observations"
            events = evaluate(suite, test.stdout)
            stage = "revision"
            require(
                subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
                == revision
                and not subprocess.check_output(["git", "status", "--porcelain"])
            )
        except (ValueError, KeyError, TypeError):
            print(
                json.dumps({"suite": suite, "result": "FAIL", "stage": stage}),
                flush=True,
            )
            raise SystemExit(1) from None
        print(
            json.dumps(
                {
                    "suite": suite,
                    "result": "PASS",
                    "observations": events,
                    "seconds": round(time.monotonic() - started, 2),
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
