"""One-time owner update of the original fixed Studio broker. No API credentials."""

import ctypes
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = {
    "control.py": "5bed6b45d561132979cb163f2f12964eece54a12d0fa6f09df9f44ba63fb395c",
    "studio.py": "37a7ee273f50fb253bd9d24d525c8d87911bfbbb264e9b83427af53cd8ccb68e",
    "review.py": "96a6f6ded4856b809922638d40961f1c95684986e1195220d55565329c657b11",
}


def require(ok):
    if not ok:
        raise ValueError(
            "unexpected fixed Studio installation or failed offline inspection"
        )


def verify(root):
    require(root.is_dir() and not root.is_symlink())
    for name, digest in BASE.items():
        path = root / name
        require(
            not path.is_symlink()
            and hashlib.sha256(path.read_bytes()).hexdigest() == digest
        )
    require(
        (root / "jail/control.py").read_bytes() == (root / "control.py").read_bytes()
    )


def swap(first, second):
    exchange = ctypes.CDLL(None, use_errno=True).renameat2
    if exchange(-100, os.fsencode(first), -100, os.fsencode(second), 2):
        raise OSError(ctypes.get_errno(), "cannot exchange broker directories")


def rollback(live, backup):
    verify(backup)
    require(live.is_dir() and not live.is_symlink())
    swap(live, backup)


def apply(live, backup, source, probe):
    verify(live)
    require(not backup.exists() and not backup.is_symlink())
    with tempfile.TemporaryDirectory(dir=live.parent) as tmp:
        stage = Path(tmp) / "candidate"
        shutil.copytree(live, stage, symlinks=True)
        for file in (*BASE, "jail/control.py"):
            target = stage / file
            require(not target.is_symlink())
            target.write_bytes((source / target.name).read_bytes())
            target.chmod(0o644)
        stage.rename(backup)
    swap(live, backup)
    try:
        require(probe())
    except BaseException:
        rollback(live, backup)
        raise


def inspect(key):
    result = subprocess.run(
        [
            "/usr/sbin/runuser",
            "-u",
            "sg-audit",
            "--",
            "/usr/local/bin/cs-studio",
            "inspect",
            key,
        ],
        capture_output=True,
        timeout=70,
        check=True,
    )
    data = json.loads(result.stdout)
    require(data["requests_sent"] == 0 and "ending" in data)
    print(json.dumps(data["ending"]))
    return True


def main():
    action, token = sys.argv[1:]
    require(action in ("apply", "rollback"))
    if os.getuid() != 0:
        require(re.fullmatch("[0-9a-f]{40}", token))
        with tempfile.TemporaryDirectory() as tmp:
            for name in (*BASE, "upgrade.py"):
                data = subprocess.check_output(
                    ["git", "show", f"{token}:offline/studio/{name}"]
                )
                (Path(tmp) / name).write_bytes(data)
            subprocess.run(
                [
                    "sudo",
                    "/usr/bin/python3",
                    "-IB",
                    str(Path(tmp) / "upgrade.py"),
                    action,
                    token,
                ],
                check=True,
            )
        return
    live = Path("/opt/cs-studio")
    backup = Path("/opt/cs-studio.previous")
    with open("/run/cs-studio-install.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == "rollback":
            rollback(live, backup)
            return
        runs = json.loads(
            subprocess.check_output(
                [
                    "/usr/sbin/runuser",
                    "-u",
                    "sg-audit",
                    "--",
                    "/usr/local/bin/cs-studio",
                    "list",
                ],
                timeout=70,
            )
        )
        key = max(runs, key=lambda row: row["ms"])["id"]
        require(re.fullmatch("[0-9a-f]{32}", key))
        apply(live, backup, Path(__file__).parent, lambda: inspect(key))


if __name__ == "__main__":
    main()
