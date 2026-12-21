"""One-shot owner-confirmed series. No resumption, no admission from worker updates."""

import asyncio
import contextlib
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    sys.path[:0] = [str(base), str(base / "ws.whl")]

import pilot
import review
import studio
import transport
from studio import check

FILE = "studio-workshops-v1.sqlite"
CASES = ("brakes", "brakes_full")
FIELD_FILE = "studio-field-v1.sqlite"
FIELD = (
    ("brakes_full", "it"),
    ("washer", "ru"),
    ("tailor", "it"),
    ("split_order", "ru"),
    ("garage_callback", "it"),
)
MODELS = ["gpt-live-1.2"] * 2


def dollars(value):
    match = re.fullmatch(r"([0-9]{1,2})[.,]([0-9]{2})", value)
    check(match)
    amount = int(match[1]) * 1_000_000 + int(match[2]) * 10_000
    check(0 < amount <= pilot.CAP - len(CASES) * pilot.HOLD)
    return amount


def reserve(root, revision, reconciled=None):
    check(re.fullmatch("[a-f0-9]{40}", revision))
    check(reconciled is None or (type(reconciled) is int and reconciled > 0))
    old = root / pilot.FILE
    check(old.is_file() and not old.is_symlink())
    with contextlib.closing(sqlite3.connect(old.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            "select reserved,estimate,recording,revision,prior from pilot"
        ).fetchall()
        check(len(rows) == 1)
        hold, spent, recording, previous_revision, previous_prior = rows[0]
        check(hold == pilot.HOLD and type(spent) is int and 0 < spent <= hold)
        check(isinstance(recording, str) and re.fullmatch("[0-9a-f]{32}", recording))
    if reconciled is None:
        # Only the reviewed, settled first experiment used the $99 admission
        # placeholder. Never discount an unrelated prior total.
        check(
            type(previous_prior) is int
            and pilot.FLOOR <= previous_prior <= pilot.CAP - hold
        )
        if (
            previous_revision == "5bc9765fb83845dafb4e999a30767858a90c0b30"
            and previous_prior == 99_000_000
            and spent == 101_256
        ):
            previous_prior = pilot.FLOOR
        reconciled = previous_prior + hold
    prior = max(pilot.FLOOR + hold, reconciled)
    check(studio.ROLES[CASES[0]][1] == studio.ROLES[CASES[1]][1])
    admit(root, FILE, revision, prior, CASES)


def reserve_field(root, revision):
    old = root / FILE
    archive = root / "synthetic.sqlite"
    for path in (old, archive):
        check(path.is_file() and not path.is_symlink())
    with contextlib.closing(sqlite3.connect(old.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        first, second = db.execute("select * from series order by rowid")
    check((first["scenario"], second["scenario"]) == CASES)
    check(first["state"] == "cutoff" and second["state"] == "reserved")
    check(second["recording"] is None and second["estimate"] is None)
    check(
        first["revision"] == second["revision"]
        and re.fullmatch("[a-f0-9]{40}", first["revision"])
    )
    check(first["reserved"] == second["reserved"] == pilot.HOLD)
    prior = first["prior"]
    check(
        type(prior) is int
        and prior == second["prior"]
        and prior >= pilot.FLOOR + pilot.HOLD
    )
    cases = tuple(case for case, _ in FIELD)
    with contextlib.closing(
        sqlite3.connect(archive.as_uri() + "?mode=ro", uri=True)
    ) as db:
        for key, meta in db.execute("select id,metadata from runs"):
            data = json.loads(meta)
            if data["source"] == "live_pair":
                check(data["case"] not in cases)
                if data["case"] == "brakes":
                    check(key == first["recording"])
    data = studio.get(archive, first["recording"], int(time.time()))
    check(
        data["case"] == "brakes"
        and data["language"] == "it"
        and data["source"] == "live_pair"
    )
    check(data["termination"] == "time_limit" and data["revision"] == first["revision"])
    check(data["scenario"][1] == studio.ROLES["brakes_full"][1])
    check(
        data["models"] == MODELS
        and len(data["reviews"]) == 1
        and estimate(data) == first["estimate"]
    )
    # Carry both old holds, even the unused one. Never reopen the old batch.
    admit(root, FIELD_FILE, revision, prior + 2 * pilot.HOLD, cases)


class BudgetDenied(ValueError):
    """The full batch does not fit under the cumulative cap."""


def admit(root, file, revision, prior, cases):
    check(re.fullmatch("[a-f0-9]{40}", revision))
    if prior + len(cases) * pilot.HOLD > pilot.CAP:
        raise BudgetDenied
    with pilot.ledger(root / file) as db:
        db.execute("""create table if not exists series(
            scenario text primary key, revision text not null, prior integer not null,
            reserved integer not null, state text not null, recording text unique, estimate integer)""")
        check(not db.execute("select 1 from series").fetchone())
        db.executemany(
            "insert into series values(?,?,?,?,'reserved',null,null)",
            [(case, revision, prior, pilot.HOLD) for case in cases],
        )


def status(root, file=FILE):
    with pilot.ledger(root / file) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("select * from series order by rowid")]


def estimate(data):
    return pilot.estimate(data, max_seconds=200)


def change(
    root, case, old, new, recording=None, cost=None, *, file=FILE, revision=None
):
    with pilot.ledger(root / file) as db:
        check(
            db.execute(
                """update series set state=?,recording=coalesce(recording,?),estimate=?,revision=coalesce(?,revision)
            where scenario=? and state=? and (recording is null or recording=?)""",
                (new, recording, cost, revision, case, old, recording),
            ).rowcount
            == 1
        )


async def launch(root, revision, reconciled=None):
    reserve(root, revision, reconciled)
    return await run_series(root, revision, FILE, [(case, "it") for case in CASES])


async def launch_field(root, revision):
    reserve_field(root, revision)
    return await run_series(root, revision, FIELD_FILE, FIELD)


FIELD_REVISION = "8a5087e2c9833c7c6cf173ed0ac55ab5171c60b5"


TAIL_REVISION = "9239329b44c7abf745f80c0d8103cea8f3f8be2c"


REMAINING_REVISION = "58fcd766eb0091bd5729887a94f20ba3d091b5f9"
SAMPLE_FILE = "studio-sample-v1.sqlite"
SAMPLE = tuple((name, spec[0]) for name, spec in studio.EVERYDAY.items())


def reserve_sample(root, revision):
    path = root / FIELD_FILE
    archive = root / "synthetic.sqlite"
    for source in (path, archive):
        check(source.is_file() and not source.is_symlink())
    with contextlib.closing(
        sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.row_factory = sqlite3.Row
        rows = list(db.execute("select * from series order by rowid"))
    check([row["scenario"] for row in rows] == [case for case, _ in FIELD])
    prior = rows[0]["prior"]
    check(type(prior) is int and prior >= pilot.FLOOR + 3 * pilot.HOLD)
    revisions = (FIELD_REVISION, TAIL_REVISION) + (REMAINING_REVISION,) * 3
    for i, (row, job, rev) in enumerate(zip(rows, FIELD, revisions, strict=True)):
        check(
            row["revision"] == rev
            and row["prior"] == prior
            and row["reserved"] == pilot.HOLD
        )
        if i < 2:
            check(row["state"] == "captured" and row["estimate"] is None)
            verify_unresolved(archive, row, job)
        else:
            check(row["state"] == "received")
            data = studio.get(archive, row["recording"], int(time.time()))
            check(
                data["revision"] == rev
                and data["source"] == "live_pair"
                and data["models"] == MODELS
            )
            check(
                (data["case"], data["language"]) == job
                and data["termination"] in ("silence", "farewell")
            )
            check(
                len(data["reviews"]) == 1
                and data["reviews"][0]["model"] == review.MODEL
                and estimate(data) == row["estimate"]
            )
    for record in studio.listing(archive, int(time.time())):
        check(record["source"] != "live_pair" or record["case"] not in studio.EVERYDAY)
    # No release of previous reservations, including both unresolved assessments.
    admit(
        root,
        SAMPLE_FILE,
        revision,
        prior + len(rows) * pilot.HOLD,
        tuple(studio.EVERYDAY),
    )


async def launch_sample(root, revision):
    reserve_sample(root, revision)
    return await run_series(root, revision, SAMPLE_FILE, SAMPLE)


def verify_unresolved(archive, row, job):
    data = studio.get(archive, row["recording"], int(time.time()))
    check(
        data["revision"] == row["revision"]
        and data["source"] == "live_pair"
        and data["models"] == MODELS
    )
    check((data["case"], data["language"]) == job and data["termination"] == "farewell")
    check(
        set(data["seconds"]) == {"0", "1"}
        and all(
            type(v) in (float, int) and 0 < v <= 200 for v in data["seconds"].values()
        )
    )
    (assessment,) = data["reviews"]
    check(
        assessment["model"] == review.MODEL
        and assessment["peer"]["state"] == "complete"
        and assessment["owner"]["state"] == "pending"
    )


async def launch_tail(root, revision):
    return await transfer_unused(root, revision, (FIELD_REVISION,))


async def launch_remaining(root, revision):
    return await transfer_unused(root, revision, (FIELD_REVISION, TAIL_REVISION))


async def transfer_unused(root, revision, history):
    # A previous admission transfers all untouched rows to its revision.
    count = len(history)
    path = root / FIELD_FILE
    archive = root / "synthetic.sqlite"
    check(path.is_file() and archive.is_file())
    check(re.fullmatch("[a-f0-9]{40}", revision) and revision not in history)
    jobs = FIELD[count:]
    with pilot.ledger(path) as db:
        db.row_factory = sqlite3.Row
        rows = list(db.execute("select * from series order by rowid"))
        check([r["scenario"] for r in rows] == [case for case, _ in FIELD])
        first = rows[0]
        prior = first["prior"]
        check(
            type(prior) is int
            and pilot.FLOOR + 3 * pilot.HOLD
            <= prior
            <= pilot.CAP - len(rows) * pilot.HOLD
        )
        for i, row in enumerate(rows):
            check(
                row["revision"] == history[min(i, count - 1)]
                and row["prior"] == prior
                and row["reserved"] == pilot.HOLD
                and row["estimate"] is None
            )
        check(
            all(
                row["state"] == "reserved" and row["recording"] is None
                for row in rows[count:]
            )
        )
        for row, job in zip(rows[:count], FIELD[:count], strict=True):
            check(row["state"] == "captured")
            verify_unresolved(archive, row, job)
        for record in studio.listing(archive, int(time.time())):
            check(record["source"] != "live_pair" or record["case"] not in dict(jobs))
        check(
            db.execute(
                "update series set revision=? where state='reserved'", (revision,)
            ).rowcount
            == len(jobs)
        )
    return await run_series(root, revision, FIELD_FILE, jobs)


async def run_series(root, revision, file, jobs, *, progress=False, checkpoint=None):
    archive = root / "synthetic.sqlite"
    credential = pilot.credential()
    for case, language in jobs:
        if checkpoint:
            checkpoint("claim")
        change(root, case, "reserved", "started", file=file, revision=revision)
        if progress or __name__ == "__main__":
            print(f"Starting {case} ({language})", flush=True)

        def link(recording, case=case):
            change(root, case, "started", "captured", recording, file=file)
            signal = review.metrics(studio.get(archive, recording, int(time.time())))
            check(signal["caller_active_ms"] and signal["secretary_active_ms"])

        recording = await transport.run(
            archive,
            revision,
            case,
            language,
            MODELS,
            credential,
            on_capture=link,
            **({"checkpoint": checkpoint} if checkpoint else {}),
        )
        if checkpoint:
            checkpoint("settle")
        data = studio.get(archive, recording, int(time.time()))
        check(
            data["source"] == "live_pair"
            and data["case"] == case
            and data["revision"] == revision
        )
        check(
            data["language"] == language
            and data["models"] == MODELS
            and len(data["reviews"]) == 1
        )
        cost = estimate(data)
        stop = data["termination"] not in ("farewell", "silence")
        change(
            root,
            case,
            "captured",
            "cutoff" if stop else "received",
            recording,
            cost,
            file=file,
        )
        if stop:
            break
    return status(root, file)


if __name__ == "__main__":
    try:
        check(os.getuid() != 0 and len(sys.argv) in (2, 3))
        revision = (base / "revision").read_text().strip()
        root = Path("/var/lib/cs-studio")
        if sys.argv[1:] == ["approved-sample"]:
            task = launch_sample(root, revision)
        elif sys.argv[1:] == ["approved-remaining"]:
            print(
                "Two earlier assessments unresolved. Both holds retained.", flush=True
            )
            task = launch_remaining(root, revision)
        elif sys.argv[1:] == ["approved-tail"]:
            print(
                "Earlier workshop assessment remains unresolved. Full hold retained.",
                flush=True,
            )
            task = launch_tail(root, revision)
        elif sys.argv[1:] == ["approved-field"]:
            task = launch_field(root, revision)
        else:
            check(sys.argv[1] == "approved-workshops")
            task = launch(
                root, revision, dollars(sys.argv[2]) if len(sys.argv) == 3 else None
            )
        rows = asyncio.run(task)
        print(json.dumps(rows), flush=True)
        if any(row["state"] == "cutoff" for row in rows):
            pending = sum(row["state"] == "reserved" for row in rows)
            sys.exit(f"Recording cut off. Unstarted scenarios: {pending}. No retry.")
    except BudgetDenied:
        sys.exit(
            "Insufficient room under the cumulative $100 cap. No API requests sent. Do not retry."
        )
    except Exception:  # noqa: BLE001
        sys.exit(
            "Workshop series stopped. Keep reservations and check the archive and project usage. No retry."
        )
