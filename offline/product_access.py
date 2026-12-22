"""Temporary Spark capability. Root executes only this owner-pinned campaign."""

import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import socket
import stat
import struct
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from product_broker import CONFIRM, COUNT, require, reservation, save
from product_provider import ROOT, schedule
from product_owner import once, rehearse

BASE = "b355896c4479bca6432b7e7d820a5b6ec7288ff7"
VIEW = Path("/run/cs-pv6-access")
REQUEST = b"continue-unused-v1"
REPORTS = ("status.json", "result.json", "peer.json", "owner.json")


def check_campaign(root, first=1):
    require(first in (1, 2))
    require((root / "revision").read_text() == BASE)
    require(json.loads((root / "reserved.json").read_bytes()) == reservation(CONFIRM))
    rows = schedule()
    for i in range(first):
        require((root / f"{i}.started").read_text() == rows[i]["id"])
        require((root / str(i)).is_dir() and not (root / str(i)).is_symlink())
        require(not (root / f"{i}.complete").exists())
    if first == 2:
        require(
            (root / "continuation").read_text()
            == "13ac61544bc9604fb09ad4d1cef212f981c8e5fa"
        )
        require((root / "0.uncertain").read_text() == rows[0]["id"])
    else:
        require(not (root / "continuation").exists())
    require(
        not (root / f"{first - 1}.uncertain").exists()
        and not (root / "continuation-2").exists()
    )
    for i in range(first, COUNT):
        for suffix in ("", ".started", ".complete", ".uncertain"):
            require(not os.path.lexists(root / f"{i}{suffix}"))


def quarantine(root, revision, first=1):
    check_campaign(root, first)
    require(re.fullmatch("[0-9a-f]{40}", revision))
    save(root / ("continuation" if first == 1 else "continuation-2"), revision.encode())
    save(root / f"{first - 1}.uncertain", (root / f"{first - 1}.started").read_bytes())


def share(view, name, data):
    if len(data) > 262144:
        raise ValueError("report size")
    with tempfile.NamedTemporaryFile(dir=view, delete=False) as f:
        f.write(data)
        os.fchown(f.fileno(), -1, view.stat().st_gid)
        os.fchmod(f.fileno(), 0o640)
    os.replace(f.name, view / name)


def publish(root, view, i):
    require(i in range(COUNT))
    directory = os.open(root / str(i), os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for name in REPORTS:
            try:
                fd = os.open(
                    name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
                )
            except FileNotFoundError:
                continue
            with os.fdopen(fd, "rb") as f:
                meta = os.fstat(fd)
                require(
                    stat.S_ISREG(meta.st_mode)
                    and meta.st_nlink == 1
                    and meta.st_size <= 262144
                )
                data = f.read(262145)
                require(len(data) <= 262144 and isinstance(json.loads(data), dict))
                share(view, f"{i}-{name}", data)
    finally:
        os.close(directory)


def accepted(conn, uid):
    _, peer, _ = struct.unpack(
        "3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
    )
    conn.settimeout(2)
    return peer == uid and conn.recv(len(REQUEST) + 1) == REQUEST


def await_request(account):
    path = VIEW / "continue.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(path))
        os.chown(path, -1, account.pw_gid)
        path.chmod(0o620)
        listener.listen(2)
        deadline = time.monotonic() + 7200
        try:
            while time.monotonic() < deadline:
                listener.settimeout(max(0.01, deadline - time.monotonic()))
                conn, _ = listener.accept()
                with conn:
                    try:
                        if accepted(conn, account.pw_uid):
                            return
                    except OSError:
                        continue
            raise TimeoutError()
        finally:
            path.unlink()


def run(revision):
    account = pwd.getpwnam("sg-audit")
    worker = pwd.getpwnam("cs-studio")
    require(
        os.getuid() == 0
        and account.pw_uid
        and worker.pw_uid
        and os.uname().machine == "aarch64"
    )
    require(
        VIEW.stat().st_uid == 0 and not VIEW.is_symlink() and not list(VIEW.iterdir())
    )
    require(HERE.parent.stat().st_uid == 0 and not HERE.parent.stat().st_mode & 0o077)
    require(
        ROOT.stat().st_uid == 0
        and not ROOT.is_symlink()
        and not ROOT.stat().st_mode & 0o022
    )
    require(Path("/etc/credstore.encrypted/cs-lab-openai").is_file())
    os.umask(0o077)
    os.chown(VIEW, 0, account.pw_gid)
    VIEW.chmod(0o750)

    def state(text):
        share(VIEW, "state", (text + "\n").encode())

    check_campaign(ROOT, first=2)
    publish(ROOT, VIEW, 0)
    publish(ROOT, VIEW, 1)
    share(
        VIEW,
        "continue.py",
        b"""import socket
with socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as s:
    s.connect("/run/cs-pv6-access/continue.sock")
    s.sendall(b"continue-unused-v1")
""",
    )
    state("waiting")
    await_request(account)
    state("rehearsing")
    with (
        open("/run/cs-screen-install.lock", "a") as lock,
        tempfile.TemporaryDirectory(dir="/run") as tmp,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check_campaign(ROOT, first=2)
        stack = rehearse(Path(tmp))
        quarantine(ROOT, revision, first=2)
        for i in range(2, COUNT):
            state(f"running {i}")
            try:
                once(
                    stack,
                    i,
                    Path(tmp) / "offline/product_provider.py",
                    worker.pw_uid,
                    worker.pw_gid,
                    after_uncertain=i == 2,
                )
            finally:
                if (ROOT / str(i)).is_dir():
                    publish(ROOT, VIEW, i)
    state("finished 10 unused rows, indices 0 and 1 uncertain")


if __name__ == "__main__":
    require(len(sys.argv) == 2 and re.fullmatch("[0-9a-f]{40}", sys.argv[1]))
    try:
        run(sys.argv[1])
    except Exception as exc:
        if (VIEW / "state").is_file():
            last = (VIEW / "state").read_text().strip()
            share(VIEW, "state", f"stopped {last} {type(exc).__name__}\n".encode())
        raise
