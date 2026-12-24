"""Read-only, no-network comparison of completed synthetic WSL pairs."""
import json
import sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
from report_matrix import BASE, cost, require
import review


def gaps(activity):
    # Frame masks: 1 caller only, 2 secretary only, 3 both, 0 silence.
    # Measure clean handoffs only. A handoff can include a backchannel.
    previous = silence = 0
    values = []
    for frame in activity:
        if not frame:
            silence += 40
            continue
        if previous == 1 and frame == 2:
            values.append(silence)
        previous, silence = frame, 0
    return values


def pair(a, b):
    require(a["id"] != b["id"] and {a["arm"], b["arm"]} == {"A", "B"})
    require(a["profile"] == "gpt-live-1.2")
    require(a["experiment"] in ("timing-v1", "context-low-v1", "context-medium-v1"))
    for key in ("scenario", "caller", "product", "profile", "experiment"):
        require(a[key] == b[key])


def read(path):
    return json.loads(path.read_bytes())


def audit(root):
    arms = {"A": [], "B": []}
    seen = set()
    for i in range(0, 12, 2):
        folders = [root / str(i), root / str(i+1)]
        results = [read(d / "result.json") for d in folders]
        pair(*(result["row"] for result in results))
        for d, result in zip(folders, results):
            row = result["row"]
            require(row["id"] not in seen)
            seen.add(row["id"])
            require((root / (d.name + ".complete")).read_text() == row["id"])
            data = dict(result["evidence"], wav=(d / "phone.wav").read_bytes())
            activity = []
            metrics = review.metrics(data, activity=activity)
            owner, peer = [read(d / (view + ".json"))["answer"] for view in ("owner", "peer")]
            receipts = result["receipts"]
            seconds = sum(receipts[k]["seconds"] for k in ("caller", "live"))
            usd = seconds / 1200
            for view in ("summary", "peer", "owner"):
                usd += cost(read(d / (view + ".response.json"))) / 1e9
            checks = list(d.glob("check-*.json"))
            require(len(checks) <= 4 and not (d / "floor_once.ack").exists())
            for check in checks:
                u = read(check)["usage"]
                # Compact receipts omit cache detail. Allow 30m writes on every input.
                usd += (u["input_tokens"] * 0.125 + u["output_tokens"] * 0.5) / 1e6
            record = dict(duration=metrics["duration_ms"], overlap=metrics["overlap_ms"],
                          achieved=int(owner["goal"] == "achieved"), peer_ok=int(peer["verdict"] == "ok"),
                          hints=len(list(d.glob("check_*.ack"))), checks=len(checks), usd=usd)
            arms[row["arm"]].append((record, gaps(activity)))
            print(d.name, row["scenario"], row["arm"], owner["goal"], peer["verdict"],
                  record["duration"], record["overlap"], record["hints"])
    for arm, values in arms.items():
        pauses = [p for _, times in values for p in times]
        print(arm, {k: round(sum(r[k] for r, _ in values), 5) for k in values[0][0]},
              "clean transitions", len(pauses), "median ms", median(pauses) if pauses else None)


if __name__ == "__main__":
    for name in ("timing-v1", "context-v1"):
        print(name)
        audit(BASE / name)
