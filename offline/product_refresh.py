"""Owner-pinned supervisor. Downloaded files are only Docker build inputs."""

import fcntl
import io
import json
import os
import pwd
import re
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
from http.client import HTTPSConnection
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from product_access import BASE, share, publish
from product_broker import CONFIRM, COUNT, require, reservation, save
from product_provider import ROOT, schedule
from product_owner import once, rehearse

VIEW = Path("/run/cs-product-refresh")
REPO = "AlexBomber12/call-secretary-saas"
FIXED = ("Dockerfile", ".dockerignore", "compose.yaml")
ALLOWED = re.compile(
    r"(?:src/[\w./-]+\.rs|src/[\w./-]+\.txt|src/(?:report|native|context|sufficiency)\.json|src/fallback/[\w-]+\.sln|checks/[\w-]+\.py|gateway/[\w.-]+|migrations/[\w.-]+\.sql|offline/(?:peer|smtp_peer|registrar|product_link|product_broker|sufficiency)\.py|offline/(?:roles|checkpoint)\.sh|offline/(?:seed|checkpoint)\.sql|Cargo.toml|Cargo.lock|rust-toolchain.toml|openapi.json)",
    re.ASCII,
)


def unpack(blob, sha, dest):
    prefix = "call-secretary-saas-" + sha + "/"
    total = 0
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as t:
        for i, item in enumerate(t):
            require(i < 2000 and 0 <= item.size <= 16000000)
            total += item.size
            require(total <= 32000000)
            if item.isdir():
                continue
            require(item.isfile() and item.name.startswith(prefix))
            name = item.name[len(prefix) :]
            require(not set(name.split("/")) & {"", ".", ".."})
            if not ALLOWED.fullmatch(name):
                continue
            file = dest / name
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("xb") as out:
                out.write(t.extractfile(item).read())
                # Docker COPY preserves modes. Public sources must be readable by
                # postgres inside the image. Keep the staging directory private.
                os.fchmod(out.fileno(), 0o644)


def verify(sha, run):
    require(re.fullmatch("[a-f0-9]{40}", sha))
    require(
        run["head_sha"] == sha
        and run["head_branch"] == "main"
        and run["event"] == "push"
        and run["path"] == ".github/workflows/check.yml"
        and run["status"] == "completed"
        and run["conclusion"] == "success"
    )


def get(host, path, limit=1048576):
    conn = HTTPSConnection(host, timeout=40)
    try:
        conn.request("GET", path, headers={"User-Agent": "cs-product-refresh"})
        resp = conn.getresponse()
        require(resp.status == 200)
        data = resp.read(limit + 1)
        require(len(data) <= limit)
        return data
    finally:
        conn.close()


def head():
    return json.loads(get("api.github.com", f"/repos/{REPO}/git/ref/heads/main"))[
        "object"
    ]["sha"]


def download(sha, dest):
    require(re.fullmatch("[a-f0-9]{40}", sha) and sha == head())
    runs = json.loads(
        get(
            "api.github.com",
            f"/repos/{REPO}/actions/workflows/check.yml/runs?head_sha={sha}&event=push&branch=main&per_page=1",
        )
    )
    verify(sha, runs["workflow_runs"][0])
    blob = get("codeload.github.com", f"/{REPO}/tar.gz/{sha}", 16000000)
    unpack(blob, sha, dest)
    for name in FIXED:
        (dest / name).write_bytes((HERE.parent / name).read_bytes())
    for name in (
        "src/fallback/en.sln",
        "Cargo.toml",
        "Cargo.lock",
        "src/bin/voice.rs",
        "checks/product_call.py",
        "offline/peer.py",
    ):
        require((dest / name).is_file())
    require(head() == sha)


def cursor(root):
    return campaign_cursor(root, BASE, 2)


def campaign_cursor(root, revision, minimum):
    require((root / "revision").read_text() == revision)
    require(json.loads((root / "reserved.json").read_bytes()) == reservation(CONFIRM))
    rows = schedule()
    pos = 0
    for i, row in enumerate(rows):
        if not (root / f"{i}.started").exists():
            for suffix in ("", ".started", ".complete", ".uncertain"):
                require(not os.path.lexists(root / f"{i}{suffix}"))
            continue
        require(
            i == pos and (root / str(i)).is_dir() and not (root / str(i)).is_symlink()
        )
        require((root / f"{i}.started").read_text() == row["id"])
        markers = [
            root / f"{i}.{s}"
            for s in ("complete", "uncertain")
            if (root / f"{i}.{s}").exists()
        ]
        require(len(markers) <= 1 and all(p.read_text() == row["id"] for p in markers))
        pos += 1
    require(pos >= minimum)
    return pos


