"""Single-use text-only replay over the synthetic WSL archives."""

import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "studio")]
from product_broker import require, save
from product_provider import summary_request
import transport

BASE = Path("/var/lib/cs-wsl-lab")
SOURCES = {
    "initiative-v1": "66d2858475f04c0e6a4f1832e606a5b9f5abeb80",
    "goals-v1": "3268f3c14d5789adab850f391a76b9284834cc6e",
    "sufficiency-v1": "d21ecea4d82c620d9807023822c790b94179da59",
    "native-v1": "dc27d189f376b9bee5f7a5abc889c46f7b328682",
}
RULES = json.loads((HERE.parent / "src/report.json").read_bytes())


def request(context):
    require(
        set(context)
        <= {"question", "report_language", "speech", "started_utc", "outcome"}
    )
    require(
        context.get("report_language", "ru") == "ru"
        and context["outcome"] == "complete"
    )
    require(
        context["speech"]
        and all(
            set(t) in ({"other_party"}, {"assistant_before", "other_party"})
            and all(type(s) is str for s in t.values())
            for t in context["speech"]
        )
    )
    target, cue = RULES["targets"]["ru"]
    body = dict(
        model="gpt-6-luna",
        reasoning={"effort": "none"},
        store=False,
        max_output_tokens=400,
        instructions=RULES["archive_policy_v1"].format(lang="ru", target=target, cue=cue),
        input=json.dumps(
            dict(context, report_language="ru", write_in=cue),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ),
    )
    summary_request(body)
    require(len(body["input"].encode()) <= 8192)
    return body


def cases():
    for name, rev in SOURCES.items():
        archive = BASE / name
        require((archive / "revision").read_text() == rev)
        for i in range(12):
            if name == "native-v1" and i == 6:
                continue
            p = archive / str(i) / "summary.input.json"
            require(not p.is_symlink() and p.stat().st_size <= 8192)
            yield name + "-" + str(i), request(json.loads(p.read_bytes()))


def digest(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest().encode()


def result(root, name, body):
    path = root / (name + ".json")
    if not path.exists():
        return None
    require(re.fullmatch("[a-f0-9]{40}", (root / "revision").read_text()))
    mark = root / (name + ".started")
    require(mark.is_file() and mark.read_bytes() == digest(body))
    require(not (root / (name + ".error")).exists())
    answer = json.loads(path.read_bytes())
    require(answer["status"] == "completed" and answer["model"] == "gpt-6-luna")
    return answer


def main():
    mode, sha = sys.argv[1:]
    require(os.getenv("WSL_DISTRO_NAME") == "CSFamilyLab" and os.getuid() == 0)
    require(
        mode in ("inspect", "approved-report-1") and re.fullmatch("[a-f0-9]{40}", sha)
    )
    jobs = list(cases())
    require(len(jobs) == 47)
    print("Synthetic text cases", len(jobs), flush=True)
    if mode == "inspect":
        return
    key = sys.stdin.buffer.readline(520).strip()
    require(re.fullmatch(rb"sk-[A-Za-z0-9_-]{16,512}", key))
    os.umask(0o077)
    root = BASE / "report-replay-v1"
    root.mkdir()
    save(root / "revision", sha.encode())
    save(root / "reserved.json", b'{"usd":1,"requests":47}')

    def once(job):
        name, body = job
        save(root / (name + ".started"), digest(body))
        try:
            result = transport._responses(key.decode(), body, timeout=18)
            require(
                result["model"] == body["model"] and result["status"] == "completed"
            )
            save(root / (name + ".json"), json.dumps(result).encode())
            return 1
        except Exception as exc:
            save(root / (name + ".error"), type(exc).__name__.encode())
            return 0

    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        print("Completed", sum(pool.map(once, jobs)), flush=True)


if __name__ == "__main__":
    main()
