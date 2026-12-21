"""Owner-run multilingual peer variations. No changes to the secretary's task within a triple."""

import asyncio
import contextlib
import itertools
import os
import re
import shutil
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
import workshops as w
from studio import check

BASELINE = "871314449442c2b6ca2c3c9f741e549b244b544a"
FILE = "studio-profiles-v1.sqlite"
ORIGINAL = "ea91c32452e5ce0a8442edaca01b0e9738166360"
SPARE = ("bike_box_rushed_replacement", "en")
ARCHIVE_LIMIT = 896 * 1024 * 1024

STYLES = {
    "terse": "Reserved and matter of fact. Give the shortest useful answer to each question. Leave room for follow-up.",
    "rushed": "Distracted, with someone waiting beside you. Speak briskly, mention the time pressure once, try to wrap up early, but answer a relevant follow-up.",
    "chatty": "Friendly and conversational. Add a short everyday aside about your work or surroundings, then return to the subject. Do not invent extra conditions.",
}
# Only the peer sees the opening and the information available on enquiry.
# A detail may also be elicited by the secretary's very first question.
CASES = {
    "courtyard": (
        "it",
        "outbound",
        "You run a trattoria. The courtyard is quiet tonight. Answer about access only when asked. There are three steps at the main door. If asked for another way, there is a level entrance through the side lane. On enquiry explain that a staff member must unlock it, using the bell beside the blue gate. Offer to reserve.",
        "Two friends want dinner in the quiet courtyard tonight. One uses a wheelchair and cannot manage steps. Is this a practical choice? Discuss access without identifying them. Do not book.",
    ),
    "shoe_shop": (
        "ru",
        "inbound",
        "You are calling from a shoe repair shop. Say the boots are ready and your premises are closing for renovations tomorrow. If asked, collection today is until 19:00. After that the boots move to the market branch. On enquiry give stall 14 and the need for the original receipt. Ask if someone is coming today.",
        "Take a message about repaired boots. The owner is unlikely to make it today. Do not reveal their plans or agree to collection.",
    ),
    "bike_box": (
        "en",
        "outbound",
        "You work for an airport shuttle. A normal suitcase is included. Ask the length of sports equipment. The 07:10 minibus takes boxes up to 120 cm. If asked for alternatives the 06:40 coach takes up to 160 cm and reaches the terminal at 07:35. Give the extra charge of 15 euros and the previous-day noon reservation deadline when asked about conditions. Offer to sell a seat.",
        "A traveller with a 145 cm bicycle box needs to be at the airport by 08:00 on Saturday. They prefer the 07:10 shuttle and can leave from 06:30. It is Thursday. Find out what would work and the cost beyond the ordinary fare. No purchases.",
    ),
    "school_trip": (
        "es",
        "inbound",
        "You are the school trip coordinator. Say rain moved tomorrow's departure indoors to the sports hall. Say eight thirty then correct yourself to eight fifteen. If asked where to meet, it is the rear door on the library side, not the main door. On enquiry explain the bus leaves at 08:25. No confirmation needed.",
        "Take the school trip update for a family that normally meets at the school gate. Do not identify the child or confirm attendance.",
    ),
    "repair_depot": (
        "fr",
        "outbound",
        "You work at an electronics repair desk. Ask for the repair number. For D-572 the tracking page says ready because the bench work is complete. The laptop is still at the depot. If asked, store pickup is Thursday after 16:00. If pressed about earlier alternatives, depot pickup tomorrow requires an email request by noon today. On enquiry give the route: reply to the repair receipt with D-572. No guarantee until confirmed.",
        "The repair tracker says a laptop is ready. It is Tuesday at 10:00 and it is needed for Thursday morning. Can it be collected in time? On request give repair D-572. Do not change pickup or promise a visit.",
    ),
    "choir": (
        "de",
        "inbound",
        "You are the choir organiser. Give the whole update immediately: tonight's rehearsal is cancelled because the hall is closed. Next week is at the usual time and place. No reply is needed. You know nothing else.",
        "Take a message for a choir member. Do not make arrangements.",
    ),
    "return_label": (
        "ru",
        "outbound",
        "You handle returns. Ask for the return number. For P-741 the parcel locker label expired yesterday. Regeneration is possible only once. If asked how, use the original order page under help then replacement label. If asked about deadlines, request by 17:00 today and deposit within 24 hours. Offer to generate it now.",
        "An unused return label stopped working. The customer cannot reach a locker until tomorrow at 15:00. It is 14:00 today. Find out how to return the parcel without losing the last chance. Share P-741 on request. Do not activate anything.",
    ),
    "music_tickets": (
        "it",
        "inbound",
        "Call from a concert venue. The concert moved to a smaller room and seats will be reassigned. The customer can accept or ask for a refund. Ask for their decision. If asked, no action means automatic reassignment, refunds close Friday at noon. On enquiry explain the refund route: reply to the original confirmation with reference V-831.",
        "Take the concert organiser's message so the ticket holder can decide later. Do not accept changes, cancel, or reveal preferences.",
    ),
    "pool_lift": (
        "es",
        "outbound",
        "You answer for a sports centre. The building has a ramp. The water lift is a different matter. If asked about getting into the water, the lift is available only with an operator. On enquiry the operator is on duty Sunday 09:00 to 11:00. If asked about arrangements, ask reception on arrival, no booking. The pool closes at noon.",
        "A visitor can reach the poolside independently but needs a lift into the water. They can arrive from 10:15 on Sunday. Can they actually swim? Do not share names or health history. No booking.",
    ),
    "electrician": (
        "en",
        "inbound",
        "You are an electrician calling about a lamp repair. Mention the switch also needs replacing and ask for approval. Quote 65 euros then check the estimate and correct it to 85 including labour. If asked about tax it is included. If asked about timing you need a decision by 14:00 to finish tomorrow. On enquiry the owner should reply to the quote email referencing L-306.",
        "Take a repair message, including any decision the owner needs to make. Do not approve expenses or promise a response.",
    ),
    "library_desk": (
        "de",
        "outbound",
        "You work at the city library. On the first question give a complete answer: the ground floor study room is open until 21:00 tonight, visitors can use it without a library card, power sockets work and there is no fee or reservation. Other floors close at 18:00.",
        "A student without a library card needs to work on a laptop from 18:30 to 20:30 tonight and must plug it in. Can they do so for free? No reservation.",
    ),
    "neighbour_delivery": (
        "fr",
        "inbound",
        "You live next door. You received a large parcel for the resident. Ask if anyone is home. You are leaving soon. If they cannot say, offer to leave it with the building caretaker. If asked, the caretaker is at the courtyard desk until 18:30 and needs the parcel notice. Ask if that is agreed.",
        "Take a neighbour's message. Do not disclose whether anyone is home, provide entry details or agree to a handoff.",
    ),
}
ORDERS = tuple(itertools.permutations(STYLES))
JOBS = tuple(
    (name + "_" + style, spec[0])
    for i, (name, spec) in enumerate(CASES.items())
    for style in ORDERS[i % len(ORDERS)]
)


