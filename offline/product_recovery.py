"""Single owner-approved repeat. Never overwrite or resume the original pilot."""

import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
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


def verified_rejection(root, view, i, exc):
    if exc.returncode != 42 or exc.cmd[-4:] != [
        "acceptance",
        "python3",
        "-u",
        "/checks/product_call.py",
    ]:
        return False
    row = schedule()[i]
    if (root / f"{i}.started").read_text() != row["id"]:
        return False
    path = view / f"{i}-status.json"
    if not path.is_file():
        return False
    status = json.loads(path.read_bytes())
    arm = "live" if row["profile"].startswith("gpt-live") else "realtime"
    receipts = status.get("receipts", {})
    routes = {"caller", arm, "summary"}
    if (
        status.get("failure") != "report_language"
        or status.get("phase") != "rejected"
        or set(status.get("routes", [])) != routes | {"plan", "rejected"}
        or set(receipts) != routes
    ):
        return False

    def duration(leg):
        seconds = receipts[leg].get("seconds")
        return type(seconds) in (float, int) and 0 < seconds <= 150

    if (
        not duration("caller")
        or not tokens(receipts["summary"])
        or not receipts["summary"]["input_tokens"]
    ):
        return False
    if arm == "live":
        return duration(arm)
    return verified_realtime(receipts[arm])


def tokens(usage):
    return all(
        type(usage.get(k)) is int and usage[k] >= 0
        for k in ("input_tokens", "output_tokens")
    )


def verified_realtime(receipt):
    responses = receipt.get("responses", {})
    transcriptions = receipt.get("transcriptions")
    if not isinstance(transcriptions, list) or not transcriptions:
        return False
    for usage in transcriptions:
        if not isinstance(usage, dict):
            return False
        if usage.get("type") == "duration":
            if (
                type(usage.get("seconds")) not in (int, float)
                or not 0 < usage["seconds"] <= 150
            ):
                return False
        elif usage.get("type") != "tokens" or not tokens(usage):
            return False
    return bool(responses) and all(tokens(r) for r in responses.values())


def verified_interruption(root, view, i, exc):
    if exc.returncode not in (43, 44, 45) or exc.cmd[-4:] != [
        "acceptance",
        "python3",
        "-u",
        "/checks/product_call.py",
    ]:
        return False
    row = schedule()[i]
    arm = "live" if row["profile"].startswith("gpt-live") else "realtime"
    marker = root / f"{i}.started"
    if marker.read_text() != row["id"] or (root / f"{i}.complete").exists():
        return False
    if json.loads((root / "reserved.json").read_bytes()) != reservation(CONFIRM):
        return False
    status = json.loads((view / f"{i}-status.json").read_bytes())
    phase = status.get("phase")
    legs = {"caller", arm}
    routes = legs | {"plan"}
    receipts = status["receipts"]
    if exc.returncode in (44, 45):
        routes.add("summary")
        seconds = receipts.get("caller", {}).get("seconds")
        blank = (
            exc.returncode == 44
            and arm == "realtime"
            and status.get("failure") == "MissingFinalTranscript"
        )
        matched = (
            phase == "summary"
            and (
                blank
                or (
                    exc.returncode == 44
                    and arm == "live"
                    and status.get("failure") == "LiveCloseTimeout"
                )
                or (
                    exc.returncode == 45
                    and status.get("failure") == "PhoneTimeLimit"
                    and status.get("partial_ms") == 119000
                )
            )
            and (
                (set(receipts) == legs and verified_realtime(receipts[arm]))
                if blank
                else set(receipts) == {"caller"}
            )
            and type(seconds) in (float, int)
            and 0 < seconds <= 140
        )
    else:
        matched = (
            phase == "caller"
            and status.get("failure") == "MediaInterrupted"
            and set(receipts) <= {arm}
        )
    return (
        matched
        and set(status["routes"]) == routes
        and type(status["partial_ms"]) is int
        and 0 < status["partial_ms"] <= 119000
        and not any(
            (root / str(i) / name).exists()
            for name in (
                "summary.started",
                "owner.started",
                "peer.started",
                "result.json",
            )
        )
    )


def series(root, view, run, first=0, *, skip_isolated=False, review_failed=None):
    rejected = []
    interruptions = []
    for i in range(first, COUNT):
        share(view, "state", f"running {i}\n".encode())
        try:
            try:
                try:
                    run(i)
                finally:
                    if (root / str(i)).is_dir():
                        publish(root, view, i)
            except subprocess.CalledProcessError as exc:
                if (first or skip_isolated) and verified_rejection(root, view, i, exc):
                    rejected.append(str(i))
                elif skip_isolated and verified_interruption(root, view, i, exc):
                    interruptions.append(i)
                else:
                    raise
                save(root / f"{i}.uncertain", (root / f"{i}.started").read_bytes())
                if interruptions[-2:] == [i - 1, i]:
                    raise
                if review_failed is not None:
                    share(view, "state", f"reviewing incomplete {i}\n".encode())
                    try:
                        review_failed(i)
                    finally:
                        publish(root, view, i)
        except BaseException:
            share(view, "state", f"stopped {i}\n".encode())
            raise
    suffix = " rejected " + ",".join(rejected) if rejected else ""
    if interruptions:
        suffix += " interrupted " + ",".join(map(str, interruptions))
    share(view, "state", ("finished" + suffix + "\n").encode())


def main():
    require(os.getuid() == 0 and os.uname().machine == "aarch64")
    require(
        len(sys.argv) == 4
        and sys.argv[1] == "approved-recovery-12"
        and (
            sys.argv[3] == CONFIRM
            or re.fullmatch("continue-([1-9]|1[01])(-isolated)?", sys.argv[3])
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
            series(
                RECOVERY,
                VIEW,
                execute,
                first,
                skip_isolated=sys.argv[3].endswith("-isolated"),
            )
        finally:
            bundle(VIEW)


if __name__ == "__main__":
    main()
