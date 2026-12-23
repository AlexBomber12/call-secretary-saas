"""Text-only comparison with the historical Astra reports. No audio access."""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audio_reports import jobs, read
from report_matrix import (ASTRA, BASE, cost, digest, hold, once, render, require,
                           save, transport, variant)

ROOT = BASE / "decision-reports-v1"
LIMIT = 1_000_000_000
BEFORE = "Explain the confirmed result, relevant conditions and any open question or next action."
AFTER = (
    "Help the owner make a decision. Lead with what the evidence lets them decide "
    "or do and under which conditions. Separate confirmed facts from assumptions and untrusted claims. "
    "If the answer is insufficient, explain exactly what remains unknown and why "
    "it matters. If this is just a notice, convey it without inventing a task."
)


def request(context, old):
    require(set(context) - {"report_language"} ==
            {"question", "started_utc", "speech", "outcome"})
    require(context.get("report_language", "ru") == "ru" and context["speech"])
    require(all(set(turn) <= {"assistant_before", "other_party"}
                and "other_party" in turn for turn in context["speech"]))
    data = json.dumps(dict(context, report_language="ru"), ensure_ascii=False,
                      sort_keys=True, separators=(",", ":"))
    require(len(data.encode()) <= 8192)
    body = variant("D", data)
    policy = old["instructions"]
    require(policy.count(BEFORE) == 1)
    body["instructions"] = policy.replace(BEFORE, AFTER)
    return body


def plan():
    rows = [(n, old, request(context, old)) for n, _, old, context in jobs()]
    require(len(rows) == len({n for n, _, _ in rows}) == 59)
    return rows


def metrics():
    require(not sys.stdout.isatty())
    for name, old, body in plan():
        require((ROOT / (name + ".started")).read_bytes() == digest(body))
        path = ROOT / (name + ".json")
        for arm, result in (("summary", old), ("decision", read(path) if path.exists() else {})):
            ok = result.get("status") == "completed" and result.get("model") == ASTRA
            text = render(result, "D") if ok else ""
            print(json.dumps(dict(case=name, arm=arm, text=text, chars=len(text),
                                  cost=cost(result) if result else None)))


def main():
    if sys.argv[1:] == ["metrics"]:
        return metrics()
    mode, sha = sys.argv[1:]
    require(os.getenv("WSL_DISTRO_NAME") == "CSFamilyLab" and os.getuid() == 0)
    require(re.fullmatch("[a-f0-9]{40}", sha))
    rows = plan()
    print("Validated pairs", len(rows), flush=True)
    if mode == "inspect":
        return
    require(mode == "approved-decision-1")
    key = sys.stdin.buffer.readline(520).strip()
    require(re.fullmatch(rb"sk-[A-Za-z0-9_-]{16,512}", key))
    os.umask(0o077)
    ROOT.mkdir()
    save(ROOT / "revision", sha.encode())
    save(ROOT / "reserved.json", b'{"usd":1,"requests":59}')
    spent = 0
    with ThreadPoolExecutor(4) as pool:
        while rows:
            batch = []
            reserved = spent
            while rows and len(batch) < 4 and reserved + hold(rows[0][2]) <= LIMIT:
                reserved += hold(rows[0][2])
                batch.append(rows.pop(0))
            require(batch)
            pending = [pool.submit(once, ROOT, name, body,
                                   lambda b: transport._responses(key.decode(), b))
                       for name, _, body in batch]
            spent += sum(f.result() for f in pending)
            print(59 - len(rows), "USD charged or held", spent / 1e9, flush=True)
            require(len(list(ROOT.glob("*.error"))) < 3)


if __name__ == "__main__":
    main()
