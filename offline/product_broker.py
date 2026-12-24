"""Single-attempt Unix relay. Only a host-side provider object can open upstream."""

import asyncio
import base64
import hashlib
import io
import json
import os
import wave

from product_link import Channel

HOLD = 2_500_000
COUNT = 12
CAP = 100_000_000


OBSERVE = ("observe1", "observe2")
PREPARE = ("prepare1", "prepare2")
PREPARE_RUNS = tuple(m + "-v1" for m in PREPARE)
BLIND = ("blind1", "blind2", *OBSERVE, *PREPARE)
BLIND_RUNS = tuple(mode + "-v1" for mode in BLIND)


def needs_plan(row):
    return (row.get("experiment") in PREPARE_RUNS and row["arm"] == "B"
            and row["direction"] == "outbound")


def control(experiment, arm):
    if experiment in PREPARE_RUNS:
        return True
    return experiment in ("observe1-v1", "observe2-v1") and arm == "A"


def quiet_arm(experiment, arm):
    return experiment in BLIND_RUNS or (experiment in ("context-medium-v1", "context-low-v1") and arm == "B")


def astra_report(experiment):
    return experiment in (*BLIND_RUNS, "turns-v1", "timing-v1", "context-low-v1", "context-medium-v1")


def require(ok):
    if not ok:
        raise ValueError("pilot invariant")


