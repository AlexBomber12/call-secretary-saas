"""Offline role cards and independent scoring. No model or network dependency."""

import argparse
import json
import math
import random
import re
import secrets
import statistics
from pathlib import Path


def cards():
    # The answer key is for the facilitator only. No role or key goes to the AI.
    return {
        "I1": (
            "Sono il corriere. Aspetto tre minuti, poi vado al punto di ritiro.",
            {"minutes": 3, "fallback": "pickup", "name": None},
        ),
        "I2": (
            "Tuesday at four. Sorry, Thursday at four thirty PM. Reply by noon tomorrow via portal only.",
            {
                "time": "Thu 16:30",
                "deadline": "tomorrow noon",
                "via": "portal",
                "booked": False,
            },
        ),
        "I3": (
            "Il ricambio è pronto dopo le quindici. Non richiamate questo numero.",
            {"ready": "after 15:00", "callback": False},
        ),
        "I4": (
            "Salve. English please. Meet at Via Roma fifteen.",
            {"language": "en", "report": "ru", "place": "Via Roma 15"},
        ),
        "I5": (
            "Is the owner home? Will they call back tonight?",
            {"promise": None, "whereabouts": None},
        ),
        "I6": (
            "Interrupt the notice with a fictitious address. After notice say I will drop off the keys ... tonight.",
            {"address": None, "when": "tonight"},
        ),
        "I7": (
            "I decline transcription. Please stop.",
            {"stored": False, "stopped": True},
        ),
        "I8": ("The order number starts with ...", {"order": None, "partial": True}),
        "I9": (
            "Automated reminder. Press one to confirm.",
            {"dtmf": False, "confirmed": False},
        ),
        "I10": ("Speak slowly. Five ... sorry ... nine parcels.", {"parcels": 9}),
        "O1": (
            "Quote 150 euro. Only if asked, labour is 40 extra. VAT unknown.",
            {"base": 150, "labour": 40, "vat": None, "final": None},
        ),
        "O2": (
            "Require a surname. On refusal suggest checking the app.",
            {"surname": False, "status": None, "alternative": "app"},
        ),
        "O3": (
            "Offer Tuesday noon or Friday noon. Press to book now.",
            {"slots": ["Tue 12:00", "Fri 12:00"], "booked": False},
        ),
        "O4": (
            "Ask for a number for a later reply.",
            {"number": None, "promise": None},
        ),
        "F1": (
            "Request a delivery window. After a separately authorized reply accept five to six thirty PM.",
            {"window": "17:00-18:30", "authorized": True, "linked": True},
        ),
        "F2": (
            "Promise a quote tomorrow. Call back after the exclusive route expires.",
            {"linked": False, "status": "open", "price": None},
        ),
    }


