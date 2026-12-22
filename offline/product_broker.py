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


class Meter:
    def __init__(self):
        self.open = None
        self.responses = {}
        self.transcriptions = []

    def start(self, key):
        require(
            not self.open
            and key
            and key not in self.responses
            and len(self.responses) < 32
        )
        self.open = key

    def finish(self, response):
        require(
            self.open
            and response["id"] == self.open
            and response["status"] == "completed"
        )
        usage = response["usage"]
        require(
            isinstance(usage, dict)
            and all(
                type(usage.get(k)) is int and usage[k] >= 0
                for k in ("input_tokens", "output_tokens")
            )
        )
        self.responses[self.open] = usage
        self.open = None

    def receipt(self):
        require(self.responses and not self.open)
        return dict(responses=self.responses, transcriptions=self.transcriptions)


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


class Attempt:
    def __init__(self, row, provider):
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
        self.evidence = None

    def admit(self, kind):
        require(kind not in self.used and not self.done.is_set())
        if kind == "plan":
            require(not self.used)
        elif kind in ("caller", self.arm):
            require("plan" in self.used)
        elif kind == "summary":
            require({"caller", self.arm} <= self.used)
        elif kind == "evidence":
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
                if kind in (self.arm, "caller"):
                    await self.media(channel, kind)
                    return
                body = json.loads(await channel.recv())
                if kind == "plan":
                    require(body == {})
                    result = self.row
                elif kind == "summary":
                    require(
                        body["model"] == "gpt-6-luna"
                        and body["store"] is False
                        and body["max_output_tokens"] == 400
                        and len(body["input"]) <= 16000
                    )
                    context = json.loads(body["input"])
                    require(
                        context["question"] == self.row["product"].get("title")
                        and context["speech"]
                        and context["outcome"] == "complete"
                    )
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
                        require(len(stream.readframes(frames)) == frames * 4)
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
                if kind == "evidence":
                    self.done.set()
        except Exception as exc:
            self.failure = type(exc).__name__
            self.done.set()
        finally:
            w.close()

    async def media(self, channel, kind):
        first = json.loads(await channel.recv())
        session = first["session"]
        live = kind != "realtime"
        if kind == "caller":
            require(first == self.row["caller"])
        else:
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
                    and session["delegation"] == {"type": "client"}
                    and set(session)
                    == {
                        "model",
                        "store",
                        "delegation",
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
            requested = False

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
                        require(not live and identity)
                        self.receipts[kind] = meter.receipt()
                        return
                    require(len(raw) <= 131072)
                    event = json.loads(raw)
                    require(event["type"] in allowed)
                    if event["type"] == "response.create":
                        require(set(event) == {"type"})
                    if event["type"] == "session.close":
                        requested = True
                    await upstream.send(raw)
                    if requested:
                        await asyncio.Future()
                raise ValueError("send limit")

            async def read():
                nonlocal identity
                for _ in range(24000):
                    raw = await upstream.recv()
                    require(len(raw) <= 1048576)
                    event = json.loads(raw)
                    t = event["type"]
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
                    require(t != "error")
                    if t.startswith("session.delegation"):
                        require(identity and not requested)
                        await upstream.send(json.dumps(boundary.handle(kind, event)))
                        continue
                    if t == "session.instructions.appended":
                        require(
                            kind == "caller"
                            and event.get("client_event_id") in boundary.pending
                        )
                        boundary.pending.remove(event["client_event_id"])
                        continue
                    if t == "session.closed":
                        require(not boundary.pending)
                    if t == ("session.started" if live else "session.updated"):
                        expected = "gpt-live-1.2" if live else self.row["profile"]
                        require(not identity and event["session"]["model"] == expected)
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
                for task in finished:
                    task.result()
                require(kind in self.receipts)
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)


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
