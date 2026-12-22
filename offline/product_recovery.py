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
from product_diagnostics import bundle, capture, export, journals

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
    save(new / "recovery-base", revision.encode())
    save(new / "revision", revision.encode())


FIRST = "e7660f320aedd0b2ce4d4b8299a675b1aa312d37"


def resume(root, first):
    from product_refresh import campaign_cursor

    marker = root / "recovery-base"
    base = marker.read_text() if marker.is_file() else FIRST
    require(re.fullmatch("[0-9a-f]{40}", base))
    require(1 <= first < COUNT and campaign_cursor(root, base, 1) == first)
    for i in range(first):
        if (
            not (root / f"{i}.complete").exists()
            and not (root / f"{i}.uncertain").exists()
        ):
            save(root / f"{i}.uncertain", (root / f"{i}.started").read_bytes())


def series(root, view, run, first=0):
    for i in range(first, COUNT):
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
        and (
            sys.argv[3] == CONFIRM
            or re.fullmatch("continue-([1-9]|1[01])", sys.argv[3])
        )
    )
    revision = sys.argv[2]
    require(re.fullmatch("[0-9a-f]{40}", revision))
    first = 0 if sys.argv[3] == CONFIRM else int(sys.argv[3].split("-")[1])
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
    if first:
        require(
            RECOVERY.stat().st_uid == 0
            and not RECOVERY.is_symlink()
            and not RECOVERY.stat().st_mode & 0o022
        )
    else:
        require(not list(VIEW.iterdir()) and not os.path.lexists(RECOVERY))
    os.chown(VIEW, 0, audit.pw_gid)
    VIEW.chmod(0o750)

    with (
        open("/run/cs-screen-install.lock", "a") as lock,
        tempfile.TemporaryDirectory(dir="/run") as tmp,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if first:
            resume(RECOVERY, first)
            for i in range(first):
                publish(RECOVERY, VIEW, i)
                export(RECOVERY, VIEW, i)
                if not (VIEW / f"{i}-controller.log").exists():
                    journals(RECOVERY, VIEW, i)
        share(VIEW, "state", b"rehearsing\n")
        dest = Path(tmp)
        try:
            stack = rehearse(dest)
        except BaseException:
            share(VIEW, "state", b"rehearsal failed\n")
            raise
        finally:
            capture(
                VIEW,
                "setup.log",
                [
                    "journalctl",
                    "--no-pager",
                    "-o",
                    "short-iso-precise",
                    "-n",
                    "3000",
                    "-u",
                    "cs-recovery-12.service",
                ],
            )
            bundle(VIEW)
        if not first:
            prepare(ROOT, RECOVERY, revision)
            os.chown(RECOVERY, 0, user.pw_gid)
            RECOVERY.chmod(0o710)

        def execute(i):
            build = RECOVERY / f"{i}.build"
            if build.exists():
                require(build.read_text() == revision)
            else:
                save(build, revision.encode())
            stack.diagnostics = (VIEW, i)
            try:
                once(
                    stack,
                    i,
                    dest / "offline/product_provider.py",
                    user.pw_uid,
                    user.pw_gid,
                    recovery=True,
                    after_uncertain=bool(first),
                )
            finally:
                if (RECOVERY / str(i)).is_dir():
                    export(RECOVERY, VIEW, i)
                journals(RECOVERY, VIEW, i)

        try:
            series(RECOVERY, VIEW, execute, first)
        finally:
            bundle(VIEW)


if __name__ == "__main__":
    main()
