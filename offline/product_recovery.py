"""Single owner-approved repeat. Never overwrite or resume the original pilot."""

import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from product_access import BASE, publish, share
from product_broker import CONFIRM, COUNT, require, reservation, reserve, save
from product_provider import ROOT, RECOVERY, schedule
from product_owner import once, rehearse

VIEW = Path("/run/cs-pv6-recovery")


def prepare(old, new, revision):
    require(re.fullmatch("[0-9a-f]{40}", revision) and not os.path.lexists(new))
    require((old / "revision").read_text() == BASE)
    require(json.loads((old / "reserved.json").read_bytes()) == reservation(CONFIRM))
    for i, row in enumerate(schedule()):
        marker = old / f"{i}.started"
        require(
            marker.is_file()
            and not marker.is_symlink()
            and marker.read_text() == row["id"]
        )
    new.mkdir(mode=0o700)
    reserve(new, CONFIRM)
    save(new / "revision", revision.encode())


def series(root, view, run):
    for i in range(COUNT):
        share(view, "state", f"running {i}\n".encode())
        try:
            try:
                run(i)
            finally:
                if (root / str(i)).is_dir():
                    publish(root, view, i)
        except BaseException:
            share(view, "state", f"stopped {i}\n".encode())
            raise
    share(view, "state", b"finished\n")


def main():
    require(os.getuid() == 0 and os.uname().machine == "aarch64")
    require(
        len(sys.argv) == 4
        and sys.argv[1] == "approved-recovery-12"
        and sys.argv[3] == CONFIRM
    )
    revision = sys.argv[2]
    os.umask(0o077)
    user = pwd.getpwnam("cs-studio")
    audit = pwd.getpwnam("sg-audit")
    require(user.pw_uid and audit.pw_uid and audit.pw_gid and user.pw_gid)
    require(Path("/etc/credstore.encrypted/cs-lab-openai").is_file())
    for directory in (VIEW, ROOT, HERE.parent):
        require(
            directory.stat().st_uid == 0
            and not directory.is_symlink()
            and not directory.stat().st_mode & 0o022
        )
    require(not list(VIEW.iterdir()) and not os.path.lexists(RECOVERY))
    os.chown(VIEW, 0, audit.pw_gid)
    VIEW.chmod(0o750)
    share(VIEW, "state", b"rehearsing\n")
    with (
        open("/run/cs-screen-install.lock", "a") as lock,
        tempfile.TemporaryDirectory(dir="/run") as tmp,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        dest = Path(tmp)
        stack = rehearse(dest)
        prepare(ROOT, RECOVERY, revision)
        os.chown(RECOVERY, 0, user.pw_gid)
        RECOVERY.chmod(0o710)

        def execute(i):
            once(
                stack,
                i,
                dest / "offline/product_provider.py",
                user.pw_uid,
                user.pw_gid,
                recovery=True,
            )

        series(RECOVERY, VIEW, execute)


if __name__ == "__main__":
    main()
