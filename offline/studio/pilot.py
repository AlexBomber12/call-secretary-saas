"""One operator-admitted synthetic experiment. No retry or release on uncertainty."""

import asyncio
import contextlib
import json
import math
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    sys.path[:0] = [str(base), str(base / "ws.whl")]

import studio
import transport
from studio import check

FILE = "studio-pilot-v1.sqlite"
FLOOR = 33_198_358  # previous conservative campaign ceiling, micro-USD
HOLD = 1_000_000
CAP = 100_000_000


@contextlib.contextmanager
def ledger(path):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        check(os.fstat(fd).st_mode & 0o077 == 0)
    finally:
        os.close(fd)
    with contextlib.closing(sqlite3.connect(path)) as c:
        c.execute("pragma synchronous=FULL")
        with c:
            c.execute("begin immediate")
            yield c


def reserve(path, revision, prior):
    check(re.fullmatch("[a-f0-9]{40}", revision))
    check(type(prior) is int and FLOOR <= prior <= CAP - HOLD)
    with ledger(path) as c:
        c.execute(
            "create table if not exists pilot(id integer primary key check(id=1),revision text,prior integer,reserved integer,estimate integer,recording text)"
        )
        check(not c.execute("select 1 from pilot").fetchone())
        c.execute(
            "insert into pilot values(1,?,?,?,null,null)", (revision, prior, HOLD)
        )


def status(path):
    with ledger(path) as c:
        prior, reserved, cost, key = c.execute(
            "select prior,reserved,estimate,recording from pilot where id=1"
        ).fetchone()
    return {
        "state": "held" if cost is None else "receipts_received",
        "prior_micros": prior,
        "reserved_micros": reserved,
        "estimated_micros": cost,
        "recording": key,
    }


def estimate(data, *, max_seconds=90):
    # Round up each second. Double all Astra input for the audio multiplier.
    seconds = data["seconds"]
    check(set(seconds) == {"0", "1"})
    total = 0
    for value in seconds.values():
        check(type(value) in (float, int) and 0 < value <= max_seconds)
        total += math.ceil(math.ceil(value) * 50000 / 60)
    for view in ("peer", "owner"):
        item = data["reviews"][0][view]
        check(item["state"] == "complete")
        incoming, outgoing = (
            item["usage"][k] for k in ("input_tokens", "output_tokens")
        )
        check(type(incoming) is int and 0 < incoming <= 16000)
        check(type(outgoing) is int and 0 < outgoing <= 2000)
        total += 16 * incoming + 40 * outgoing
    check(0 < total <= HOLD)
    return total


def credential():
    value = (
        (Path(os.environ["CREDENTIALS_DIRECTORY"]) / "cs-lab-openai")
        .read_text("ascii")
        .strip()
    )
    check(re.fullmatch(r"sk-[A-Za-z0-9_-]{16,512}", value))
    return value


async def launch(root, revision, prior):
    path = root / FILE
    archive = root / "synthetic.sqlite"
    reserve(path, revision, prior)

    def link(recording):
        with ledger(path) as c:
            check(
                c.execute(
                    "update pilot set recording=? where id=1 and recording is null",
                    (recording,),
                ).rowcount
                == 1
            )

    recording = await transport.run(
        archive,
        revision,
        "garage",
        "it",
        ["gpt-live-1.2"] * 2,
        credential(),
        on_capture=link,
    )
    data = studio.get(archive, recording, int(time.time()))
    check(data["revision"] == revision and data["source"] == "live_pair")
    cost = estimate(data)
    with ledger(path) as c:
        check(
            c.execute(
                "update pilot set estimate=? where recording=? and id=1 and estimate is null",
                (cost, recording),
            ).rowcount
            == 1
        )
    return status(path)


if __name__ == "__main__":
    try:
        check(
            os.getuid() != 0
            and len(sys.argv) == 3
            and sys.argv[1] == "approved-one-pair"
        )
        revision = (base / "revision").read_text().strip()
        print(
            json.dumps(
                asyncio.run(
                    launch(Path("/var/lib/cs-studio"), revision, int(sys.argv[2]))
                )
            )
        )
    except Exception:  # noqa: BLE001
        sys.exit(
            "Stopped. Inspect reservation and usage before any further experiment."
        )
