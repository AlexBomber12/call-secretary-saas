"""Fixed command broker. Only the isolated engine imports a lab revision."""

import base64
import fcntl
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from http.client import HTTPSConnection
from pathlib import Path

CODE = Path("/var/lib/cs-studio-code")
STATE = Path("/var/lib/cs-studio")
BASE = Path("/var/lib/cs-studio-code")
FILES = ("studio.py", "test_studio.py", "exam.py", "test_exam.py")
ROOT = "AlexBomber12/call-secretary-saas"
REV = r"[a-f0-9]{40}"
KEY = r"[a-f0-9]{32}"
LIMIT = 24 * 1024 * 1024


def require(test):
    if not test:
        raise ValueError("invalid request")


def parse(line):
    require(
        re.fullmatch(
            rf"status|list|exam|demo (it|ru)|(show|audio|export|inspect) {KEY}|update {REV}|rollback {REV} {REV}",
            line,
        )
    )
    return line.split()


def fingerprint(parts):
    h = hashlib.sha256()
    for part in parts:
        h.update(len(part).to_bytes(8, "big") + part)
    return h.hexdigest()


def https(url):
    host, path = url.split("/", 1)
    require(host in {"api.github.com", "raw.githubusercontent.com"})
    conn = HTTPSConnection(host, timeout=12)
    try:
        conn.request("GET", "/" + path, headers={"User-Agent": "cs-studio-release"})
        res = conn.getresponse()
        require(res.status == 200)
        data = res.read(262145)
        require(0 < len(data) <= 262144)
        return data
    finally:
        conn.close()


def download(revision, get=https):
    require(re.fullmatch(REV, revision))
    ref = get(f"api.github.com/repos/{ROOT}/git/ref/heads/feature/spark-voice-lab")
    require(json.loads(ref)["object"]["sha"] == revision)
    parts = [
        get(f"raw.githubusercontent.com/{ROOT}/{revision}/offline/studio/{file}")
        for file in FILES
    ]
    require(all(b"\0" not in p and 0 < len(p) <= 262144 for p in parts))
    return parts


def fetch(rev):
    parts = download(rev)
    folder = BASE / rev
    digest = fingerprint(parts)
    if not folder.exists():
        require(len(list(BASE.glob("?" * 40))) < 32)
        stage = Path(tempfile.mkdtemp(dir=BASE))
        try:
            for file, data in zip(FILES, parts, strict=True):
                (stage / file).write_bytes(data)
                (stage / file).chmod(0o644)
            stage.chmod(0o755)
            stage.rename(folder)
        finally:
            if stage.exists():
                shutil.rmtree(stage)
    require(fingerprint([(folder / file).read_bytes() for file in FILES]) == digest)
    return digest


def active():
    config = STATE / "active.json"
    if not config.exists():
        return None, None
    current, old = json.loads(config.read_text())
    require(re.fullmatch(REV, current) and (old is None or re.fullmatch(REV, old)))
    return current, old


def test(rev):
    return call("worker", "test " + rev) is True


