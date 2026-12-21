"""One owner-confirmed comparison. No resumption, no admission from worker updates."""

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
MODELS = ["gpt-live-1.2"] * 2


def dollars(value):
    match = re.fullmatch(r"([0-9]{1,2})[.,]([0-9]{2})", value)
    check(match)
    amount = int(match[1]) * 1_000_000 + int(match[2]) * 10_000
    check(0 < amount <= pilot.CAP - len(CASES) * pilot.HOLD)
    return amount


def reserve(root, revision, reconciled):
    check(re.fullmatch("[a-f0-9]{40}", revision))
    check(type(reconciled) is int and reconciled > 0)
    # The operator attests the new all-project total, not a delta against the
    # historical $99 placeholder. Retain the full old pilot hold in our floor.
    old = root / pilot.FILE
    check(old.is_file() and not old.is_symlink())
    with contextlib.closing(sqlite3.connect(old.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("select reserved,estimate,recording from pilot").fetchall()
        check(len(rows) == 1)
        hold, spent, recording = rows[0]
        check(hold == pilot.HOLD and type(spent) is int and 0 < spent <= hold)
        check(isinstance(recording, str) and re.fullmatch("[0-9a-f]{32}", recording))
    prior = max(pilot.FLOOR + hold, reconciled)
    check(prior + len(CASES) * pilot.HOLD <= pilot.CAP)
    check(studio.ROLES[CASES[0]][1] == studio.ROLES[CASES[1]][1])
    with pilot.ledger(root / FILE) as db:
        db.execute("""create table if not exists series(
            scenario text primary key, revision text not null, prior integer not null,
            reserved integer not null, state text not null, recording text unique, estimate integer)""")
        check(not db.execute("select 1 from series").fetchone())
        db.executemany(
            "insert into series values(?,?,?,?,'reserved',null,null)",
            [(case, revision, prior, pilot.HOLD) for case in CASES],
        )


def status(root):
    with pilot.ledger(root / FILE) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("select * from series order by rowid")]


def estimate(data):
    return pilot.estimate(data, max_seconds=200)


def change(root, case, old, new, recording=None, cost=None):
    with pilot.ledger(root / FILE) as db:
        check(
            db.execute(
                """update series set state=?,recording=coalesce(recording,?),estimate=?
            where scenario=? and state=? and (recording is null or recording=?)""",
                (new, recording, cost, case, old, recording),
            ).rowcount
            == 1
        )


async def launch(root, revision, reconciled):
    reserve(root, revision, reconciled)
    archive = root / "synthetic.sqlite"
    credential = pilot.credential()
    for case in CASES:
        change(root, case, "reserved", "started")

        def link(recording, case=case):
            change(root, case, "started", "captured", recording)
            signal = review.metrics(studio.get(archive, recording, int(time.time())))
            check(signal["caller_active_ms"] and signal["secretary_active_ms"])

        recording = await transport.run(
            archive, revision, case, "it", MODELS, credential, on_capture=link
        )
        data = studio.get(archive, recording, int(time.time()))
        check(
            data["source"] == "live_pair"
            and data["case"] == case
            and data["revision"] == revision
        )
        check(
            data["language"] == "it"
            and data["models"] == MODELS
            and len(data["reviews"]) == 1
        )
        cost = estimate(data)
        stop = data["termination"] not in ("farewell", "silence")
        change(
            root, case, "captured", "cutoff" if stop else "received", recording, cost
        )
        if stop:
            break
    return status(root)


if __name__ == "__main__":
    try:
        check(
            os.getuid() != 0
            and len(sys.argv) == 3
            and sys.argv[1] == "approved-workshops"
        )
        revision = (base / "revision").read_text().strip()
        print(
            json.dumps(
                asyncio.run(
                    launch(Path("/var/lib/cs-studio"), revision, dollars(sys.argv[2]))
                )
            )
        )
    except Exception:  # noqa: BLE001
        sys.exit(
            "Workshop series stopped. Keep reservations and check the archive and project usage. No retry."
        )
