"""Single-use WSL replay. No media, review, report, or historical role reaches Luna."""

import concurrent.futures
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "studio")]
from product_broker import require, save
from sufficiency import Window, assess
import re

BASE = Path("/var/lib/cs-wsl-lab")
SOURCE = "3268f3c14d5789adab850f391a76b9284834cc6e"


def snapshots(p):
    data = json.loads((p / "result.json").read_bytes())
    row = data["row"]
    require(row["experiment"] == "goals-v1" and row["profile"] == "gpt-live-1.2")
    window = Window(row["product"].get("title"))
    for line in (p / "partial.jsonl").read_bytes().splitlines():
        e = json.loads(line)
        if e["leg"] != "live":
            continue
        snap = window.add(e["event"], e["text"], e["ms"])
        if snap:
            yield window.count, e["ms"], snap


def main():
    require(os.getenv("WSL_DISTRO_NAME") == "CSFamilyLab" and os.getuid() == 0)
    mode, sha = sys.argv[1:]
    require(
        mode in ("inspect", "approved-text-2") and re.fullmatch("[a-f0-9]{40}", sha)
    )
    source = BASE / "goals-v1"
    require((source / "revision").read_text() == SOURCE)
    jobs = [
        (i, n, ms, snap)
        for i in range(12)
        for n, ms, snap in snapshots(source / str(i))
    ]
    require(0 < len(jobs) <= 72 and len({j[0] for j in jobs}) == 12)
    print("Snapshots", len(jobs), flush=True)
    if mode == "inspect":
        return
    key = sys.stdin.buffer.readline(520).strip()
    require(re.fullmatch(rb"sk-[A-Za-z0-9_-]{16,512}", key))
    os.umask(0o077)
    root = BASE / "sufficiency-replay-v1"
    root.mkdir()
    save(root / "revision", sha.encode())
    save(root / "reserved.json", b'{"text_usd":2,"replay_max":72,"live_max":36}')
    for i in range(12):
        (root / str(i)).mkdir()

    def one(job):
        i, n, ms, snap = job
        result = assess(key.decode(), root / str(i), n, snap)
        return dict(i=i, n=n, at=ms, **result)

    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        results = list(pool.map(one, jobs))
    save(root / "result.json", json.dumps(results).encode())


if __name__ == "__main__":
    main()