def worker(req):
    require(re.fullmatch(rf"(test {REV}|exam {REV}|demo {REV} (ru|it))", req))
    action, rev, *args = req.split()
    folder = Path("/code") / rev
    if action == "exam":
        sys.path.insert(0, str(folder))
        import exam

        return exam.preflight("/fixtures")
    if action == "demo":
        sys.path.insert(0, str(folder))
        import studio

        t = studio.demo("/fixtures", rev, args[0])
        return {"pcm": base64.b64encode(t.pcm).decode("ascii"), "captions": t.captions}

    script = """import sys,unittest
sys.path.insert(0,sys.argv[1])
suite=unittest.defaultTestLoader.loadTestsFromNames(["test_studio","test_exam"])
result=unittest.TextTestRunner().run(suite)
sys.exit(0 if result.wasSuccessful() and result.testsRun>=12 else 1)
"""
    p = subprocess.run(
        ["/usr/bin/python3", "-IB", "-c", script, str(folder)],
        check=False,
        timeout=20,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return p.returncode == 0


def activate(rev, probe=test):
    require(re.fullmatch(REV, rev) and (CODE / rev).is_dir() and probe(rev))
    current, _ = active()
    if current != rev:
        tmp = STATE / "active.next"
        tmp.write_text(json.dumps([rev, current]))
        tmp.replace(STATE / "active.json")
    return rev


def rollback(current, previous, probe=test):
    require(active() == (current, previous))
    return activate(previous, probe)


def engine(args):
    op, *rest = args
    if op == "activate":
        return activate(*rest)
    if op == "rollback":
        return rollback(*rest)
    current, old = active()
    require(current)
    sys.path.insert(0, str(Path(__file__).parent))
    import studio

    db = STATE / "synthetic.sqlite"
    now = int(time.time())
    if op == "exam":
        return call("worker", f"exam {current}")
    if op == "demo":
        reply = call("worker", f"demo {current} {rest[0]}")
        trace = studio.Trace(current, "courier", rest[0], ["fixture", "fixture"])
        frames = base64.b64decode(reply["pcm"], validate=True)
        require(0 < len(frames) <= 96000 * 40 and len(frames) % 3840 == 0)
        trace.pcm.extend(frames)
        for item in reply["captions"]:
            trace.caption(item["side"], item["text"], item["start_ms"], item["end_ms"])
        require({item["side"] for item in trace.captions} == {0, 1})
        return studio.save(db, trace, now)
    if op in ("list", "status", "expire"):
        items = studio.listing(db, now)
        if op == "list":
            return items
        return {
            "active": current,
            "previous": old,
            "latest": items[0]["id"] if items else None,
            "paid": False,
        }
    if op == "inspect":
        import review

        return review.plan(studio.get(db, rest[0], now))
    require(op in ("show", "audio"))
    data = studio.get(db, rest[0], now)
    wav = data.pop("wav")
    return base64.b64encode(wav).decode("ascii") if op == "audio" else data


def serve(mode):
    if mode == "worker":
        req = sys.stdin.buffer.readline(100)
        require(req.endswith(b"\n"))
        print(json.dumps(worker(req[:-1].decode("ascii"))))
        return
    base = BASE if mode == "fetch" else STATE
    with (base / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if mode == "expire":
            if active()[0]:
                engine(["expire"])
            return
        line = sys.stdin.buffer.readline(180)
        require(line.endswith(b"\n"))
        req = line[:-1].decode("ascii")
        if mode == "fetch":
            digest = fetch(req)
            value = call("promote", f"activate {req} {digest}")
        else:
            if mode == "promote":
                require(re.fullmatch(rf"activate {REV} [0-9a-f]{{64}}", req))
                _, rev, digest = req.split()
                require(
                    fingerprint([(CODE / rev / file).read_bytes() for file in FILES])
                    == digest
                )
                value = engine(["activate", rev])
            else:
                value = engine(parse(req))
        payload = json.dumps(value, ensure_ascii=True).encode("ascii")
        require(len(payload) <= LIMIT)
        sys.stdout.buffer.write(payload + b"\n")


def call(mode, line):
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(65)
        conn.connect(f"/run/cs-studio-{mode}.sock")
        conn.sendall(line.encode("ascii") + b"\n")
        data = conn.makefile("rb").readline(LIMIT + 2)
        require(1 < len(data) <= LIMIT + 1 and data.endswith(b"\n"))
        return json.loads(data)


def cli(line):
    op, *rest = parse(line)
    if op == "update":
        rev = rest[0]
        require(call("fetch", rev) == rev)
        return rev
    if op == "export":
        key = rest[0]
        meta = call("engine", "show " + key)
        audio = base64.b64decode(call("engine", "audio " + key), validate=True)
        require(hashlib.sha256(audio).hexdigest() == meta["wav_sha256"])
        target = Path.cwd() / key
        target.mkdir(mode=0o700)
        (target / "dialogue.wav").write_bytes(audio)
        (target / "dialogue.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2)
        )
        return key
    require(op != "audio")
    return call("engine", line)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        if sys.argv[1:2] == ["cli"]:
            print(json.dumps(cli(" ".join(sys.argv[2:])), ensure_ascii=False))
        elif sys.argv[1:] in (
            ["engine"],
            ["fetch"],
            ["expire"],
            ["promote"],
            ["worker"],
        ):
            require(os.getuid() != 0)
            serve(sys.argv[1])
        else:
            raise ValueError
    except Exception:  # noqa: BLE001 - never include evidence in logs
        sys.exit("studio request failed")
