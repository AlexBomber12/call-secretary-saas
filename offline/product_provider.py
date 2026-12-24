"""One owner-admitted product attempt. No provider access on import."""

import asyncio
import io
import wave
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "checks"), str(HERE / "studio")]
from product_broker import (
    BLIND, BLIND_RUNS, OBSERVE, PREPARE_RUNS, control,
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


OBSERVER = "gpt-6.1-terra"
CONTEXT = ("context-medium", "context-low", *BLIND)


def review_case(row):
    name = row["scenario"].rsplit("_", 1)[0]
    if row.get("experiment") in BLIND_RUNS:
        from holdout import CASES
        lang, direction, role, goal, criteria = CASES[name]
        return lang, direction, role, goal + " Evaluation criteria: " + criteria
    return profiles.CASES[name]


def holdout_rows(mode):
    from holdout import CASES
    from live_phone import setup
    offset = 6 * (BLIND.index(mode) % 2)
    cases = list(CASES.items())[offset:offset + 6]
    for i, (name, (lang, direction, role, goal, _)) in enumerate(cases):
        style = tuple(profiles.STYLES)[i % 3]
        persona = role + " Give conditional details only on relevant enquiry. " + profiles.STYLES[style]
        row = dict(scenario=name + "_" + style, style=style, lang=lang, direction=direction,
                   caller=setup(profiles.studio.LANGUAGES[lang], direction, persona),
                   product=dict(language=lang), profile="gpt-live-1.2")
        if direction == "outbound":
            row["product"]["title"] = goal
        yield row
        yield row


def schedule():
    mode = os.getenv("CS_LIVE_AB")
    require(mode in (None, "1", "goals", "sufficiency", "native", "turns", "timing", *CONTEXT))
    goals = mode in ("goals", "sufficiency", "native", "turns", "timing", *CONTEXT)
    rows = list(
        holdout_rows(mode) if mode in BLIND else product_compare.plan(
            True, selection=product_compare.GOALS if goals else product_compare.PILOT
        )
    )
    if mode:
        experiment = (
            mode + "-v1" if mode in CONTEXT else
            "timing-v1" if mode == "timing" else
            "turns-v1" if mode == "turns" else
            "native-v1"
            if mode == "native"
            else "sufficiency-v1"
            if mode == "sufficiency"
            else "goals-v1"
            if goals
            else "initiative-v1"
        )
        paired = []
        for n in range(0, len(rows), 2):
            a, b = rows[n : n + 2]
            require(
                a["scenario"] == b["scenario"]
                and a["product"] == b["product"]
                and a["caller"] == b["caller"]
            )
            order = "AB" if n % 4 == 0 else "BA"
            if mode in BLIND:
                # A fixed permutation per block, independent of grades and history.
                ranks = sorted(range(6), key=lambda k: hashlib.sha256(f"{mode}/{k}/order".encode()).digest())
                order = "AB" if n // 2 in ranks[:3] else "BA"
            if mode == "turns":
                order = {"shoe_shop_rushed":"ABC", "pool_lift_chatty":"BCA",
                         "electrician_terse":"CAB", "repair_depot_rushed":"CBA"}.get(a["scenario"], "")
            for arm in order:
                identity = hashlib.sha256(
                    f"{experiment}/{a['scenario']}/{arm}".encode()
                ).hexdigest()[:20]
                paired.append(
                    dict(
                        a,
                        id=identity,
                        profile="gpt-live-1.2",
                        arm=arm,
                        experiment=experiment,
                    )
                )
        rows = paired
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


def summary_request(body, *, turns=False):
    require(
        set(body)
        == {"model", "store", "max_output_tokens", "reasoning", "instructions", "input"}
    )
    require(
        body["model"] == ("gpt-6.3-astra" if turns else "gpt-6-luna")
        and body["store"] is False
        and body["max_output_tokens"] == (1200 if turns else 400)
        and body["reasoning"] == {"effort": "low" if turns else "none"}
        and len(body["instructions"]) <= 1024
        and len(body["input"]) <= 16000
        and (not turns or len(body["input"].encode()) + len(body["instructions"].encode()) <= 9200)
    )


def record(path, value):
    save(path, json.dumps(value, ensure_ascii=False, allow_nan=False).encode())


def native_overflow(p, row, status):
    # Quarantine only the verified four-completion + fifth-start incident.
    if not (
        row.get("experiment") == "native-v1"
        and row.get("arm") == "B"
        and status.get("failure") == "ValueError"
        and status.get("phase") == "live"
        and status.get("location")
        == ["serve:295", "media:743", "read:616", "require:20"]
        and set(status.get("routes", [])) == {"caller", "live", "plan"}
        and set(status.get("receipts", {})) == {"caller"}
        and 0 < status["receipts"]["caller"]["seconds"] <= 150
        and not any(
            (p / name).exists()
            for name in ("summary.started", "result.json", "native-closed.json")
        )
        and len(list(p.glob("native-*.started"))) == 4
        and all((p / f"native-{n}.json").is_file() for n in range(1, 5))
    ):
        return False
    events = [
        json.loads(line) for line in (p / "events.jsonl").read_bytes().splitlines()
    ]
    times = [
        e["ms"]
        for e in events
        if e["leg"] == "live" and e["type"] == "session.delegation.created"
    ]
    return (
        len(times) == 5
        and times == sorted(times)
        and all(
            json.loads((p / f"native-{n}.started").read_bytes())["ms"] == times[n - 1]
            for n in range(1, 5)
        )
    )


def disconnected(row, status):
    return (
        row.get("experiment") in tuple(m + "-v1" for m in OBSERVE)
        and status.get("failure") == "ConnectionClosedError"
        and status.get("phase") in ("caller", "live")
        and status.get("routes") == ["caller", "live", "plan"]
        and status.get("receipts") == {}
    )


def missing_peer(d, row):
    status = json.loads((d / "status.json").read_bytes())
    return (
        row.get("experiment") in PREPARE_RUNS
        and status.get("phase") == "review"
        and status.get("failure") == "ValueError"
        and all((d / name).is_file() for name in (
            "result.json", "peer.started", "phone.wav", "summary.response.json"))
        and not any((d / name).exists() for name in ("peer.response.json", "peer.json"))
    )


class Provider:
    def __init__(self, key, out):
        self.key = key
        self.out = out
        self.configure_check({})

    def configure_check(self, row):
        from sufficiency import LUNA

        experiment, arm = row.get("experiment"), row.get("arm")
        self.disabled = control(experiment, arm)
        self.legacy = experiment in BLIND_RUNS and arm == "A" and not self.disabled
        self.model = OBSERVER if experiment in tuple(m + "-v1" for m in OBSERVE) else LUNA

    def check(self, n, snap):
        from sufficiency import assess

        require(not self.disabled)
        return assess(self.key, self.out, n, snap, legacy=self.legacy, model=self.model)

    def socket(self, kind):
        require(kind in ("caller", "live", "realtime"))
        save(self.out / (kind + ".started"), b"")
        return transport._voice(self.key, realtime=kind == "realtime")

    async def summary(self, body):
        from product_broker import astra_report

        summary_request(body, turns=astra_report(os.getenv("CS_LIVE_AB", "") + "-v1"))
        save(self.out / "summary.started", b"")
        if os.getenv("CS_LIVE_AB") in ("1", "goals", "sufficiency", "native", "turns", "timing", *CONTEXT):
            record(self.out / "summary.input.json", json.loads(body["input"]))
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

    def assess_partial(self, row):
        # Only the controller can admit a quarantined, synthetic recording.
        status = json.loads((self.out / "status.json").read_bytes())
        require(
            status["failure"]
            in {
                "report_language",
                "PhoneTimeLimit",
                "MissingFinalTranscript",
                "LiveCloseTimeout",
                "MediaInterrupted",
            }
            or native_overflow(self.out, row, status)
            or disconnected(row, status)
        )
        ms = status["partial_ms"]
        require(type(ms) is int and 0 < ms <= 119000 and ms % 20 == 0)
        require(
            not any(
                (self.out / name).exists()
                for name in (
                    "result.json",
                    "peer.started",
                    "owner.started",
                    "audio-review.json",
                )
            )
        )
        path = self.out / "partial.wav"
        require(not path.is_symlink() and path.stat().st_size == 44 + 96 * ms)
        with wave.open(str(path), "rb") as src:
            require(
                src.getparams()[:3] == (2, 2, 24000) and src.getnframes() == 24 * ms
            )
            pcm = src.readframes(24 * ms)
        require(len(pcm) == ms * 96)
        # Match the judge's 40 ms frame contract without modifying source evidence.
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setparams((2, 2, 24000, 0, "NONE", "NONE"))
            w.writeframes(pcm + (bytes(1920) if ms % 40 else b""))
        raw = buf.getvalue()
        data = dict(
            wav=raw,
            wav_sha256=hashlib.sha256(raw).hexdigest(),
            channels=["caller", "secretary"],
            duration_ms=ms + ms % 40,
            termination="interrupted",
            report=None,
        )
        stats = review.metrics(data)
        usable = bool(stats["caller_active_ms"] and stats["secretary_active_ms"])
        record(
            self.out / "audio-review.json",
            dict(
                source_ms=ms,
                sha256=data["wav_sha256"],
                usable=usable,
                reason=status["failure"],
            ),
        )
        if usable:
            self.assess(row, data)

    def unused_owner(self, row):
        require(missing_peer(self.out, row))
        require(not list(self.out.glob("owner.*")))
        result = json.loads((self.out / "result.json").read_bytes())
        require(result["row"] == row)
        require(set(result["receipts"]) == {"live", "caller", "summary"})
        data = dict(result["evidence"], wav=(self.out / "phone.wav").read_bytes())
        require(data["termination"] in ("silence", "time_limit") and data["report"])
        self.assess(row, data, owner_only=True)

    def assess(self, row, evidence, *, owner_only=False):
        lang, direction, role, goal = review_case(row)
        data = dict(
            evidence,
            scenario=(role, goal),
            language=lang,
            direction=direction,
        )
        require(data["termination"] in ("silence", "time_limit", "interrupted"))
        if data["termination"] == "interrupted":
            require(data["report"] is None)
        bodies = review.prepare(data, report=data["report"])
        for view in (("owner",) if owner_only else review.VIEWS):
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
    provider.configure_check(row)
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
            and sys.argv[2:] in ([], ["recovery-12"], ["audio-review"])
            and len(sys.argv) >= 2
            and 0 <= int(sys.argv[1]) < COUNT
        )
        import signal

        def stop(*_):
            raise SystemExit(1)

        signal.signal(signal.SIGTERM, stop)
        if sys.argv[2:] == ["audio-review"]:
            i = int(sys.argv[1])
            row = schedule()[i]
            for suffix in ("started", "uncertain"):
                require((ROOT / f"{i}.{suffix}").read_text() == row["id"])
            provider = Provider(profiles.pilot.credential(), ROOT / str(i))
            if row.get("experiment") in PREPARE_RUNS and (provider.out / "result.json").exists():
                provider.unused_owner(row)
            else:
                provider.assess_partial(row)
        else:
            worker(int(sys.argv[1]), recovery=len(sys.argv) == 3)
    except Exception as exc:
        raise SystemExit("Stopped without retry: " + type(exc).__name__) from None