def receive(account):
    path = VIEW / "control.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(path))
        os.chown(path, -1, account.pw_gid)
        path.chmod(0o620)
        listener.listen(2)
        try:
            while True:
                conn, _ = listener.accept()
                with conn:
                    _, uid, _ = struct.unpack(
                        "3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
                    )
                    if uid != account.pw_uid:
                        continue
                    conn.settimeout(2)
                    try:
                        msg = conn.recv(128)
                    except OSError:
                        continue
                    if re.fullmatch(rb"(update|run) [0-9a-f]{40} ([2-9]|1[01])", msg):
                        return msg.decode().split()
        finally:
            path.unlink()


def state(value):
    share(VIEW, "state", (value + "\n").encode())


def main():
    account = pwd.getpwnam("sg-audit")
    worker = pwd.getpwnam("cs-studio")
    require(
        os.getuid() == 0
        and account.pw_uid
        and worker.pw_uid
        and os.uname().machine == "aarch64"
    )
    for d in (VIEW, ROOT, HERE.parent):
        require(
            d.stat().st_uid == 0 and not d.is_symlink() and not d.stat().st_mode & 0o022
        )
    require(not list(VIEW.iterdir()))
    os.umask(0o077)
    os.chown(VIEW, 0, account.pw_gid)
    VIEW.chmod(0o750)
    share(
        VIEW,
        "client.py",
        b"""import socket,sys
with socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as s:
    s.connect('/run/cs-product-refresh/control.sock')
    s.sendall(' '.join(sys.argv[1:]).encode())
""",
    )
    start = cursor(ROOT)
    for i in range(start):
        publish(ROOT, VIEW, i)
    state(f"waiting {start}")
    with (
        tempfile.TemporaryDirectory(dir="/run") as tmp,
        open("/run/cs-screen-install.lock", "a") as lock,
    ):
        Path(tmp).chmod(0o711)
        active = None
        for seq in range(32):
            action, sha, index = receive(account)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                first = cursor(ROOT)
                require(first == int(index) and first < COUNT)
                if action == "update":
                    state(f"checking {sha}")
                    candidate = Path(tmp) / str(seq)
                    candidate.mkdir()
                    candidate.chmod(0o711)
                    build = candidate / "build"
                    build.mkdir()
                    download(sha, build)
                    pinned = candidate / "worker"
                    pinned.mkdir()
                    stack = rehearse(pinned, build)
                    require(head() == sha)
                    active = (sha, stack, pinned / "offline/product_provider.py")
                    state(f"ready {sha} {first}")
                    continue
                require(active and active[0] == sha)
                _, stack, entry = active
                active = None
                for n in range(first):
                    if (
                        not (ROOT / f"{n}.complete").exists()
                        and not (ROOT / f"{n}.uncertain").exists()
                    ):
                        save(
                            ROOT / f"{n}.uncertain",
                            (ROOT / f"{n}.started").read_bytes(),
                        )
                for i in range(first, COUNT):
                    require(cursor(ROOT) == i)
                    state(f"running {sha} {i}")
                    save(ROOT / f"{i}.build", sha.encode())
                    try:
                        once(
                            stack,
                            i,
                            entry,
                            worker.pw_uid,
                            worker.pw_gid,
                            after_uncertain=True,
                        )
                    finally:
                        if (ROOT / str(i)).is_dir():
                            publish(ROOT, VIEW, i)
                state("finished")
                return
            except Exception as exc:
                reason = type(exc).__name__
                if isinstance(exc, subprocess.CalledProcessError) and isinstance(
                    exc.cmd, list
                ):
                    # Only publish a fixed phase label, never argv, stdout or env.
                    phase = next(
                        (
                            k
                            for k in ("build", "up", "run", "down", "config")
                            if k in exc.cmd
                        ),
                        "process",
                    )
                    reason = f"{phase}-exit-{exc.returncode}"
                state(
                    f"stopped {action} {reason} next={cursor(ROOT)} ready={active[0] if active else 'none'}"
                )
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)


if __name__ == "__main__":
    main()
