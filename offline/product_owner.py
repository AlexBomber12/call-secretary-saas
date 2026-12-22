"""Run from a reviewed, pinned archive on Spark only. Never install into sudoers."""

import fcntl
import hashlib
import os
from pathlib import Path
import platform
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from product_stack import Stack, MODELS
from product_broker import CONFIRM, COUNT, require, reservation, reserve, save
from product_provider import ROOT, RECOVERY, WHEEL, admit


def stage(dest):
    dest.chmod(0o755)
    for name in ("offline", "offline/studio", "checks"):
        target = dest / name
        target.mkdir(mode=0o755)
        target.chmod(0o755)
        for src in (HERE.parent / name).glob("*.py"):
            shutil.copyfile(src, target / src.name)
            (target / src.name).chmod(0o644)
    wheel = dest / "offline/ws.whl"
    shutil.copyfile("/opt/cs-screen-v3/ws.whl", wheel)
    require(hashlib.sha256(wheel.read_bytes()).hexdigest() == WHEEL)
    wheel.chmod(0o644)


def once(stack, i, worker, uid, gid, *, after_uncertain=False, recovery=False):
    root = RECOVERY if recovery else ROOT
    out = root / str(i)
    out.mkdir()
    sock = out / "socket"
    sock.mkdir()
    for path in (sock, out):
        os.chown(path, uid, gid)
    row = admit(root, i, after_uncertain=after_uncertain)
    os.chown(root / f"{i}.started", 0, gid)
    (root / f"{i}.started").chmod(0o640)
    stack.configure(row["profile"], sock)
    print(f"{i + 1}/{COUNT} {row['scenario']} {row['profile']}", flush=True)
    name = "cs-product-v1-" + str(i)
    cmd = [
        "systemd-run",
        "--unit=" + name,
        "--wait",
        "--collect",
        "--service-type=exec",
    ]
    for prop in (
        "User=cs-studio",
        "ProtectSystem=strict",
        "ProtectHome=yes",
        "PrivateTmp=yes",
        "PrivateDevices=yes",
        "NoNewPrivileges=yes",
        "CapabilityBoundingSet=",
        "UMask=0077",
        "LimitCORE=0",
        "Restart=no",
        "RuntimeMaxSec=420",
        "MemoryMax=512M",
        "TasksMax=32",
        "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6",
        "ReadWritePaths=" + str(out),
        "InaccessiblePaths=-/var/lib/cs-studio"
        + (" -" + str(ROOT) if recovery else ""),
        "LoadCredentialEncrypted=cs-lab-openai:/etc/credstore.encrypted/cs-lab-openai",
    ):
        cmd += ["-p", prop]
    with subprocess.Popen(
        [
            *cmd,
            "/usr/bin/python3",
            "-IB",
            str(worker),
            str(i),
            *(["recovery-12"] if recovery else []),
        ]
    ) as proc:
        try:
            for _ in range(150):
                require(proc.poll() is None)
                if (sock / "attempt.sock").is_socket():
                    break
                time.sleep(0.1)
            else:
                raise TimeoutError("broker startup")
            stack.call(rehearsal=False)
            require(proc.wait(timeout=160) == 0)
        finally:
            if proc.poll() is None:
                subprocess.run(
                    ["systemctl", "stop", name + ".service"], timeout=20, check=False
                )
    save(root / f"{i}.complete", row["id"].encode())


def rehearse(dest, build_root=HERE.parent):
    active = subprocess.check_output(
        [
            "systemctl",
            "list-units",
            "--no-legend",
            "--state=active,activating",
            "cs-studio-*.service",
            "cs-screen.service",
            "cs-product-v1-*.service",
        ]
    )
    require(not active.strip())
    stage(dest)
    stack = Stack(build_root)
    for model in MODELS:
        stack.configure(model)
        if model == MODELS[0]:
            stack.run("build", timeout=2400)
        stack.call()
    return stack


def main():
    require(os.getuid() == 0 and platform.machine() == "aarch64")
    require(len(sys.argv) == 4 and sys.argv[1] == "approved-product-12")
    revision, prior = sys.argv[2:]
    require(re.fullmatch("[0-9a-f]{40}", revision))
    if prior == CONFIRM:
        amount = CONFIRM
    else:
        require(re.fullmatch("[0-9]{1,2}[.][0-9]{2}", prior))
        amount = int(prior.replace(".", "")) * 10000
        require(amount > 0)
    reservation(amount)
    os.umask(0o077)
    user = pwd.getpwnam("cs-studio")
    require(user.pw_uid != 0 and not ROOT.exists())
    require(Path("/etc/credstore.encrypted/cs-lab-openai").is_file())
    with (
        open("/run/cs-screen-install.lock", "a") as lock,
        tempfile.TemporaryDirectory(dir="/run") as tmp,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        dest = Path(tmp)
        stack = rehearse(dest)
        ROOT.mkdir()
        os.chown(ROOT, 0, user.pw_gid)
        ROOT.chmod(0o710)
        reserve(ROOT, amount)
        save(ROOT / "revision", revision.encode())
        for i in range(COUNT):
            once(
                stack, i, dest / "offline/product_provider.py", user.pw_uid, user.pw_gid
            )


if __name__ == "__main__":
    main()
