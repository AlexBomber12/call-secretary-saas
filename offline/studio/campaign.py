"""Read-only planning and explicit, at-most-once continuation for a fixed voice campaign."""

import asyncio
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import time
from dataclasses import dataclass
from pathlib import Path

if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    sys.path[:0] = [str(base), str(base / "ws.whl")]

import pilot
import profiles as p
import review
import studio
import workshops as w
from studio import check

PREVIOUS = "cc580b288e11e3ee96ef957e3d589dc76f87d82a"


@dataclass(frozen=True)
class Campaign:
    file: str
    manifests: tuple
    revisions: tuple
    minimum: int


PROFILES = Campaign(
    p.FILE,
    (p.JOBS, p.JOBS + (p.SPARE,)),
    (p.ORIGINAL, p.REST, PREVIOUS),
    pilot.FLOOR + 24 * pilot.HOLD,
)


@dataclass(frozen=True)
class Plan:
    pending: tuple
    completed: int
    held: int
    fingerprint: str

    def show(self):
        print(
            f"completed={self.completed} held={self.held} untouched={len(self.pending)} new_holds=0",
            flush=True,
        )
        for case, lang in self.pending:
            print(f"pending={case} lang={lang}", flush=True)


@contextlib.contextmanager
def exclusive(root):
    # The lock survives transaction boundaries and is released on process death.
    with contextlib.ExitStack() as stack:
        fd = os.open(root, os.O_DIRECTORY | os.O_RDONLY)
        stack.callback(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


@contextlib.contextmanager
def readonly(path):
    check(path.is_file() and not path.is_symlink() and path.stat().st_mode & 0o077 == 0)
    with contextlib.closing(
        sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("begin")
        db.row_factory = sqlite3.Row
        yield db


def plan(root, revision, campaign=PROFILES):
    check(re.fullmatch("[0-9a-f]{40}", revision))
    with readonly(root / campaign.file) as db:
        rows = [dict(r) for r in db.execute("select * from series order by rowid")]
    (jobs,) = [
        m
        for m in campaign.manifests
        if [case for case, _ in m] == [r["scenario"] for r in rows]
    ]
    check(len(dict(jobs)) == len(jobs))
    prior = rows[0]["prior"]
    check(
        type(prior) is int
        and campaign.minimum <= prior <= pilot.CAP - len(rows) * pilot.HOLD
    )
    pending = []
    completed = 0
    with readonly(root / "synthetic.sqlite") as db:
        n, used = db.execute(
            "select count(*),coalesce(sum(length(audio)+length(cast(metadata as blob))),0) from runs"
        ).fetchone()
        seen = {}
        for key, case in db.execute(
            "select id,json_extract(metadata,'$.case') from runs where json_extract(metadata,'$.source')='live_pair'"
        ):
            if case in dict(jobs):
                check(case not in seen)
                seen[case] = key
        for row, job in zip(rows, jobs, strict=True):
            case, lang = job
            state = row["state"]
            check(
                row["revision"] in (*campaign.revisions, revision)
                and row["prior"] == prior
                and row["reserved"] == pilot.HOLD
            )
            if state in ("started", "reserved"):
                check(row["recording"] is None and row["estimate"] is None)
                if state == "reserved":
                    check(case not in seen)
                    pending.append(job)
                # A crash between archive insert and linking is still a hold.
                continue
            check(
                state in ("captured", "received", "cutoff")
                and case in seen
                and row["recording"] == seen[case]
            )
            rec = db.execute(
                "select created,metadata,audio from runs where id=?",
                (row["recording"],),
            ).fetchone()
            data = json.loads(rec["metadata"])
            check(
                rec["created"] > time.time() - studio.TTL
                and data["revision"] == row["revision"]
                and data["models"] == w.MODELS
                and data["language"] == lang
            )
            check(hashlib.sha256(rec["audio"]).hexdigest() == data["wav_sha256"])
            if state == "captured":
                check(row["estimate"] is None)
                continue
            check(
                len(data["reviews"]) == 1
                and data["reviews"][0]["model"] == review.MODEL
                and w.estimate(data) == row["estimate"]
            )
            check(
                (state == "received")
                == (data["termination"] in ("silence", "farewell"))
            )
            completed += int(state == "received")
    needed = len(pending) * (studio.MAX_FRAMES * 3840 + 44 + 512 * 1024)
    if pending:
        check(
            n + len(pending) <= 512
            and used + needed <= studio.CAP
            and shutil.disk_usage(root).free >= needed + 256 * 1024 * 1024
        )
    digest = hashlib.sha256(
        json.dumps([rows, seen, revision, jobs], sort_keys=True).encode()
    ).hexdigest()
    return Plan(tuple(pending), completed, len(jobs) - len(pending) - completed, digest)


def authorize(pending, scope, campaign=PROFILES):
    allowed = scope.split(",")
    check(len(set(allowed)) == len(allowed))
    check(any(set(allowed) <= set(dict(m)) for m in campaign.manifests))
    check(set(dict(pending)) <= set(allowed))


def failure(exc):
    if isinstance(exc, BaseExceptionGroup):
        return failure(exc.exceptions[0])
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, sqlite3.Error):
        return "storage"
    if isinstance(exc, OSError):
        return "io"
    if isinstance(exc, ValueError):
        return {
            "audio backlog": "audio_backlog",
            "provider event": "provider_event",
            "forbidden event": "unexpected_protocol",
            "event cap": "event_cap",
            "early termination": "early_end",
        }.get(str(exc), "validation")
    if type(exc).__name__ in ("ConnectionClosedError", "ConnectionClosedOK"):
        return "disconnected"
    return "unexpected"


async def resume(root, revision, expected, campaign=PROFILES):
    with exclusive(root):
        current = plan(root, revision, campaign)
        check(current == expected)
        if not current.pending:
            return current
        stage = "credential"

        def checkpoint(label):
            nonlocal stage
            stage = label
            print(f"stage={label}", flush=True)

        try:
            await w.run_series(
                root,
                revision,
                campaign.file,
                current.pending,
                progress=True,
                checkpoint=checkpoint,
            )
        except Exception as exc:
            print(f"stopped phase={stage} reason={failure(exc)} no_retry=1", flush=True)
            raise
        return plan(root, revision, campaign)


if __name__ == "__main__":
    try:
        check(
            os.getuid() != 0
            and (
                sys.argv[1:] == ["plan"]
                or (len(sys.argv) == 3 and sys.argv[1] == "approved-resume")
            )
        )
        root = Path("/var/lib/cs-studio")
        revision = (base / "revision").read_text().strip()
        with p.catalogue():
            snapshot = plan(root, revision)
            snapshot.show()
            if sys.argv[1] == "approved-resume":
                authorize(snapshot.pending, sys.argv[2])
            if sys.argv[1] == "approved-resume" and snapshot.pending:
                after = asyncio.run(resume(root, revision, snapshot))
                after.show()
                if after.pending or after.held > snapshot.held:
                    sys.exit(
                        "Run interrupted. Inspect the held jobs before continuing."
                    )
    except Exception as exc:  # noqa: BLE001
        sys.exit("Campaign blocked: " + failure(exc) + ". No automatic retry.")
