"""Offline read-only unmasking after both blocks are graded. No raw dialogue output."""
import hashlib
import os
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import product_provider as provider
from turn_audit import BASE, cost, read, require, review
from product_broker import BLIND, OBSERVE, PREPARE, control, needs_plan


def plan_cost(d, row):
    import json
    from preparation import ASTRA, request, parse, render, digest

    require(not list(d.glob("check*")))
    # The broker matches decline IDs to fixed refusal payloads. An action
    # refusal is the only permitted append, on the same leg as its request.
    pending = {"caller": 0, "live": 0}
    for line in (d / "events.jsonl").read_bytes().splitlines():
        event = json.loads(line)
        kind, leg = event["type"], event.get("leg")
        require(kind != "session.thinking.appended")
        if kind == "session.delegation.created":
            require(leg in pending)
            pending[leg] += 1
        if kind == "session.instructions.appended":
            require(leg in pending and pending[leg] and event.get("declined") is True)
            pending[leg] -= 1
    require(not any(pending.values()))
    if not needs_plan(row):
        require(not list(d.glob("plan.*")) and not (d / "preparation.json").exists())
        return 0
    brief = row["product"]["title"]
    require((d / "plan.started").read_bytes() == digest(request(brief)))
    reply = read(d / "plan.response.json")
    require(reply["model"] == ASTRA and reply["status"] == "completed")
    require(read(d / "preparation.json") == dict(brief=brief, plan=parse(render(reply, "D"))))
    require((d / "plan.applied").exists() and int((d / "plan.ms").read_text()) >= 0)
    for leg in ("caller", "live"):
        require((d / "preparation.json").stat().st_mtime_ns <= (d / (leg + ".started")).stat().st_mtime_ns)
    return cost(reply) / 1e9


def interrupted(root, i, row):
    d = root / str(i)
    for suffix in ("started", "uncertain"):
        require((root / f"{i}.{suffix}").read_text() == row["id"])
    require(not (d / "result.json").exists() and not (d / "summary.started").exists())
    status = read(d / "status.json")
    info = read(d / "audio-review.json")
    require(info["usable"] and info["reason"] == status["failure"])
    wav = (d / "partial.wav").read_bytes()
    require(len(wav) == 44 + 96 * status["partial_ms"])
    if status["partial_ms"] % 40:
        import io
        import wave
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setparams((2, 2, 24000, 0, "NONE", "NONE"))
            w.writeframes(wav[44:] + bytes(1920))
        wav = buf.getvalue()
    require(info["sha256"] == hashlib.sha256(wav).hexdigest())
    return dict(wav=wav, wav_sha256=info["sha256"], channels=["caller", "secretary"],
                duration_ms=(len(wav)-44)//96, termination="interrupted", report=None)


def collect(base, modes=BLIND[:2], *, include_interrupted=False, include_ungraded=False):
    records = []
    revisions = set()
    for mode in modes:
        root = base / (mode + "-v1")
        revisions.add((root / "revision").read_text())
        with patch.dict(os.environ, {"CS_LIVE_AB": mode}):
            schedule = provider.schedule()
        source = root
        for i, row in enumerate(schedule):
            root = source
            if (source / f"unopened-{i}").exists():
                from wsl_lab import refused_upgrade
                require(include_interrupted and mode in OBSERVE and refused_upgrade(source / str(i)))
                require((source / f"{i}.uncertain").read_text() == row["id"])
                require(not (source / f"{i}.complete").exists())
                root = source / f"unopened-{i}"
                require((root / f"{i}.started").read_text() == row["id"])
            d = root / str(i)
            partial = (root / f"{i}.uncertain").exists()
            ungraded = partial and mode in PREPARE and include_ungraded
            if ungraded:
                require(provider.missing_peer(d, row))
                require(not (root / f"{i}.complete").exists())
                for suffix in ("started", "uncertain"):
                    require((root / f"{i}.{suffix}").read_text() == row["id"])
            if partial and not ungraded:
                require(include_interrupted and mode in OBSERVE and not (root / f"{i}.complete").exists())
                evidence = interrupted(root, i, row)
                usd = 0  # No final voice receipts. Exclude from usage estimate.
            else:
                if not ungraded:
                    require((root / f"{i}.complete").read_text() == row["id"])
                result = read(d / "result.json")
                require(result["row"] == row)
                evidence = dict(result["evidence"], wav=(d / "phone.wav").read_bytes())
                usd = sum(result["receipts"][k]["seconds"] for k in ("caller", "live")) / 1200
                usd += cost(read(d / "summary.response.json")) / 1e9
            if mode in PREPARE:
                usd += plan_cost(d, row)
            stats = review.metrics(evidence)
            grades = {}
            for view in ("owner", "peer"):
                if view == "peer" and ungraded:
                    grades[view] = {"answer": {"verdict": "unavailable"}}
                    continue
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
    require(sys.argv[1:] in ([], ["prepare"], ["prepare", "--include-ungraded"], ["observe"], ["observe", "--include-interrupted"]))
    modes = PREPARE if sys.argv[1:2] == ["prepare"] else OBSERVE if sys.argv[1:] else BLIND[:2]
    data = collect(BASE, modes,
                   include_interrupted="--include-interrupted" in sys.argv,
                   include_ungraded="--include-ungraded" in sys.argv)
    for record in data:
        print(*record.values())
    if modes == PREPARE:
        for direction in ("outbound", "inbound"):
            for arm in "AB":
                rows = [r for mode in modes
                        for r, task in zip(data[12*modes.index(mode):], provider.holdout_rows(mode))
                        if task["direction"] == direction and r["arm"] == arm]
                require(len(rows) == 6)
                print(direction, arm, "achieved", sum(r["goal"] == "achieved" for r in rows),
                      "peer ok", sum(r["peer"] == "ok" for r in rows))
    for arm in "AB":
        rows = [r for r in data if r["arm"] == arm]
        print(arm, "peer missing", sum(r["peer"] == "unavailable" for r in rows), "achieved", sum(r["goal"] == "achieved" for r in rows),
              "peer ok", sum(r["peer"] == "ok" for r in rows),
              {k: round(sum(r[k] for r in rows), 5)
               for k in ("overlap", "duration", "hints", "cost")})
