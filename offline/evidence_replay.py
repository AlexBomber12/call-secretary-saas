"""Single-use text-only replay. No audio, hidden role, reference answer or tool input."""
import json
import os
from pathlib import Path
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sufficiency as s
from report_matrix import BASE, ASTRA, cost, hold, once, render, require, save, transport
from report_replay import RULES, digest
from product_provider import summary_request

PIN = "1efaa28cc9bf0890f24322df97bc837ee7596026"
FIRST = "14562e24c64e9de71a148aecb1eb1f3563e992fe"
SECOND = "bea6b61713db8ae96763200ceab49b79677442fd"
ROOT = BASE / "evidence-v3"
LIMIT = 1_000_000_000


def report(context):
    require(set(context) == {"question", "started_utc", "speech", "outcome", "report_language"})
    require(context["report_language"] == "ru" and context["outcome"] == "complete")
    require(context["question"] is None or isinstance(context["question"], str))
    require(isinstance(context["started_utc"], str) and context["speech"])
    for turn in context["speech"]:
        require(set(turn) in ({"other_party"}, {"assistant_before", "other_party"})
                and all(isinstance(v, str) for v in turn.values()))
    target, cue = RULES["targets"]["ru"]
    body = dict(model=ASTRA, store=False, reasoning={"effort": "low"},
                instructions=RULES["policy"].format(lang="ru", target=target, cue=cue),
                input=json.dumps(context, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                max_output_tokens=1200)
    summary_request(body, turns=True)
    return body


def snapshots(brief, events, ask=None):
    advice = s.Advice(brief, evidence=True)
    pending = []
    previous = 0
    for event in events:
        if event["leg"] != "live" or event["event"] not in (s.IN, s.OUT):
            continue
        ms = event["ms"]
        require(previous <= ms <= 120000 and isinstance(event["text"], str))
        previous = ms
        for due, shot, gap in sorted(pending, key=lambda x: x[0]):
            if due < ms:
                yield ("receipt", shot[2], due, advice.accept(shot, gap, due))
        pending = [item for item in pending if item[0] >= ms]
        shot = advice.observe(event["event"], event["text"], ms)
        if shot:
            body = s.request(shot[2], shot[3])
            yield ("check", shot[2], ms, body)
            if ask:
                gap, elapsed = ask(shot[2], body, shot[3])
                pending.append((ms + elapsed, shot, gap))
    # No evidence of an opportunity to influence another turn after the last delta.
    for due, shot, _ in pending:
        yield ("receipt", shot[2], due, None)


def cases():
    for group in ("timing", "context"):
        root = BASE / (group + "-v1")
        require((root / "revision").read_text() == PIN)
        for i in range(12):
            folder = root / str(i)
            mark = (root / f"{i}.complete").read_bytes()
            require(mark == (root / f"{i}.started").read_bytes())
            source = folder / "summary.input.json"
            stream = folder / "partial.jsonl"
            require(not source.is_symlink() and source.stat().st_size <= 8192)
            require(not stream.is_symlink() and stream.stat().st_size <= 4_000_000)
            data = json.loads(source.read_bytes())
            events = [json.loads(line) for line in stream.read_bytes().splitlines()]
            body = report(data)
            maximum = sum(hold(row[3]) for row in snapshots(data["question"], events))
            yield f"{group}-{i}", body, data["question"], events, maximum


def run(case, key):
    name, _, brief, events, maximum = case
    # Reports stay frozen at v2. Only the observer prompt changes.
    spent = 0

    def ask(n, request, snap):
        nonlocal spent
        stem = f"{name}-check-{n}"
        start = time.monotonic()
        spent += once(ROOT, stem, request, lambda b: transport._responses(key, b, timeout=4))
        elapsed = int((time.monotonic() - start) * 1000)
        gap = None
        if not (ROOT / (stem + ".error")).exists():
            response = json.loads((ROOT / (stem + ".json")).read_bytes())
            if response["status"] == "completed":
                gap = s.decision(snap, render(response, "D"))
        return gap, elapsed

    log = [(kind, n, ms, result if kind == "receipt" else None)
           for kind, n, ms, result in snapshots(brief, events, ask)]
    save(ROOT / (name + ".log"), json.dumps(log).encode())
    require(spent <= maximum)
    return spent


def prior_cost(root, revision=FIRST):
    count, expected = {FIRST: (105, 144182400), SECOND: (107, 148714800)}[revision]
    require((root / "revision").read_text() == revision)
    markers = list(root.glob("*.started"))
    require(len(markers) == count and not list(root.glob("*.error")))
    total = sum(cost(json.loads(p.with_suffix(".json").read_bytes())) for p in markers)
    require(total == expected)
    return total


def receipt(stem, accepted):
    error = stem.with_suffix(".error")
    if error.exists():
        require(accepted is None)
        return error.read_text()
    response = json.loads(stem.with_suffix(".json").read_bytes())
    require(response["model"] == "gpt-6-luna" and response["status"] == "completed")


def audit(jobs):
    """Match the selected policy against existing receipts without sending anything."""
    selected = 0
    failures = []
    reports = BASE / "evidence-v2"
    for name, body, brief, events, _ in jobs:
        source = reports if brief else ROOT
        require((reports / (name + ".started")).read_bytes() == digest(body))
        response = json.loads((reports / (name + ".json")).read_bytes())
        require(response["status"] == "completed" and render(response, "D"))
        log = json.loads((source / (name + ".log")).read_bytes())
        checks = {n: ms for kind, n, ms, _ in log if kind == "check"}
        outcomes = {n: gap for kind, n, _, gap in log if kind == "receipt"}
        require(checks.keys() == outcomes.keys())
        for _, n, ms, request in snapshots(brief, events):
            if n in checks:
                marker = source / f"{name}-check-{n}.started"
                require(checks.pop(n) == ms and marker.read_bytes() == digest(request))
                error = receipt(marker, outcomes[n])
                if error:
                    failures.append((name, n, error))
                elif outcomes[n]:
                    raw = render(json.loads(marker.with_suffix(".json").read_bytes()), "D")
                    require(s.decision(json.loads(request["input"]), raw) == outcomes[n])
                selected += 1
        require(not checks)
        print(name, [(t, gap) for _, _, t, gap in log if gap])
    print("Selected checks", selected, "unavailable", failures)


def main():
    if sys.argv[1:] == ["audit"]:
        return audit(cases())
    mode, sha = sys.argv[1:]
    require(os.getenv("WSL_DISTRO_NAME") == "CSFamilyLab" and os.getuid() == 0)
    require(re.fullmatch("[a-f0-9]{40}", sha))
    spent = prior_cost(BASE / "evidence-v1") + prior_cost(BASE / "evidence-v2", SECOND)
    jobs = list(cases())
    require(len(jobs) == 24)
    print("Validated archives", len(jobs), flush=True)
    if mode == "inspect":
        return
    require(mode == "approved-text-1")
    key = sys.stdin.buffer.readline(520).strip()
    require(re.fullmatch(rb"sk-[A-Za-z0-9_-]{16,512}", key))
    os.umask(0o077)
    ROOT.mkdir()
    save(ROOT / "revision", sha.encode())
    save(ROOT / "reserved.json", json.dumps(dict(
        combined_usd=1, prior_nanodollars=spent, reports=0, checks_max=96
    )).encode())
    with ThreadPoolExecutor(4) as pool:
        while jobs:
            batch = []
            reserved = spent
            while jobs and len(batch) < 4 and reserved + jobs[0][-1] <= LIMIT:
                reserved += jobs[0][-1]
                batch.append(jobs.pop(0))
            require(batch)
            futures = [pool.submit(run, case, key.decode()) for case in batch]
            spent += sum(f.result() for f in futures)
            print(24 - len(jobs), "USD charged or held", spent / 1e9, flush=True)
            require(len(list(ROOT.glob("*.error"))) < 3)


if __name__ == "__main__":
    main()
