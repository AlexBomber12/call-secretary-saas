"""Read-only validation of controls, labels, response costs and dispatch timing."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observer_replay as o
import sufficiency as s
from report_matrix import cost, digest, hold, render, require


def opportunities(j, arm, answers):
    d = o.BASE / f"blind{1+j//12}-v1" / str(j % 12)
    brief = json.loads((d / "summary.input.json").read_bytes())["question"]
    a = s.Advice(brief, evidence=arm != "original")
    pending = []
    for line in (d / "partial.jsonl").read_bytes().splitlines():
        e = json.loads(line)
        if e["leg"] != "live" or e["event"] not in (s.IN, s.OUT):
            continue
        ms = e["ms"]
        for due, shot, gap in sorted(pending):
            if due < ms:
                a.accept(shot, gap, due)
        pending = [entry for entry in pending if entry[0] >= ms]
        shot = a.observe(e["event"], e["text"], ms)
        if shot and shot[2] <= 4:
            gap, delay, _, _ = answers[j, shot[2]]
            pending.append((ms + delay, shot, gap))
    return len(a.sent)


def audit():
    groups = defaultdict(dict)
    for name, body in o.jobs():
        j, n, arm = name.split("-")
        base = o.ROOT / name
        require(base.with_suffix(".started").read_bytes() == digest(body))
        if base.with_suffix(".error").exists():
            row = (None, 15000, "transport", hold(body))
        else:
            answer = json.loads(base.with_suffix(".json").read_bytes())
            require(answer["model"] == body["model"])
            delay = int(base.with_suffix(".ms").read_text())
            gap, why = (s.diagnose(json.loads(body["input"]), render(answer, "D"))
                        if answer["status"] == "completed" else (None, answer["status"]))
            if why in ("length", "absent"):
                q = json.loads(render(answer, "D"))["quote"]
                turns = [t.get("other", "") for t in json.loads(body["input"])["turns"]]
                if isinstance(q, str) and len(q.strip()) > 65:
                    why = "long_exact" if any(q in t for t in turns) else "long_altered"
                elif why == "absent" and any(q.lower() in t.lower() for t in turns):
                    why = "case"
            row = (gap, delay, why, cost(answer))
        groups[arm][int(j), int(n)] = row
    for arm, rows in groups.items():
        gaps, ms, reasons, prices = zip(*rows.values())
        hints = sum(opportunities(j, arm, rows) for j in range(24))
        scores = Counter()
        if arm != "original":
            for (j, n), (gap, delay, _, _) in rows.items():
                target = o.LABELS[j][n-1]
                if target == "-":
                    continue
                want = dict(n="none", r="route", p="reply")[target]
                scores[target, "ok" if gap == want else "invalid" if not gap else "wrong"] += 1
        print(arm, len(rows), dict(Counter(reasons)), dict(Counter(gaps)),
              "USD", round(sum(prices)/1e9, 6), "median/p90", statistics.median(ms),
              sorted(ms)[(9*len(ms)-1)//10], "late", sum(t>s.MAX_AGE for t in ms),
              "dispatchable", hints, dict(scores))
    print("Total USD incl holds", sum(row[-1] for rows in groups.values() for row in rows.values())/1e9)


if __name__ == "__main__":
    audit()
