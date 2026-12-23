"""Offline read-only unmasking after both blocks are graded. No raw dialogue output."""
import os
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import product_provider as provider
from turn_audit import BASE, cost, read, require, review
from product_broker import BLIND, OBSERVE, control


def collect(base, modes=BLIND[:2]):
    records = []
    revisions = set()
    for mode in modes:
        root = base / (mode + "-v1")
        revisions.add((root / "revision").read_text())
        with patch.dict(os.environ, {"CS_LIVE_AB": mode}):
            schedule = provider.schedule()
        for i, row in enumerate(schedule):
            d = root / str(i)
            require((root / f"{i}.complete").read_text() == row["id"])
            result = read(d / "result.json")
            require(result["row"] == row)
            evidence = dict(result["evidence"], wav=(d / "phone.wav").read_bytes())
            stats = review.metrics(evidence)
            grades = {}
            usd = sum(result["receipts"][k]["seconds"] for k in ("caller", "live")) / 1200
            usd += cost(read(d / "summary.response.json")) / 1e9
            for view in ("owner", "peer"):
                raw = read(d / (view + ".response.json"))
                answer = review.read(raw, stats["duration_ms"])
                saved = read(d / (view + ".json"))
                require(saved["answer"] == answer)
                require(saved["completion"] == review.completion(evidence, answer))
                grades[view] = saved
                usd += cost(raw) / 1e9
            checks = list(d.glob("check-*.started"))
            require(len(checks) <= 4 and not (d / "floor_once.ack").exists())
            if control(row["experiment"], row["arm"]):
                require(not checks and not list(d.glob("check_*.ack")))
            for marker in checks:
                receipt = read(marker.with_suffix(".json"))
                usage = receipt.get("usage")
                if mode in OBSERVE:
                    require(row["arm"] == "B" and receipt["model"] == provider.OBSERVER)
                    usd += cost(receipt) / 1e9 if usage else .12
                elif usage:
                    usd += (usage["input_tokens"] * .125 + usage["output_tokens"] * .5) / 1e6
                else:
                    usd += .002
            records.append(dict(case=row["scenario"], arm=row["arm"],
                                goal=grades["owner"]["completion"],
                                grade=grades["owner"]["answer"]["goal"],
                                peer=grades["peer"]["answer"]["verdict"],
                                overlap=stats["overlap_ms"], duration=stats["duration_ms"],
                                hints=len(list(d.glob("check_*.ack"))), cost=usd))
    require(len(revisions) == 1 and len(records) == 24)
    return records


if __name__ == "__main__":
    require(sys.argv[1:] in ([], ["observe"]))
    data = collect(BASE, OBSERVE if sys.argv[1:] else BLIND[:2])
    for record in data:
        print(*record.values())
    for arm in "AB":
        rows = [r for r in data if r["arm"] == arm]
        print(arm, "achieved", sum(r["goal"] == "achieved" for r in rows),
              "peer ok", sum(r["peer"] == "ok" for r in rows),
              {k: round(sum(r[k] for r in rows), 5)
               for k in ("overlap", "duration", "hints", "cost")})
