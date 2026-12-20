"""Print the acceptance contract or run the selected offline suites once each."""

import argparse, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = (ROOT / "docs/SPEC.md").read_text(encoding="utf-8")
rows = dict(re.findall(r"^\| (T\d\d) \| (.*) \|$", spec, re.M))
coverage = {
    "T01": "fast compose browser faults",
    "T02": "faults",
    "T03": "fast full",
    "T04": "faults full",
    "T05": "full faults",
    "T06": "fast faults full",
    "T07": "faults",
    "T08": "fast faults",
    "T09": "faults",
    "T10": "faults browser",
    "T11": "fast faults limits",
    "T12": "fast faults full",
    "T13": "fast browser",
    "T14": "faults",
    "T15": "fast faults",
    "T16": "faults full reference",
    "T17": "fast faults compose",
}
assert list(rows) == list(coverage) == [f"T{i:02}" for i in range(1, 18)]


def select(ids):
    if set(ids) - coverage.keys():
        raise ValueError("Only T01 through T17 are offline checks")
    return {key: tuple(coverage[key].split()) for key in ids or coverage}


extensions = ("quick", "sip", "identity", "mcp")


def commands(legacy):
    return {
        **{
            mode: [sys.executable, "checks/run.py", mode]
            for mode in ("fast", "browser", "faults", "full", "limits", *extensions)
        },
        "compose": [sys.executable, "offline/compose.py", "test"],
        "reference": [
            sys.executable,
            "offline/reference.py",
            str(Path(legacy).resolve()),
        ]
        if legacy
        else None,
    }


def results(selected, status):
    out = {}
    for key, suites in selected.items():
        values = {status.get(mode, "BLOCKED") for mode in suites}
        out[key] = (
            "FAIL" if "FAIL" in values else "PASS" if values == {"PASS"} else "BLOCKED"
        )
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*", help="T01 through T17, default all")
    parser.add_argument(
        "--run", action="store_true", help="execute locally after LAB.md preparation"
    )
    parser.add_argument("--legacy", help="read-only reference path for T16")
    parser.add_argument(
        "--extensions",
        action="store_true",
        help="also run outbound, SIP, identity and MCP lab suites",
    )
    args = parser.parse_args()
    try:
        selected = select(args.ids)
        if args.extensions:
            selected.update({mode: (mode,) for mode in extensions})
    except ValueError as exc:
        parser.error(str(exc))
    for key, suites in selected.items():
        print(key, "+".join(suites), rows.get(key, "Extension suite"), flush=True)
    if not args.run:
        return 0
    status = {}
    for mode, cmd in commands(args.legacy).items():
        if not any(mode in group for group in selected.values()):
            continue
        if not cmd:
            print("BLOCKED reference requires --legacy", flush=True)
            continue
        rc = subprocess.run(cmd, cwd=ROOT).returncode
        status[mode] = "PASS" if rc == 0 else "FAIL"
    outcome = results(selected, status)
    print(
        "Selected suite results. Inspect individual assertions and retained evidence before sign-off."
    )
    for key, value in outcome.items():
        print(key, value)
    return int(any(v != "PASS" for v in outcome.values()))


if __name__ == "__main__":
    sys.exit(main())