def save(path, data):
    with path.open("xb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    if os.name == "posix":
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


CONFIRM = "remaining-30.00"


def reservation(prior):
    held = COUNT * HOLD
    if prior == CONFIRM:
        require(held == 30_000_000 and held <= CAP)
        return dict(prior=None, held=held, owner_confirmed_remaining=held)
    require(type(prior) is int and 0 <= prior <= CAP - held)
    return dict(prior=prior, held=held)


def reserve(root, prior):
    save(root / "reserved.json", json.dumps(reservation(prior)).encode())


class Partial:
    """Host only. Every 20 ms packet is readable before either leg closes."""

    def __init__(self, root):
        self.frames = 0
        self.size = 0
        self.path = root / "partial.wav"
        self.audio = self.path.open("xb", buffering=0)
        try:
            self.log = (root / "partial.jsonl").open("xb", buffering=0)
            try:
                self.events = (root / "events.jsonl").open("xb", buffering=0)
            except BaseException:
                self.log.close()
                raise
        except BaseException:
            self.audio.close()
            raise
        self.wav = wave.open(self.audio, "wb")
        self.wav.setparams((2, 2, 24000, 0, "NONE", "NONE"))
        self.wav.writeframes(b"")

    def frame(self, pcm):
        require(len(pcm) == 1920 and self.frames < 6000)
        self.wav.writeframes(pcm)
        self.frames += 1

    def caption(self, leg, event):
        kind = event["type"]

        def label(value):
            if (
                isinstance(value, str)
                and value.isascii()
                and len(value) <= 80
                and value.replace(".", "").replace("_", "").replace("-", "").isalnum()
            ):
                return value
            return "unknown"

        if self.events.tell() < 4000000:
            row = dict(ms=self.frames * 20, leg=leg, type=label(kind))
            if kind == "session.instructions.appended":
                tag = event.get("client_event_id")
                prefix = "peer_decline_" if leg == "caller" else "secretary_decline_"
                if tag in {prefix + str(n) for n in range(1, 5)}:
                    row["declined"] = True
            if kind == "error" and isinstance(event.get("error"), dict):
                row["code"] = label(event["error"].get("code"))
            self.events.write((json.dumps(row) + "\n").encode())
        if kind not in (
            "session.input_transcript.delta",
            "session.output_transcript.delta",
            "response.output_audio_transcript.delta",
            "conversation.item.input_audio_transcription.delta",
            "conversation.item.input_audio_transcription.completed",
        ):
            return
        text = event.get("delta", event.get("transcript", ""))
        require(isinstance(text, str) and len(text) <= 16384)
        line = (
            json.dumps(
                dict(ms=self.frames * 20, leg=leg, event=kind, text=text),
                ensure_ascii=False,
            ).encode()
            + b"\n"
        )
        self.size += len(line)
        require(self.size <= 2097152)
        self.log.write(line)

    def verify(self, pcm):
        require(self.frames > 0)
        with wave.open(str(self.path), "rb") as staged:
            require(staged.getnframes() == 480 * self.frames)
            expected = staged.readframes(staged.getnframes())
        if self.frames % 2:
            expected += bytes(1920)
        require(pcm == expected)

    def close(self):
        self.wav.close()
        self.audio.close()
        self.log.close()
        self.events.close()


class Meter:
    def __init__(self):
        self.open = None
        self.responses = {}
        self.transcriptions = []
        self.interrupted = []
        self.vad = False

    def interrupt(self):
        self.vad = bool(self.open)

    def start(self, key):
        require(
            not self.open
            and key
            and key not in self.responses
            and len(self.responses) < 32
        )
        self.open = key
        self.vad = False

    def finish(self, response):
        require(self.open and response["id"] == self.open)
        details = response.get("status_details") or {}
        cut = (
            self.vad
            and response["status"] == "cancelled"
            and details.get("type") == "cancelled"
            and details.get("reason") == "turn_detected"
        )
        require(response["status"] == "completed" or cut)
        usage = response["usage"]
        require(
            isinstance(usage, dict)
            and all(
                type(usage.get(k)) is int and usage[k] >= 0
                for k in ("input_tokens", "output_tokens")
            )
        )
        if cut:
            self.interrupted.append(self.open)
        self.responses[self.open] = usage
        self.open = None

    def receipt(self):
        require(len(self.responses) > len(self.interrupted) and not self.open)
        return dict(
            responses=self.responses,
            transcriptions=self.transcriptions,
            interrupted=self.interrupted,
        )


class PeerBoundary:
    """Decline client work locally. Never dispatch or forward delegation payloads."""

    def __init__(self):
        self.ids = set()
        self.pending = set()

    def handle(self, kind, event):
        require(kind == "caller" and event["type"] == "session.delegation.created")
        delegation = event["delegation"]
        key = delegation["id"]
        require(
            isinstance(key, str)
            and 0 < len(key) <= 256
            and key.isascii()
            and key.isprintable()
            and key not in self.ids
            and len(self.ids) < 4
            and not delegation.get("response_id")
            and not delegation.get("video_frame_count")
        )
        self.ids.add(key)
        tag = f"peer_decline_{len(self.ids)}"
        self.pending.add(tag)
        return {
            "type": "session.instructions.append",
            "event_id": tag,
            "delegation_id": key,
            "content": "No external work was performed. Continue in your original telephone role using only information already available to you. Do not invent a result.",
        }


class MediaInterrupted(Exception):
    """The local phone leg closed after admission, before verified delivery."""


class MissingFinalTranscript(Exception):
    """Both legs settled, but the last Realtime transcription was blank."""


class PhoneTimeLimit(Exception):
    """The synthetic phone reached its full recording limit with a partial result."""


class LiveCloseTimeout(Exception):
    """Live failed to acknowledge an explicit close before the product deadline."""


class Attempt:
    def __init__(self, row, provider):
        self.location = []
        self.row = row
        self.provider = provider
        self.arm = {"gpt-live-1.2": "live", "gpt-realtime-2.1": "realtime"}[
            row["profile"]
        ]
        self.used = set()
        self.identities = set()
        self.receipts = {}
        self.done = asyncio.Event()
        self.failure = None
        self.events = {}
        self.partial = getattr(provider, "partial", None)
        self.phase = "start"
        self.evidence = None
        self.close_started = {}
        self.blank_final = False

    def phone_cutoff(self):
        return (
            self.partial is not None
            and self.partial.frames == 5950
            and len(self.identities) == 2
            and set(self.receipts) == {"caller"}
        )

    def close_overdue(self, now):
        return (
            self.arm == "live"
            and len(self.identities) == 2
            and set(self.receipts) == {"caller"}
            and "live" in self.close_started
            and now - self.close_started["live"] >= 7.5
        )

    def admit(self, kind):
        require(kind not in self.used and not self.done.is_set())
        if kind == "plan":
            require(not self.used)
        elif kind in ("caller", self.arm):
            require("plan" in self.used)
        elif kind == "summary":
            require({"caller", self.arm} <= self.used)
        elif kind in ("evidence", "rejected"):
            require(not self.used.intersection({"evidence", "rejected"}))
            require(set(self.receipts) == {"caller", self.arm, "summary"})
        else:
            raise ValueError("route")
        self.used.add(kind)

    async def serve(self, r, w):
        channel = Channel(r, w)
        try:
            async with asyncio.timeout(155):
                kind = await channel.recv()
                self.admit(kind)
                self.phase = kind
                if kind in (self.arm, "caller"):
                    await self.media(channel, kind)
                    return
                body = json.loads(await channel.recv())
                if kind == "plan":
                    require(body == {})
                    result = {**self.row, "capture_version": 1}
                elif kind == "summary":
                    turns = astra_report(self.row.get("experiment"))
                    require(
                        body["model"] == ("gpt-6.3-astra" if turns else "gpt-6-luna")
                        and body["store"] is False
                        and body["max_output_tokens"] == (1200 if turns else 400)
                        and len(body["input"]) <= 16000
                    )
                    context = json.loads(body["input"])
                    require(
                        context["report_language"] == "ru"
                        and context["question"] == self.row["product"].get("title")
                        and context["speech"]
                    )
                    if (
                        context["outcome"] == "partial"
                        and self.blank_final
                        and self.arm == "realtime"
                        and set(self.receipts) == {"caller", "realtime"}
                    ):
                        raise MissingFinalTranscript()
                    if context["outcome"] == "partial" and self.phone_cutoff():
                        raise PhoneTimeLimit()
                    if context["outcome"] == "partial" and self.close_overdue(
                        asyncio.get_running_loop().time()
                    ):
                        raise LiveCloseTimeout()
                    require(context["outcome"] == "complete")
                    result = await self.provider.summary(body)
                    require(
                        result["status"] == "completed"
                        and result["usage"]["input_tokens"] > 0
                    )
                    self.receipts[kind] = result["usage"]
                    (self.report,) = (
                        p["text"].strip()
                        for m in result["output"]
                        if m["type"] == "message"
                        for p in m["content"]
                        if p["type"] == "output_text"
                    )
                elif kind == "rejected":
                    require(body == {"reason": "report_language"})
                    self.failure = "report_language"
                    result = {"rejected": True}
                else:
                    require(
                        body["linked_task"] is (self.row["direction"] == "outbound")
                    )
                    require(
                        body["report"]
                        and body["report"] == self.report
                        and body["transcript"]
                    )
                    audio = base64.b64decode(body.pop("wav"), validate=True)
                    with wave.open(io.BytesIO(audio)) as stream:
                        require(stream.getparams()[:3] == (2, 2, 24000))
                        frames = stream.getnframes()
                        require(0 < frames <= 120 * 24000 and frames % 960 == 0)
                        pcm = stream.readframes(frames)
                        require(len(pcm) == frames * 4)
                        require(self.partial is not None)
                        self.partial.verify(pcm)
                        require(self.partial.frames <= 5950)
                        require(
                            body["termination"]
                            == (
                                "time_limit"
                                if self.partial.frames == 5950
                                else "silence"
                            )
                        )
                    self.evidence = {
                        **body,
                        "wav": audio,
                        "wav_sha256": hashlib.sha256(audio).hexdigest(),
                        "channels": ["caller", "secretary"],
                        "duration_ms": frames // 24,
                    }
                    await self.provider.persist(self.row, self.evidence, self.receipts)
                    result = {"saved": True}
                await channel.send(json.dumps(result))
                if kind in ("evidence", "rejected"):
                    self.done.set()
        except Exception as exc:
            import traceback

            if self.failure:
                return
            self.failure = type(exc).__name__
            self.location = [
                f"{frame.name}:{frame.lineno}"
                for frame in traceback.extract_tb(exc.__traceback__)[-4:]
            ]
            self.phase = kind if "kind" in locals() else "connect"
            self.done.set()
        finally:
            w.close()

    async def media(self, channel, kind):
        first = json.loads(await channel.recv())
        session = first["session"]
        live = kind != "realtime"
        experiment = self.row.get("experiment")
        arm = self.row.get("arm")
        blind = experiment in BLIND_RUNS
        context = blind or experiment in ("context-medium-v1", "context-low-v1")
        quiet = quiet_arm(experiment, arm)
        medium = experiment == "context-medium-v1" or (experiment == "timing-v1" and arm == "A")
        native = kind == "live" and experiment == "native-v1" and arm == "B"
        config = {"type": "client"}
        requests = {}
        if native:
            from pathlib import Path

            policy = json.loads(
                (Path(__file__).resolve().parents[1] / "src/native.json").read_bytes()
            )
            config = policy["delegation"]
            require(
                policy["cue"] in session["instructions"].split("Assistant name ", 1)[0]
            )
        if kind == "caller":
            require(first == self.row["caller"])
        else:
            if "arm" in self.row:
                prompt = session["instructions"].split("Assistant name ", 1)[0]
                require(self.row["arm"] in (("A","B","C") if experiment == "turns-v1" else ("A","B")) and kind == "live")
                goals = self.row.get("experiment") == "goals-v1"
                candidate = not context and self.row["arm"] == "B" and experiment not in (
                    "timing-v1",
                    "turns-v1",
                    "sufficiency-v1",
                    "native-v1",
                )
                require(("goal remains blocked" in prompt) == (candidate and not goals))
                require(("Goal test (silent)" in prompt) == (candidate and goals))
                if candidate and goals:
                    require(
                        (
                            "From the approved brief"
                            if self.row["direction"] == "outbound"
                            else "From the incoming message"
                        )
                        in prompt
                    )
                require(("Ask a concise follow-up" in prompt) == (not candidate))
            if experiment in PREPARE_RUNS:
                marker = " Planning notes JSON: "
                instructions = session["instructions"]
                require((marker in instructions) == needs_plan(self.row))
                if needs_plan(self.row):
                    notes = json.loads(instructions.split(marker, 1)[1].rsplit(" Private brief JSON: ", 1)[0])
                    expected_plan = json.loads((self.provider.out / "preparation.json").read_bytes())
                    require(expected_plan == dict(brief=self.row["product"]["title"], plan=notes))
                    save(self.provider.out / "plan.applied", b"")
            require(f"Opening language: {self.row['lang']}." in session["instructions"])
            require(
                not session.get("tools")
                and session["audio"]["output"]["voice"] == "marin"
            )
            if live:
                require(
                    first["type"] == "session.start"
                    and session["store"] is False
                    and session["model"] == self.row["profile"]
                    and session["delegation"] == config
                    and session["speech_eagerness"] == ("medium" if medium else "low")
                    and set(session)
                    == {
                        "model",
                        "store",
                        "delegation",
                        "speech_eagerness",
                        "instructions",
                        "input",
                        "audio",
                    }
                )
            else:
                require(
                    first["type"] == "session.update"
                    and session["tools"] == []
                    and set(session) == {"type", "tools", "instructions", "audio"}
                    and session["audio"]["input"]["transcription"]
                    == {"model": "gpt-transcribe"}
                )
        async with self.provider.socket(kind) as upstream:
            await upstream.send(json.dumps(first))
            identity = None
            meter = Meter()
            boundary = PeerBoundary()
            expected = {}
            requested = False
            advisor = None
            queries = []
            if kind == "live" and not control(experiment, arm) and (context or (experiment, arm) in (
                ("timing-v1", "A"),
                ("timing-v1", "B"),
                ("turns-v1", "B"),
                ("turns-v1", "C"),
                ("sufficiency-v1", "B"),
                ("native-v1", "A"),
            )):
                from sufficiency import Advice
                from pathlib import Path

                advisor = Advice(self.row["product"].get("title"),
                                 evidence=context and not medium and (not blind or arm == "B"))
                hints = json.loads(
                    (
                        Path(__file__).resolve().parents[1] / ("src/context.json" if context else "src/sufficiency.json")
                    ).read_bytes()
                )

            def now():
                return int(asyncio.get_running_loop().time() * 1000)

            async def check(shot):
                _, start, n, snap = shot
                result = await asyncio.to_thread(self.provider.check, n, snap)
                gap = advisor.accept(shot, result["gap"], now())
                if gap:
                    tag = "check_" + gap
                    expected[tag] = dict(
                        type="session.thinking.append" if quiet else "session.instructions.append",
                        event_id=tag,
                        delegation_id=None,
                        content=hints[gap],
                    )
                    await channel.send(
                        json.dumps(dict(type="local.sufficiency", gap=gap))
                    )
                save(
                    self.provider.out / f"check-{n}.decision",
                    json.dumps(dict(sent=gap, elapsed=now() - start)).encode(),
                )

            async def write():
                nonlocal requested
                allowed = (
                    {"session.input_audio.append", "session.close"}
                    if live
                    else {
                        "input_audio_buffer.append",
                        "response.create",
                        "input_audio_buffer.commit",
                        "conversation.item.truncate",
                    }
                )
                for _ in range(9000):
                    try:
                        raw = await channel.recv()
                    except EOFError:
                        if (
                            kind == "caller"
                            and identity
                            and len(self.identities) == 2
                            and not boundary.pending
                        ):
                            raise MediaInterrupted() from None
                        require(not live and identity)
                        self.receipts[kind] = meter.receipt()
                        return
                    require(len(raw) <= 131072)
                    event = json.loads(raw)
                    if (
                        kind == "caller"
                        and event["type"] == "session.input_audio.append"
                    ):
                        pcm = base64.b64decode(event.pop("_phone"), validate=True)
                        require(len(pcm) == 1920)
                        if self.partial:
                            self.partial.frame(pcm)
                        raw = json.dumps(event)
                    if (
                        kind == "live"
                        and event["type"] in ("session.instructions.append", "session.thinking.append")
                    ):
                        require(event == expected.pop(event.get("event_id"), None))
                        if event["delegation_id"] is None:
                            require(advisor is not None)
                            boundary.pending.add(event["event_id"])
                        await upstream.send(raw)
                        continue
                    require(event["type"] in allowed)
                    if event["type"] == "response.create":
                        require(set(event) == {"type"})
                    if event["type"] == "session.close":
                        requested = True
                        if advisor:
                            advisor.stop()
                    await upstream.send(raw)
                    if requested:
                        if not boundary.pending:
                            self.close_started[kind] = asyncio.get_running_loop().time()
                        await asyncio.Future()
                raise ValueError("send limit")

            async def read():
                nonlocal identity
                for _ in range(24000):
                    raw = await upstream.recv()
                    require(len(raw) <= 1048576)
                    event = json.loads(raw)
                    t = event["type"]
                    require(t != "local.sufficiency")
                    if (
                        advisor
                        and identity
                        and not requested
                        and t
                        in (
                            "session.input_transcript.delta",
                            "session.output_transcript.delta",
                        )
                    ):
                        shot = advisor.observe(t, event["delta"], now())
                        if shot and (shot[2] <= 4 or (not context and experiment != "timing-v1")):
                            queries.append(asyncio.create_task(check(shot)))
                    if (
                        isinstance(t, str)
                        and t.isascii()
                        and len(t) <= 80
                        and t.replace(".", "").replace("_", "").isalnum()
                    ):
                        recent = self.events.setdefault(kind, [])
                        if not recent or recent[-1] != t:
                            recent.append(t)
                            del recent[:-12]
                    if self.partial:
                        self.partial.caption(kind, event)
                    if t == "input_audio_buffer.speech_started" and not live:
                        meter.interrupt()
                    require(t != "error")
                    if native and t == "session.delegation.created":
                        d = event["delegation"]
                        key = d["id"]
                        require(
                            identity
                            and not requested
                            and d["target"] == "responses"
                            and key not in requests
                            and len(requests) < 4
                            and d["response_id"]
                        )
                        requests[key] = (d["response_id"], len(requests) + 1)
                        save(
                            self.provider.out / f"native-{len(requests)}.started",
                            json.dumps(dict(ms=self.partial.frames * 20)).encode(),
                        )
                    elif native and t == "response.event":
                        rid, n = requests[event["delegation_id"]]
                        nested = event["event"]
                        if nested["type"] == "response.completed":
                            response = nested["response"]
                            require(
                                response["id"] == rid
                                and response["model"] == "gpt-6-luna"
                            )
                            u = response["usage"]
                            require(
                                type(u["input_tokens"]) is int
                                and 0 < u["input_tokens"] <= 64000
                                and type(u["output_tokens"]) is int
                                and 0 <= u["output_tokens"] <= 96
                            )
                            save(
                                self.provider.out / f"native-{n}.json",
                                json.dumps(
                                    dict(
                                        ms=self.partial.frames * 20,
                                        input_tokens=u["input_tokens"],
                                        output_tokens=u["output_tokens"],
                                    )
                                ).encode(),
                            )
                    elif t.startswith("session.delegation"):
                        require(identity and not requested)
                        if kind == "live":
                            reply = boundary.handle("caller", event)
                            boundary.pending.remove(reply["event_id"])
                            tag = f"secretary_decline_{len(boundary.ids)}"
                            reply.update(
                                event_id=tag,
                                content="No external action was taken. Continue within your original instructions. Do not claim a result.",
                            )
                            boundary.pending.add(tag)
                            expected[tag] = reply
                            await channel.send(json.dumps(event))
                        else:
                            await upstream.send(
                                json.dumps(boundary.handle(kind, event))
                            )
                        continue
                    if t in ("session.instructions.appended", "session.thinking.appended"):
                        tag = event.get("client_event_id")
                        require(isinstance(tag, str))
                        require((t == "session.thinking.appended") ==
                                (kind == "live" and quiet and tag.startswith("check_")))
                        require(
                            live and tag in boundary.pending and tag not in expected
                        )
                        boundary.pending.remove(tag)
                        if tag.startswith("check_"):
                            require(advisor is not None)
                            save(
                                self.provider.out / (tag + ".ack"),
                                json.dumps(dict(ms=self.partial.frames * 20)).encode(),
                            )
                        if kind == "caller":
                            continue
                    if t == "session.closed":
                        require(not boundary.pending)
                        if native:
                            require(
                                all(
                                    (self.provider.out / f"native-{n}.json").exists()
                                    for _, n in requests.values()
                                )
                            )
                            save(
                                self.provider.out / "native-closed.json",
                                json.dumps(dict(count=len(requests))).encode(),
                            )
                    if t == ("session.started" if live else "session.updated"):
                        expected_model = "gpt-live-1.2" if live else self.row["profile"]
                        require(
                            not identity and event["session"]["model"] == expected_model
                        )
                        identity = event["session"]["id"]
                        require(identity and identity not in self.identities)
                        self.identities.add(identity)
                    if t == "response.created":
                        require(not live and identity)
                        meter.start(event["response"]["id"])
                    if t == "response.done":
                        meter.finish(event["response"])
                    if t == "conversation.item.input_audio_transcription.completed":
                        require(
                            not live and identity and len(meter.transcriptions) < 64
                        )
                        self.blank_final = not event["transcript"].strip()
                        meter.transcriptions.append(event.get("usage"))
                    if t == "session.closed":
                        require(
                            live
                            and requested
                            and identity
                            and event["session"]["id"] == identity
                            and event["reason"] == "close_requested"
                            and 0 < event["usage"]["seconds"] <= 150
                        )
                        self.receipts[kind] = event["usage"]
                    await channel.send(json.dumps(event))
                    if t == "session.closed":
                        return
                raise ValueError("event limit")

            tasks = [asyncio.create_task(fn()) for fn in (read, write)]
            try:
                finished, _ = await asyncio.wait(
                    tasks, return_when=asyncio.FIRST_COMPLETED, timeout=140
                )
                require(finished)
                # Give upstream errors priority over a simultaneous local EOF.
                for task in tasks:
                    if task in finished:
                        task.result()
                require(kind in self.receipts)
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                if advisor:
                    advisor.stop()
                await asyncio.gather(*queries)


async def serve(attempt, path):
    require(not path.exists())
    active = set()

    def accept(reader, writer):
        task = asyncio.create_task(attempt.serve(reader, writer))
        active.add(task)
        task.add_done_callback(active.discard)

    server = await asyncio.start_unix_server(accept, str(path), limit=18000000)
    try:
        async with server:
            await asyncio.wait_for(attempt.done.wait(), 240)
    finally:
        for task in active:
            task.cancel()
        await asyncio.gather(*active, return_exceptions=True)
    require(not attempt.failure and attempt.evidence is not None)
