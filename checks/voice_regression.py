"""Bounded local regression jobs. Record every attempt, surface new exceptions only."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUITES = (
    "date_controls",
    "test_date_controls",
    "test_controlled",
    "test_audio_match",
    "test_brief",
    "test_recipient",
    "test_voice_quality",
    "test_voice_regression",
    "test_openai_voice",
)
MODES = ("portable", "audio", "recipient", "vm", "openai", "all")


def validate(name, row):
    keys = {"component", "attempts", "issues"}
    if name == "recipient":
        keys.add("model")
    if (
        set(row) != keys
        or row["component"] != name
        or row["attempts"] != {"controlled": 24, "recipient": 84}[name]
        or not isinstance(row["issues"], list)
        or len(row["issues"]) > row["attempts"]
    ):
        raise ValueError("invalid result shape")
    if name == "recipient":
        from recipient import SHA

        if row["model"] != SHA:
            raise ValueError("wrong reader")
    return True


def group(name, issues):
    counts = Counter()
    for issue in issues:
        codes = issue["issues"] if name == "controlled" else [issue["reason"]]
        if not isinstance(codes, list) or not codes:
            raise ValueError("invalid diagnostics")
        for code in codes:
            parts = [
                name,
                issue["lang"],
                issue["case"],
                issue.get("path", issue.get("pack")),
                issue.get("variant", "-"),
                code,
            ]
            if not all(
                isinstance(s, str) and re.fullmatch(r"[a-zA-Z0-9_:-]{1,48}", s)
                for s in parts
            ):
                raise ValueError("unsafe diagnostic")
            counts["/".join(parts)] += 1
    return counts


def record(root, revision, mode, issues, status):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    files = sorted(root.glob(mode + "-*.json"))
    baseline = json.loads(files[-1].read_text())["exceptions"] if files else {}
    row = {
        "revision": revision,
        "scope": mode,
        "status": status,
        "exceptions": issues,
        "release": "BLOCKED",
    }
    target = root / f"{mode}-{time.time_ns()}.json"
    tmp = target.with_suffix(".tmp")
    with tmp.open("x") as f:
        json.dump(row, f, sort_keys=True)
    tmp.replace(target)
    return {k: v for k, v in issues.items() if v > baseline.get(k, 0)}


def execute(cmd, timeout=120):
    return subprocess.run(
        cmd,
        cwd=ROOT,
        env={
            **os.environ,
            "HF_HUB_OFFLINE": "1",
            "LAB_DIAGNOSTICS": "0",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        capture_output=True,
        timeout=timeout,
        check=False,
    )


def jobs(mode):
    for suite in SUITES:
        yield suite, [sys.executable, "checks/" + suite + ".py"], 90
    if mode in ("audio", "all"):
        yield "controlled", [sys.executable, "checks/controlled.py"], 1200
    if mode in ("recipient", "all"):
        yield (
            "recipient",
            [sys.executable, "checks/recipient.py", os.getenv("VQ_READER", "")],
            1200,
        )
    if mode in ("vm", "openai", "all"):
        yield (
            "build",
            [
                "cargo",
                "build",
                "--offline",
                "--locked",
                "--target",
                "x86_64-unknown-linux-musl",
                "--features",
                "sandbox",
                "--bin",
                "api",
                "--bin",
                "voice",
            ],
            1200,
        )
        if mode == "openai":
            from openai_voice import MODELS

            for model in MODELS:
                yield model, [sys.executable, "offline/vm/run.py", model], 700
            return
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm") or "npm"
        yield "web", [npm, "--prefix", "web", "--offline", "run", "build"], 240
        for suite in ("quality", "paired", "quick", "mcp", "faults", "full"):
            yield suite, [sys.executable, "offline/vm/run.py", suite], 700


def paired_counts(log):
    from controlled import CASES, LINES

    expected = Counter(
        (lang, case, phase)
        for lang in LINES
        for case in CASES
        for phase in ("start", "checked")
    )
    entries = [
        json.loads(line[3:]) for line in log.splitlines() if line.startswith("VQ ")
    ]
    observed = Counter(
        (e.get("lang"), e.get("case"), e.get("phase")) for e in entries if "phase" in e
    )
    if (
        observed != expected
        or not entries
        or entries[-1].get("paired") != 12
        or "LAB PASS" not in log.splitlines()
    ):
        raise ValueError("partial paired observations")
    return len(expected) // 2


def run(mode):
    os.umask(0o077)
    revision = execute(["git", "rev-parse", "HEAD"]).stdout.decode().strip()
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("unknown revision")
    if execute(["git", "diff", "--quiet", "HEAD", "--"]).returncode:
        raise ValueError("dirty tracked files")
    errors = Counter()
    status = {}
    for name, cmd, timeout in jobs(mode):
        start = time.monotonic()
        verdict = "BLOCKED"
        counts_info = {}
        try:
            if (
                name in ("quality", "paired", "quick", "mcp", "faults", "full")
                or name.startswith("gpt-")
            ) and status["build"]["state"] != "PASS":
                raise ValueError("no valid VM build")
            if name == "full" and status["web"]["state"] != "PASS":
                raise ValueError("no web build")
            proc = execute(cmd, timeout)
            if name.startswith("gpt-") and not proc.returncode:
                from openai_voice import validate_vm

                counts_info["attempts"] = validate_vm(name, proc.stdout.decode())
                counts_info["paid"] = False
            if name == "paired" and not proc.returncode:
                counts_info["attempts"] = paired_counts(proc.stdout.decode())
            if name in ("recipient", "controlled"):
                row = json.loads(proc.stdout)
                validate(name, row)
                counts = group(name, row["issues"])
                counts_info = {
                    "attempts": row["attempts"],
                    "flagged": len(row["issues"]),
                }
                if name == "recipient":
                    counts_info["model"] = row["model"]
                if proc.returncode != int(bool(counts)):
                    raise ValueError("inconsistent status")
                errors.update(counts)
            elif proc.returncode:
                errors[name + "/failed"] += 1
            verdict = "FAIL" if proc.returncode else "PASS"
        except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired):
            errors[name + "/blocked"] += 1
        status[name] = {
            "state": verdict,
            "seconds": round(time.monotonic() - start, 1),
            **counts_info,
        }
    if (
        execute(["git", "rev-parse", "HEAD"]).stdout.decode().strip() != revision
        or execute(["git", "diff", "--quiet", "HEAD", "--"]).returncode
    ):
        errors["source/changed"] += 1
    delta = record(ROOT / ".run" / "voice-journal", revision, mode, errors, status)
    if delta:
        print(json.dumps({"new_or_increased": delta}, sort_keys=True))
    return int(bool(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("scope", choices=MODES)
    sys.exit(run(parser.parse_args().scope))