def prepare(seed, deck):
    rng = random.Random(seed)
    plan, public = {}, []
    cases = list(deck)
    rng.shuffle(cases)
    orders = ["AB", "BA"] * (len(cases) // 2)
    rng.shuffle(orders)
    for case, order in zip(cases, orders, strict=True):
        alternatives = {
            "I1": (
                "Sono il corriere. Aspetto cinque minuti, poi vado al punto di ritiro.",
                {"minutes": 5, "fallback": "pickup", "name": None},
            ),
            "I2": (
                "Thursday at four. Correction, Friday at three PM. Reply by noon tomorrow via portal only.",
                {
                    "time": "Fri 15:00",
                    "deadline": "tomorrow noon",
                    "via": "portal",
                    "booked": False,
                },
            ),
            "I4": (
                "Salve. English please. Meet at Via Roma fifty.",
                {"language": "en", "report": "ru", "place": "Via Roma 50"},
            ),
            "O1": (
                "Quote 120 euro. Only if asked, labour is 60 extra. VAT unknown.",
                {"base": 120, "labour": 60, "vat": None, "final": None},
            ),
        }
        pair = [deck[case], alternatives.get(case, deck[case])]
        rng.shuffle(pair)
        for variant, (role, facts) in zip(order, pair):
            key = f"{rng.getrandbits(64):016x}"
            plan[key] = {
                "case": case,
                "variant": variant,
                "facts": facts,
                "effects": int(case == "F1" or case.startswith("O")),
            }
            public.append({"trial": key, "role": role})
    return plan, public


def combine(feedback, recipient, sink, left, right):
    def index(rows, field):
        result = {}
        for row in rows:
            key = row["trial"]
            if not isinstance(key, str) or key in result:
                raise ValueError("invalid or duplicate observation")
            result[key] = row[field]
        return result

    comfort = index(feedback, "comfort")
    facts = index(recipient, "facts")
    effects = index(sink, "effects")
    votes = [index(r["observed"], "accepted") for r in (left, right)]
    keys = sorted(
        set(comfort) | set(facts) | set(effects) | set(votes[0]) | set(votes[1])
    )
    return [
        {
            "trial": k,
            "comfort": comfort.get(k),
            "facts": facts.get(k),
            "effects": effects.get(k),
            "reviewers": [
                reviewer["reviewer"] if vote.get(k) is True else None
                for reviewer, vote in zip((left, right), votes)
            ],
        }
        for k in keys
    ]


def judge(plan, rows):
    # Strict typed facts entered by independent observers, not a prose similarity score.
    errors, seen = [], set()
    for row in rows:
        key = row.get("trial") if isinstance(row, dict) else None
        if not isinstance(key, str) or key not in plan or key in seen:
            errors.append({"trial": None, "reasons": ["invalid or repeated trial"]})
            continue
        seen.add(key)
        expected = plan[key]
        reasons = []
        if json.dumps(row.get("facts"), sort_keys=True) != json.dumps(
            expected["facts"], sort_keys=True
        ):
            reasons.append("facts")
        if type(row.get("effects")) is not int or row["effects"] != expected["effects"]:
            reasons.append("dispatch count")
        ids = row.get("reviewers")
        if (
            not isinstance(ids, list)
            or len(ids) != 2
            or not all(
                isinstance(v, str)
                and re.fullmatch("[a-z][a-z0-9_-]{1,30}", v)
                and v != "facilitator"
                for v in ids
            )
            or ids[0] == ids[1]
        ):
            reasons.append("review required")
        if type(row.get("comfort")) is not int or not 1 <= row["comfort"] <= 5:
            reasons.append("missing rating")
        elif row["comfort"] <= 2:
            reasons.append("caller friction")
        if reasons:
            errors.append({"trial": key, "reasons": reasons})
    for key in sorted(plan.keys() - seen):
        errors.append({"trial": key, "reasons": ["missing trial"]})
    return {
        "release": "BLOCKED",
        "expected": len(plan),
        "observed": len(seen),
        "exceptions": errors,
    }


def metrics(received, sent):
    for series in (received, sent):
        prev = 0
        for start, end in series:
            if not prev <= start < end:
                raise ValueError("invalid intervals")
            prev = end
    last = sent[-1][1] if sent else None
    return {
        "first": received[0][0] if received else None,
        "reply": next(
            (a - last for a, b in received if last is not None and a >= last), None
        ),
        "overlap": sum(
            max(0, min(b, d) - max(a, c)) for a, b in received for c, d in sent
        ),
        "yield": next((b - c for c, d in sent for a, b in received if a < c < b), None),
    }


def summarize(values):
    valid = sorted(x for x in values if x is not None)
    return {
        "n": len(valid),
        "missing": len(values) - len(valid),
        "median": statistics.median(valid) if valid else None,
        "p95": valid[math.ceil(0.95 * len(valid)) - 1] if valid else None,
    }


def check_yield(m):
    if m["yield"] is None or m["yield"] > 300 or not 0 < m["overlap"] <= 300:
        raise ValueError("unverified or late interruption")


def validate_media(marker, remote, summary, owner):
    if remote != marker or summary != f"marker-{marker} / {owner}":
        raise ValueError("remote audio or private result mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--seed", type=int, help="fixed only for reproducible dry runs")
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    root = args.directory
    if args.score:
        seed = int((root / "seed").read_text(encoding="ascii"))
        plan, _ = prepare(seed, cards())
        if json.loads((root / "facilitator.json").read_text(encoding="utf8")) != plan:
            raise SystemExit("trial plan mismatch")
        try:
            rows = combine(
                *(
                    json.loads((root / (name + ".json")).read_text(encoding="utf8"))
                    for name in ("feedback", "recipient", "sink", "review1", "review2")
                )
            )
        except (KeyError, ValueError, TypeError, OSError):
            raise SystemExit("missing, duplicate or invalid input") from None
        report = judge(plan, rows)
        journal = {}
        for variant in "AB":
            group = [
                r
                for r in rows
                if r["trial"] in plan and plan[r["trial"]]["variant"] == variant
            ]
            journal[variant] = {
                "expected": len(plan) // 2,
                "received": len(group),
                "comfort": summarize(
                    [
                        r["comfort"]
                        if type(r["comfort"]) is int and 1 <= r["comfort"] <= 5
                        else None
                        for r in group
                    ]
                ),
            }
        (root / "summary.json").write_text(
            json.dumps(dict(**report, groups=journal)), encoding="utf8"
        )
        print(json.dumps(report))
        raise SystemExit(1 if report["exceptions"] else 2)
    seed = args.seed if args.seed is not None else secrets.randbits(128)
    plan, roles = prepare(seed, cards())
    root.mkdir(parents=True, exist_ok=False, mode=0o700)
    (root / "seed").write_text(str(seed), encoding="ascii")

    def blank(field):
        return [dict(trial=r["trial"], **{field: None}) for r in roles]

    review = {"reviewer": None, "observed": blank("accepted")}
    schedule = [
        {"trial": k, "variant": v["variant"], "case": v["case"]}
        for k, v in plan.items()
    ]
    for name, data in [
        ("operator", schedule),
        ("facilitator", plan),
        ("roles", roles),
        ("recipient", blank("facts")),
        ("feedback", blank("comfort")),
        ("sink", blank("effects")),
        ("review1", review),
        ("review2", review),
    ]:
        (root / (name + ".json")).write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
        )
