"""One owner-admitted product attempt. No provider access on import."""

import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "checks"), str(HERE / "studio")]
from product_broker import (
    Partial,
    Attempt,
    COUNT,
    CONFIRM,
    reservation,
    require,
    save,
    serve,
)
import product_compare
import profiles
import transport
import review

ROOT = Path("/var/lib/cs-product-v1")
RECOVERY = Path("/var/lib/cs-product-recovery-12")
WHEEL = "f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f"


def schedule():
    rows = list(product_compare.plan(True))
    require(len(rows) == COUNT == len({r["id"] for r in rows}))
    return rows


def admit(root, i, *, after_uncertain=False):
    held = json.loads((root / "reserved.json").read_bytes())
    prior = held["prior"]
    require(prior is None or type(prior) is int)
    require(held == reservation(CONFIRM if prior is None else prior))
    rows = schedule()
    if after_uncertain:
        require(1 <= i < COUNT)
        for n in range(i):
            finished = (root / f"{n}.complete").exists()
            require(finished != (root / f"{n}.uncertain").exists())
            for suffix in ("started", "complete" if finished else "uncertain"):
                marker = root / f"{n}.{suffix}"
                require(marker.is_file() and marker.read_text() == rows[n]["id"])
    else:
        require(0 <= i < COUNT and (i == 0 or (root / f"{i - 1}.complete").is_file()))
    row = rows[i]
    save(root / f"{i}.started", row["id"].encode())
    return row


def summary_request(body):
    require(
        set(body)
        == {"model", "store", "max_output_tokens", "reasoning", "instructions", "input"}
    )
    require(
        body["model"] == "gpt-6-luna"
        and body["store"] is False
        and body["max_output_tokens"] == 400
        and body["reasoning"] == {"effort": "none"}
        and len(body["instructions"]) <= 1024
        and len(body["input"]) <= 16000
    )


def record(path, value):
    save(path, json.dumps(value, ensure_ascii=False, allow_nan=False).encode())


class Provider:
    def __init__(self, key, out):
        self.key = key
        self.out = out

    def socket(self, kind):
        require(kind in ("caller", "live", "realtime"))
        save(self.out / (kind + ".started"), b"")
        return transport._voice(self.key, realtime=kind == "realtime")

    async def summary(self, body):
        summary_request(body)
        save(self.out / "summary.started", b"")
        response = await asyncio.to_thread(transport._responses, self.key, body)
        record(self.out / "summary.response.json", response)
        require(response["model"] == body["model"])
        return response

    async def persist(self, row, evidence, receipts):
        save(self.out / "phone.wav", evidence["wav"])
        record(
            self.out / "result.json",
            dict(
                row=row,
                receipts=receipts,
                evidence={k: v for k, v in evidence.items() if k != "wav"},
            ),
        )

    def assess(self, row, evidence):
        case = row["scenario"].rsplit("_", 1)[0]
        lang, direction, role, goal = profiles.CASES[case]
        data = dict(
            evidence,
            scenario=(role, goal),
            language=lang,
            direction=direction,
        )
        require(data["termination"] in ("silence", "time_limit"))
        bodies = review.prepare(data, report=data["report"])
        for view in review.VIEWS:
            save(self.out / (view + ".started"), b"")
            reply = transport.exchange(self.key, bodies[view])
            record(self.out / (view + ".response.json"), reply)
            answer = review.read(reply, data["duration_ms"])
            record(
                self.out / (view + ".json"),
                dict(answer=answer, completion=review.completion(data, answer)),
            )


def worker(i, *, recovery=False):
    root = RECOVERY if recovery else ROOT
    wheel = HERE / "ws.whl"
    require(hashlib.sha256(wheel.read_bytes()).hexdigest() == WHEEL)
    sys.path.insert(0, str(wheel))
    from websockets.asyncio.client import connect

    require(callable(connect))
    row = schedule()[i]
    require((root / f"{i}.started").read_text() == row["id"])
    out = root / str(i)
    save(out / "claimed", b"")
    provider = Provider(profiles.pilot.credential(), out)
    provider.partial = Partial(out)
    attempt = Attempt(row, provider)
    try:
        asyncio.run(serve(attempt, out / "socket/attempt.sock"))
        attempt.phase = "review"
        provider.assess(row, attempt.evidence)
        attempt.phase = "complete"
    except BaseException as exc:
        attempt.failure = attempt.failure or type(exc).__name__
        raise
    finally:
        provider.partial.close()
        record(
            out / "status.json",
            dict(
                routes=sorted(attempt.used),
                phase=attempt.phase,
                location=attempt.location,
                partial_ms=provider.partial.frames * 20,
                recent_event_types=attempt.events,
                failure=attempt.failure,
                receipts=attempt.receipts,
            ),
        )


if __name__ == "__main__":
    try:
        require(
            os.getuid() != 0
            and sys.argv[2:] in ([], ["recovery-12"])
            and len(sys.argv) >= 2
            and 0 <= int(sys.argv[1]) < COUNT
        )
        import signal

        def stop(*_):
            raise SystemExit(1)

        signal.signal(signal.SIGTERM, stop)
        worker(int(sys.argv[1]), recovery=len(sys.argv) == 3)
    except Exception as exc:
        raise SystemExit("Stopped without retry: " + type(exc).__name__) from None