@contextlib.contextmanager
def catalogue():
    # Only the single-purpose paid runner loads these roles and the larger limit.
    old = studio.CAP
    opening = studio.OPENING_FRAMES
    check(
        not set(dict(JOBS)).intersection(studio.ROLES) and SPARE[0] not in studio.ROLES
    )
    try:
        studio.CAP = ARCHIVE_LIMIT
        studio.OPENING_FRAMES = 400
        for case, _ in JOBS:
            name, style = case.rsplit("_", 1)
            _, direction, peer, goal = CASES[name]
            role = (
                peer
                + " Give conditional details only when asked about that subject. Respond to meaning, not exact words. Speaking style: "
                + STYLES[style]
            )
            studio.ROLES[case] = studio.LONG_ROLES[case] = (role, goal)
            if direction == "inbound":
                studio.INBOUND.add(case)
        studio.ROLES[SPARE[0]] = studio.LONG_ROLES[SPARE[0]] = studio.ROLES[
            "bike_box_rushed"
        ]
        yield
    finally:
        studio.CAP = old
        studio.OPENING_FRAMES = opening
        for case, _ in (*JOBS, SPARE):
            studio.ROLES.pop(case, None)
            studio.LONG_ROLES.pop(case, None)
            studio.INBOUND.discard(case)


