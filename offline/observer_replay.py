"""Same transcript prefixes, no future turns or grading information in requests."""
import json
import os
from pathlib import Path
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sufficiency as s
from report_matrix import BASE, hold, once, require, save, transport
from evidence_replay import report

ROOT = BASE / "observer-v2"
PIN = "1f87dee516640795124446cd23b9512e402119ad"
LIMIT = 5_000_000_000
# Pre-run small diagnostic subset. n=no action, r=route, p=reply, -=ambiguous.
# Only score matched prefixes, not earlier original triggers.
LABELS = ("r--", "----", "n-p-", "np--", "--r-", "----", "nnn", "nn",
          "----", "n--", "np--", "np--", "r", "-rnn", "----", "----",
          "---", "----", "nnnn", "nnnn", "---", "nr--", "np--", "n-p-")


def pairs(brief, events):
    for earlier in (True, False):
        window = s.Window(brief, evidence=not earlier)
        last = 0
        for event in events:
            if event["leg"] != "live" or event["event"] not in (s.IN, s.OUT):
                continue
            ms = event["ms"]
            require(last <= ms <= 120000 and isinstance(event["text"], str))
            last = ms
            snap = window.add(event["event"], event["text"], ms)
            if not snap:
                continue
            n = window.count
            if earlier:
                yield "original", n, s.request(n, snap, legacy=True)
            else:
                for model in (s.LUNA, s.TERRA, s.ASTRA):
                    for legacy in (True, False):
                        arm = model.split("-")[-1] + ("Old" if legacy else "New")
                        yield arm, n, s.request(n, snap, legacy=legacy, model=model)
            if n == 4:
                break


def jobs():
    for j in range(24):
        root = BASE / f"blind{1+j//12}-v1"
        require((root / "revision").read_text() == PIN)
        d = root / str(j % 12)
        require((root / f"{d.name}.complete").read_text() ==
                json.loads((d / "result.json").read_bytes())["row"]["id"])
        context = json.loads((d / "summary.input.json").read_bytes())
        report(context)
        events = [json.loads(x) for x in (d / "partial.jsonl").read_bytes().splitlines()]
        for arm, n, body in pairs(context["question"], events):
            yield f"{j}-{n}-{arm}", body


def run(key, job):
    name, body = job

    def send(data):
        start = time.monotonic()
        answer = transport._responses(key.decode(), data, timeout=15)
        save(ROOT / (name + ".ms"), str(round(1000*(time.monotonic()-start))).encode())
        return answer

    return once(ROOT, name, body, send)


def main():
    mode, sha = sys.argv[1:]
    require(os.getenv("WSL_DISTRO_NAME") == "CSFamilyLab" and os.getuid() == 0)
    require(re.fullmatch("[a-f0-9]{40}", sha))
    tasks = list(jobs())
    require(len({name for name, _ in tasks}) == len(tasks) <= 24*4*7)
    print("Requests", len(tasks), "maximum USD", sum(hold(b) for _, b in tasks)/1e9, flush=True)
    if mode == "inspect":
        return
    require(mode == "approved-observers-5")
    key = sys.stdin.buffer.readline(520).strip()
    require(re.fullmatch(rb"sk-[A-Za-z0-9_-]{16,512}", key))
    os.umask(0o077)
    ROOT.mkdir()
    save(ROOT / "revision", sha.encode())
    spent = 0
    with ThreadPoolExecutor(4) as pool:
        while tasks:
            batch = tasks[:4]
            require(spent + sum(hold(b) for _, b in batch) <= LIMIT)
            spent += sum(pool.map(lambda job: run(key, job), batch))
            del tasks[:4]
            require(len(list(ROOT.glob("*.error"))) < 4)
            if len(tasks) % 40 < 4:
                print("Remaining", len(tasks), "charged or held USD", spent/1e9, flush=True)


if __name__ == "__main__":
    main()
