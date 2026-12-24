"""Two NIC-less product arms, plus a separate preview of exploratory scenarios."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import controlled
import live_phone
import openai_voice
from product_gate import digest, require

ARMS = {"duplex-live": "gpt-live-1.2", "duplex-realtime": "gpt-realtime-2.1"}
# One per language, three incoming and three outgoing. Keep the no-question control.
PILOT = ("courtyard", "shoe_shop", "bike_box", "school_trip", "repair_depot", "choir")


GOALS = ("courtyard", "shoe_shop", "pool_lift", "electrician", "repair_depot", "choir")


def plan(pilot=False, *, selection=PILOT):
    # Reuse the reviewed role catalogue only. No Studio bridge or secretary prompt.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline" / "studio"))
    try:
        import profiles
    finally:
        sys.path.pop(0)
    cases = (
        [(name, tuple(profiles.STYLES)[i % 3]) for i, name in enumerate(selection)]
        if pilot
        else [job.rsplit("_", 1) for job, _ in profiles.JOBS]
    )
    for index, (name, style) in enumerate(cases):
        lang, direction, role, goal = profiles.CASES[name]
        scenario = name + "_" + style
        role += (
            " Give conditional details only on relevant enquiry. "
            + profiles.STYLES[style]
        )
        caller = live_phone.setup(profiles.studio.LANGUAGES[lang], direction, role)
        product = {"language": lang}
        if direction == "outbound":
            product["title"] = goal
        for model in list(ARMS.values())[:: (-1 if index % 2 else 1)]:
            yield {
                "id": hashlib.sha256(
                    f"exploratory/v1/{scenario}/{model}".encode()
                ).hexdigest()[:20],
                "scenario": scenario,
                "style": style,
                "lang": lang,
                "direction": direction,
                "caller": caller,
                "product": product,
                "profile": model,
            }


def audit(model, log):
    require(model in ARMS.values())
    lines = log.splitlines()
    for prefix in (
        "PASS NIC-less canary",
        "PASS SIPp denied conflicting destination",
        "LAB PASS",
    ):
        require(sum(line.startswith(prefix) for line in lines) == 1)
    require(not any(l.startswith("FAIL") for l in lines))
    count = openai_voice.validate_vm(model, log)
    events = [json.loads(l[3:]) for l in lines if l.startswith("VQ ")]
    require(len(events) == count * 3 + 2)
    require(
        events[-1]
        == {"paired": 12, "provider": "closed-vocabulary", "release": "BLOCKED"}
    )
    for index, (lang, case) in enumerate(
        (l, c) for l in controlled.LINES for c in controlled.CASES
    ):
        start, receipt, end = events[3 * index : 3 * index + 3]
        identity = {"lang": lang, "case": case}
        require(
            start == dict(identity, phase="start")
            and end == dict(identity, phase="checked")
        )
        seconds = receipt.get("seconds")
        require(type(seconds) in (float, int) and 0 < seconds <= 30)
        require(
            receipt
            == dict(identity, caller=live_phone.CALLER, synthetic=True, seconds=seconds)
            and receipt["synthetic"] is True
        )
    return count


def offline():
    def revision():
        require(not subprocess.check_output(["git", "status", "--porcelain"]))
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()

    rev = revision()
    require(not os.getenv("VOICE_BENCH_MODEL"))
    target = "x86_64-unknown-linux-musl"
    bins = Path(os.environ.get("CARGO_TARGET_DIR", "target")) / target / "debug"
    subprocess.run(
        [
            "cargo",
            "build",
            "--offline",
            "--locked",
            "--features",
            "sandbox",
            "--target",
            target,
        ],
        check=True,
    )

    def hashes():
        return {name: digest(bins / name) for name in ("api", "voice")}

    built = hashes()
    print(
        json.dumps(
            {
                "revision": rev,
                "sha256": built,
                "caller": live_phone.CALLER,
                "provider": "synthetic",
                "release": "BLOCKED",
            }
        ),
        flush=True,
    )
    for suite, model in ARMS.items():
        require(revision() == rev and built == hashes())
        trial = subprocess.run(
            [sys.executable, "offline/vm/run.py", suite],
            check=False,
            capture_output=True,
            text=True,
            timeout=710,
            env={**os.environ, "LAB_DIAGNOSTICS": "0", "PYTHONOPTIMIZE": "0"},
        )
        try:
            require(trial.returncode == 0 and revision() == rev and built == hashes())
            count = audit(model, trial.stdout)
        except (ValueError, TypeError, KeyError):
            # Emit bounded diagnostics only. Never copy transcript or provider data.
            done = 0
            case = None
            for line in trial.stdout.splitlines():
                if not line.startswith("VQ "):
                    continue
                try:
                    row = json.loads(line[3:])
                except ValueError:
                    continue
                if (
                    isinstance(row, dict)
                    and row.get("lang") in ("it", "ru")
                    and row.get("case") in controlled.CASES
                ):
                    case = [row["lang"], row["case"]]
                    done += int(row.get("phase") == "checked")
            print(
                json.dumps(
                    {
                        "suite": suite,
                        "result": "FAIL",
                        "last_case": case,
                        "checked": done,
                        "exit": trial.returncode,
                    }
                ),
                flush=True,
            )
            raise SystemExit(1) from None
        print(
            json.dumps(
                {
                    "suite": suite,
                    "profile": model,
                    "result": "PASS",
                    "caller_receipts": count,
                    "product_receipts": count,
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("offline", "pilot", "preview"))
    mode = parser.parse_args().mode
    if mode == "offline":
        offline()
    else:
        print(
            json.dumps(
                {
                    "authorized": False,
                    "exploratory": True,
                    "rows": list(plan(mode == "pilot")),
                }
            )
        )
