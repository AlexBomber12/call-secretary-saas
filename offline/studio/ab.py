"""Offline matched A/B protocol. No provider entry point or ledger mutations."""

import hashlib
import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import profiles
import review
import studio
import workshops
from studio import check

B = (
    "Think about what the person will do next. If one route fails, check whether another could meet the real need. "
    "When a missing detail could change their decision or prevent action, ask a short specific question. "
    "Check claims against the known constraints and clarify contradictions. Use private context to guide questions without revealing it. "
    "Once the answer is sufficient, finish promptly."
)
SEED = 731041


@dataclass(frozen=True)
class Trial:
    token: str
    case: str
    lang: str
    arm: str


def schedule():
    # Version assessment IDs independently of the balanced order.
    digest = hashlib.sha256(B.encode())
    for module in (studio, profiles, workshops, review, sys.modules[__name__]):
        digest.update(Path(module.__file__).read_bytes().replace(b"\r\n", b"\n"))
    rng = random.Random(SEED)
    jobs = list(profiles.JOBS)
    rng.shuffle(jobs)
    # Balance which arm goes first separately for each speaking style and direction.
    first = {}
    for direction in ("inbound", "outbound"):
        for style in profiles.STYLES:
            group = [
                name
                for name, lang in jobs
                if name.endswith("_" + style)
                and profiles.CASES[name.rsplit("_", 1)[0]][1] == direction
            ]
            check(len(group) == 6)
            first.update(
                {case: "AB" if i < 3 else "BA" for i, case in enumerate(group)}
            )
    return tuple(
        Trial(
            hashlib.sha256(
                digest.digest() + f"{SEED}/{name}/{lang}/{arm}".encode()
            ).hexdigest()[:32],
            name,
            lang,
            arm,
        )
        for name, lang in jobs
        for arm in first[name]
    )


def sessions(trial):
    """Build wire envelopes only. The archived task and both judge prompts stay identical."""
    check(trial in schedule())
    trace = studio.Trace("0" * 40, trial.case, trial.lang, workshops.MODELS)
    peer, secretary = (studio.start(trace, i) for i in range(2))
    if trial.arm == "B":
        item = json.loads(secretary)
        item["session"]["instructions"] += " " + B
        secretary = json.dumps(item)
    return peer, secretary


def sheet():
    return [
        {"token": t.token, "actionable": None, "critical": None, "role_ok": None}
        for t in sorted(schedule(), key=lambda t: t.token)
    ]


def score(records):
    check(type(records) is list)
    trials = schedule()
    tokens = {t.token for t in trials}
    results = {}
    for item in records:
        check(
            isinstance(item, dict)
            and set(item) == {"token", "actionable", "critical", "role_ok"}
        )
        token = item["token"]
        check(type(token) is str and token in tokens and token not in results)
        check(all(type(item[k]) is bool for k in ("actionable", "critical", "role_ok")))
        results[token] = item
    counts = {"A": 0, "B": 0, "tie": 0, "invalid": 0, "missing": 0}
    for x, y in zip(trials[::2], trials[1::2], strict=True):
        if x.token not in results or y.token not in results:
            counts["missing"] += 1
            continue
        a, b = sorted([x, y], key=lambda t: t.arm)
        left, right = results[a.token], results[b.token]
        if not (left["role_ok"] and right["role_ok"]):
            counts["invalid"] += 1
            continue

        def rank(r):
            return 0 if r["critical"] else 1 + int(r["actionable"])

        delta = rank(right) - rank(left)
        counts["tie" if delta == 0 else "B" if delta > 0 else "A"] += 1
    return counts


def preview():
    trials = schedule()
    with profiles.catalogue():
        messages = [sessions(t) for t in trials]
    check(len(messages) == 72 and len({t.token for t in trials}) == 72)
    check(
        all(
            a[0] == b[0] and a[1] != b[1]
            for a, b in zip(messages[::2], messages[1::2], strict=True)
        )
    )
    return {
        "pairs": 36,
        "sessions": len(messages) * 2,
        "review_requests_planned": 144,
        "requests_sent": 0,
        "languages": sorted({t.lang for t in trials}),
        "seed": SEED,
        "sha256": hashlib.sha256(json.dumps(messages).encode()).hexdigest(),
    }


if __name__ == "__main__":
    if sys.argv[1:] == ["preview"]:
        print(json.dumps(preview()))
    elif sys.argv[1:] == ["sheet"]:
        print(json.dumps(sheet(), indent=2))
    elif sys.argv[1:] == ["score"]:
        print(json.dumps(score(json.load(sys.stdin))))
    else:
        sys.exit("Use preview, sheet or score. No paid mode.")