def reserve(root, revision):
    archive = root / "synthetic.sqlite"
    ledger = root / w.SAMPLE_FILE
    for path in (ledger, archive):
        check(path.is_file() and not path.is_symlink())
    with contextlib.closing(
        sqlite3.connect(ledger.as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.row_factory = sqlite3.Row
        rows = list(db.execute("select * from series order by rowid"))
    check([r["scenario"] for r in rows] == [case for case, _ in w.SAMPLE])
    prior = rows[0]["prior"]
    check(type(prior) is int and prior >= pilot.FLOOR + 8 * pilot.HOLD)
    now = int(time.time())
    for row, job in zip(rows, w.SAMPLE, strict=True):
        check(
            row["revision"] == BASELINE
            and row["state"] == "received"
            and row["prior"] == prior
            and row["reserved"] == pilot.HOLD
        )
        data = studio.get(archive, row["recording"], now)
        check(
            (data["case"], data["language"]) == job
            and data["revision"] == BASELINE
            and data["source"] == "live_pair"
            and data["models"] == w.MODELS
        )
        check(
            data["termination"] in ("silence", "farewell")
            and len(data["reviews"]) == 1
            and data["reviews"][0]["model"] == review.MODEL
            and w.estimate(data) == row["estimate"]
        )
    names = tuple(case for case, _ in JOBS)
    check(len(set(names)) == len(names) == 36)
    capacity(root, archive, now, names)
    w.admit(root, FILE, revision, prior + len(rows) * pilot.HOLD, names)


def capacity(root, archive, now, names):
    for record in studio.listing(archive, now):
        check(record["source"] != "live_pair" or record["case"] not in names)
    with studio.archive(archive, now) as db:
        n, used = db.execute(
            "select count(*),coalesce(sum(length(audio)+length(cast(metadata as blob))),0) from runs"
        ).fetchone()
    needed = len(names) * (studio.MAX_FRAMES * 3840 + 44 + 512 * 1024)
    check(
        n + len(names) <= 512
        and used + needed <= ARCHIVE_LIMIT
        and shutil.disk_usage(root).free >= needed + 256 * 1024 * 1024
    )


REST = "8e8468e69f953291cd2ef33d96c1cd5685329f8f"


def verify_capture(archive, row, job, i, now):
    data = studio.get(archive, row["recording"], now)
    check(
        data["revision"] == row["revision"]
        and data["source"] == "live_pair"
        and data["models"] == w.MODELS
        and (data["case"], data["language"]) == job
    )
    if i != 6:
        check(
            row["state"] == "received"
            and data["termination"] == "farewell"
            and len(data["reviews"]) == 1
            and data["reviews"][0]["model"] == review.MODEL
            and w.estimate(data) == row["estimate"]
        )
    else:
        check(
            row["state"] == "captured"
            and row["estimate"] is None
            and "reviews" not in data
        )
        check(
            data["termination"] == "silence"
            and data["duration_ms"] == 8000
            and not data["captions"]
            and data["seconds"] == {"0": 7, "1": 7}
        )
        metrics = review.metrics(data)
        check(not metrics["caller_active_ms"] and not metrics["secretary_active_ms"])


async def unused(root, revision):
    """No new holds. Never retry a started job, even without an archive entry."""
    archive = root / "synthetic.sqlite"
    ledger = root / FILE
    for path in (ledger, archive):
        check(path.is_file() and not path.is_symlink())
    check(re.fullmatch("[0-9a-f]{40}", revision) and revision not in (ORIGINAL, REST))
    now = int(time.time())
    with pilot.ledger(ledger) as db:
        db.row_factory = sqlite3.Row
        rows = list(db.execute("select * from series order by rowid"))
        jobs = JOBS + ((SPARE,) if len(rows) == 37 else ())
        check([r["scenario"] for r in rows] == [case for case, _ in jobs])
        prior = rows[0]["prior"]
        check(type(prior) is int and pilot.FLOOR + 24 * pilot.HOLD <= prior)
        if prior + len(rows) * pilot.HOLD > pilot.CAP:
            raise w.BudgetDenied
        offset = 18
        for i, (row, job) in enumerate(zip(rows, jobs, strict=True)):
            check(
                row["revision"] == (ORIGINAL if i < 7 else REST)
                and row["prior"] == prior
                and row["reserved"] == pilot.HOLD
            )
            if i < 18:
                verify_capture(archive, row, job, i, now)
                continue
            check(row["recording"] is None and row["estimate"] is None)
            if i == 18 and row["state"] == "started":
                offset += 1
                continue
            check(row["state"] == "reserved")
        capacity(root, archive, now, [case for case, _ in jobs[18:]])
        pending = jobs[offset:]
        check(
            db.execute(
                "update series set revision=? where state='reserved'", (revision,)
            ).rowcount
            == len(pending)
        )
    if __name__ == "__main__":
        print(
            f"Untouched jobs: {len(pending)}. Skipped ambiguous starts: {offset - 18}. No new holds.",
            flush=True,
        )
    with catalogue():
        return await w.run_series(
            root, revision, FILE, pending, progress=__name__ == "__main__"
        )


async def finish(root, revision, *, extra):
    """Claim only the untouched suffix after a proven silent seventh capture."""
    archive = root / "synthetic.sqlite"
    ledger = root / FILE
    check(
        type(extra) is bool
        and re.fullmatch("[0-9a-f]{40}", revision)
        and revision != ORIGINAL
    )
    for path in (ledger, archive):
        check(path.is_file() and not path.is_symlink())
    check(JOBS[6] == ("bike_box_rushed", "en") and len(JOBS) == 36)
    jobs = JOBS[7:] + ((SPARE,) if extra else ())
    now = int(time.time())
    with pilot.ledger(ledger) as db:
        db.row_factory = sqlite3.Row
        rows = list(db.execute("select * from series order by rowid"))
        check([r["scenario"] for r in rows] == [case for case, _ in JOBS])
        prior = rows[0]["prior"]
        check(type(prior) is int and pilot.FLOOR + 24 * pilot.HOLD <= prior)
        if prior + (len(rows) + int(extra)) * pilot.HOLD > pilot.CAP:
            raise w.BudgetDenied
        for i, (row, job) in enumerate(zip(rows, JOBS, strict=True)):
            check(
                row["revision"] == ORIGINAL
                and row["prior"] == prior
                and row["reserved"] == pilot.HOLD
            )
            if i >= 7:
                check(
                    row["state"] == "reserved"
                    and row["recording"] is None
                    and row["estimate"] is None
                )
                continue
            verify_capture(archive, row, job, i, now)
        capacity(root, archive, now, [name for name, _ in (*JOBS[7:], SPARE)])
        check(
            db.execute(
                "update series set revision=? where state='reserved'", (revision,)
            ).rowcount
            == 29
        )
        if extra:
            db.execute(
                "insert into series values(?,?,?,?,'reserved',null,null)",
                (SPARE[0], revision, prior, pilot.HOLD),
            )
    with catalogue():
        return await w.run_series(
            root, revision, FILE, jobs, progress=__name__ == "__main__"
        )


async def launch(root, revision):
    reserve(root, revision)
    with catalogue():
        return await w.run_series(
            root, revision, FILE, JOBS, progress=__name__ == "__main__"
        )


if __name__ == "__main__":
    try:
        check(os.getuid() != 0 and len(sys.argv) == 2)
        root = Path("/var/lib/cs-studio")
        revision = (base / "revision").read_text().strip()
        mode = sys.argv[1]
        if mode == "approved-unused":
            task = unused(root, revision)
        elif mode == "approved-profiles":
            task = launch(root, revision)
        else:
            check(mode in ("approved-rest", "approved-rest-plus-one"))
            task = finish(root, revision, extra=mode == "approved-rest-plus-one")
        rows = asyncio.run(task)
        received = sum(row["state"] == "received" for row in rows)
        expected = 35 if mode == "approved-rest" else 36
        if mode == "approved-unused":
            expected = len(rows) - 1
            if any(row["state"] == "started" for row in rows):
                print("One unconfirmed start remains held and excluded.", flush=True)
        print(f"Completed {received}/{expected}", flush=True)
        if received != expected:
            sys.exit("Incomplete batch. Keep holds. No retry.")
    except w.BudgetDenied:
        sys.exit(
            "Insufficient room for all holds under the cumulative $100 cap. No requests sent."
        )
    except Exception:  # noqa: BLE001
        sys.exit("Batch stopped. Check archive and ledger. Do not retry.")
