"""One pass over 59 synthetic calls. Never forward prior reports or transcripts."""
import base64
import hashlib
import io
import json
import os
import re
import sys
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from report_matrix import ASTRA, BASE, cost, digest, require, save, transport, variant
from report_replay import SOURCES, cases

TURNS = "b4ddc26510c5aad92a1825965b46500f3a1b8285"
MATRIX = "2587c44110b50a2f5383650672e962eebef9adf7"
ROOT = BASE / "audio-reports-v1"
HOLD = 200_000_000  # nanodollars, including the output cap


def read(path):
    return json.loads(path.read_bytes())


def request(context, raw, policy):
    facts = {k: context[k] for k in ("question", "started_utc", "outcome")}
    facts.update(report_language="ru", channels=["other_party", "AI secretary"])
    body = variant("D", "")
    body["instructions"] = policy
    body["input"] = [{"role": "user", "content": [
        {"type": "input_audio", "audio_url": "data:audio/wav;base64," +
         base64.b64encode(raw).decode()},
        {"type": "input_text", "text": json.dumps(facts, ensure_ascii=False)},
    ]}]
    require(len(body["input"][0]["content"][1]["text"].encode()) <= 4096)
    return body


def source(folder):
    path = folder / "phone.wav"
    if path.exists():
        expected = read(folder / "result.json")["evidence"]["wav_sha256"]
    else:
        path = folder / "partial.wav"
        review = read(folder / "audio-review.json")
        require(review["reason"] == "report_language" and review["usable"])
        expected = review["sha256"]
    require(not path.is_symlink() and path.stat().st_size <= 120 * 96000 + 44)
    raw = path.read_bytes()
    with wave.open(io.BytesIO(raw)) as src:
        require(src.getparams()[:3] == (2, 2, 24000))
        if path.name == "partial.wav":
            n = src.getnframes()
            require(n == review["source_ms"] * 24 and n % 480 == 0)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setparams((2, 2, 24000, 0, "NONE", "NONE"))
                w.writeframes(src.readframes(n) + (bytes(1920) if n % 960 else b""))
            raw = buf.getvalue()
    require(hashlib.sha256(raw).hexdigest() == expected)
    return raw


def jobs():
    matrix = BASE / "report-matrix-v1"
    require((matrix / "revision").read_text() == MATRIX)
    require((BASE / "turns-v1/revision").read_text() == TURNS)
    names = [name for name, _ in cases()] + [f"turns-v1-{i}" for i in range(12)]
    require(len(set(names)) == len(names) == 59)
    for name in names:
        group, index = name.rsplit("-", 1)
        p = BASE / group / index
        context = read(p / "summary.input.json")
        require(context.get("report_language", "ru") == "ru")
        if group in SOURCES:
            old = read(matrix / (name + "-D.json"))
            payload = json.dumps(dict(context, report_language="ru"), ensure_ascii=False,
                                 sort_keys=True, separators=(",", ":"))
            require((matrix / (name + "-D.started")).read_bytes() == digest(variant("D", payload)))
        else:
            old = read(p / "summary.response.json")
        require(old["model"] == ASTRA and old["status"] == "completed"
                and old["reasoning"]["effort"] == "low" and old["max_output_tokens"] == 1200)
        yield name, p, old, context


def once(root, name, body, send):
    save(root / (name + ".started"), digest(body))
    try:
        answer = send(body)
        save(root / (name + ".json"), json.dumps(answer).encode())
        require(answer["model"] == ASTRA and answer["status"] == "completed")
        charge = cost(answer)
    except Exception as exc:
        save(root / (name + ".error"), type(exc).__name__.encode())
        return HOLD
    require(charge <= HOLD)
    return charge


def metrics():
    from report_matrix import render
    require(not sys.stdout.isatty())
    for name, folder, old, context in jobs():
        raw = source(folder)
        mark = ROOT / (name + ".started")
        require(mark.read_bytes() == digest(request(context, raw, old["instructions"])))
        path = ROOT / (name + ".json")
        for arm, result in (("text", old), ("audio", read(path) if path.exists() else {})):
            ok = result.get("status") == "completed" and result.get("model") == ASTRA
            text = render(result, "D") if ok else ""
            print(json.dumps(dict(case=name, arm=arm, text=text, chars=len(text),
                                  duration_ms=(len(raw)-44)//96,
                                  fallback=not (folder / "phone.wav").exists(),
                                  cost=cost(result) if result else None,
                                  usage=result.get("usage"))))


def main():
    if sys.argv[1:] == ["metrics"]:
        return metrics()
    mode, sha = sys.argv[1:]
    require(os.getenv("WSL_DISTRO_NAME") == "CSFamilyLab" and os.getuid() == 0)
    require(re.fullmatch("[a-f0-9]{40}", sha))
    plan = list(jobs())
    def build(job):
        _, p, old, context = job
        return request(context, source(p), old["instructions"])
    for job in plan:
        build(job)
    print("Validated pairs", len(plan), flush=True)
    if mode == "inspect":
        return
    require(mode == "approved-audio-5")
    key = sys.stdin.buffer.readline(520).strip()
    require(re.fullmatch(rb"sk-[A-Za-z0-9_-]{16,512}", key))
    os.umask(0o077)
    ROOT.mkdir()
    save(ROOT / "revision", sha.encode())
    save(ROOT / "reserved.json", b'{"usd":5,"requests":59}')
    spent = 0
    with ThreadPoolExecutor(4) as pool:
        for i in range(0, len(plan), 4):
            batch = plan[i:i+4]
            require(spent + len(batch) * HOLD <= 5_000_000_000)
            pending = [pool.submit(once, ROOT, job[0], build(job),
                                   lambda body: transport._responses(key.decode(), body))
                       for job in batch]
            spent += sum(f.result() for f in pending)
            print(i + len(batch), "USD charged or held", spent/1e9, flush=True)
            require(len(list(ROOT.glob("*.error"))) < 3)


if __name__ == "__main__":
    main()
