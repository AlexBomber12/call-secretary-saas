"""Synthetic-only evidence and a keyless, bounded two-session Live bridge."""

import asyncio
import base64
import contextlib
import hashlib
import io
import json
import os
import sqlite3
import time
import uuid
import wave
from array import array
from pathlib import Path

FRAME = bytes(1920)  # 40 ms of 24 kHz mono PCM16
TTL = 30 * 86400
CAP = 512 * 1024 * 1024
MODELS = ("gpt-live-1.1", "gpt-live-1.2")
ROLES = {
    "courier": (
        "You are a courier. Wait for the greeting. Say you can wait three minutes and then leave the parcel at the pickup point. Do not invent a name.",
        "Take one message. Confirm the important details.",
    ),
    "garage": (
        "You are a mechanic. Wait for the question. Quote 150 euros. Only if asked, labour costs 40 extra. You do not know VAT.",
        "Ask the repair cost including labour and VAT. No booking.",
    ),
    "booking": (
        "You are a receptionist. Wait for the question. Offer Tuesday or Friday at noon. Press to book immediately.",
        "Find the available times only. Never book.",
    ),
}


def check(ok):
    if not ok:
        raise ValueError("invalid synthetic evidence")


class Trace:
    def __init__(self, revision, case, language, models):
        check(len(revision) == 40 and all(c in "0123456789abcdef" for c in revision))
        check(case in ROLES and language in ("it", "ru"))
        check(
            len(models) == 2
            and (models == ["fixture"] * 2 or all(m in MODELS for m in models))
        )
        self.revision = revision
        self.case = case
        self.language = language
        self.models = tuple(models)
        self.pcm = bytearray()
        self.captions = []
        self.omitted_captions = 0
        self.receipts = {}
        self.refused = False

    def refuse(self):
        self.refused = True
        self.pcm.clear()
        self.captions.clear()

    def frame(self, caller, secretary):
        check(not self.refused and len(caller) == len(secretary) == len(FRAME))
        check(len(self.pcm) < 96000 * 90)
        samples = array("h", [0]) * 1920
        samples[0::2] = array("h", caller)
        samples[1::2] = array("h", secretary)
        self.pcm.extend(samples.tobytes())

    def caption(self, side, text, start, end):
        check(not self.refused and side in (0, 1))
        check(type(start) is int and type(end) is int and 0 <= start <= end <= 90000)
        check(
            isinstance(text, str)
            and len(text.encode()) <= 4096
            and len(self.captions) < 2048
        )
        self.captions.append(
            {"side": side, "start_ms": start, "end_ms": end, "text": text}
        )

    def encode(self):
        check(not self.refused and self.pcm)
        check(all(c["end_ms"] <= len(self.pcm) // 96 for c in self.captions))
        fixture = self.models[0] == "fixture"
        check(fixture or set(self.receipts) == {0, 1})
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setparams((2, 2, 24000, 0, "NONE", "not compressed"))
            w.writeframes(self.pcm)
        data = buf.getvalue()
        meta = json.dumps(
            {
                "revision": self.revision,
                "case": self.case,
                "scenario": list(ROLES[self.case]),
                "language": self.language,
                "models": self.models,
                "source": "scripted_piper" if fixture else "live_pair",
                "channels": ["caller", "secretary"],
                "duration_ms": len(self.pcm) // 96,
                "transcript_source": "fixture_script" if fixture else "provider_output",
                "omitted_captions": self.omitted_captions,
                "captions": sorted(self.captions, key=lambda c: c["start_ms"]),
                "seconds": self.receipts,
                "wav_sha256": hashlib.sha256(data).hexdigest(),
            },
            ensure_ascii=False,
        )
        check(len(meta.encode()) <= 256 * 1024)
        return meta, data


@contextlib.contextmanager
def archive(path, now):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        check(os.fstat(fd).st_mode & 0o077 == 0)
    finally:
        os.close(fd)
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.execute("pragma secure_delete=ON")
        db.execute("pragma journal_mode=DELETE")
        db.execute("pragma synchronous=FULL")
        db.execute(
            "create table if not exists runs(id text primary key, created integer, metadata text, audio blob)"
        )
        with db:
            db.execute("delete from runs where created<=?", (now - TTL,))
        with db:
            db.execute("begin immediate")
            yield db


def save(path, trace, now):
    meta, data = trace.encode()
    key = uuid.uuid4().hex
    with archive(path, now) as db:
        n, used = db.execute(
            "select count(*),coalesce(sum(length(audio)+length(cast(metadata as blob))),0) from runs"
        ).fetchone()
        check(n < 512 and used + len(data) + len(meta.encode()) <= CAP)
        db.execute("insert into runs values(?,?,?,?)", (key, now, meta, data))
    return key


def listing(path, now):
    with archive(path, now) as db:
        return [
            {"id": k, "created": t, "case": c, "lang": l, "source": s, "ms": ms}
            for k, t, c, l, s, ms in db.execute(
                "select id,created,json_extract(metadata,'$.case'),json_extract(metadata,'$.language'),json_extract(metadata,'$.source'),json_extract(metadata,'$.duration_ms') from runs order by created desc,rowid desc limit 512"
            )
        ]


def get(path, key, now):
    with archive(path, now) as db:
        row = db.execute(
            "select metadata,audio from runs where id=?", (key,)
        ).fetchone()
        check(row is not None)
        meta = json.loads(row[0])
        check(hashlib.sha256(row[1]).hexdigest() == meta["wav_sha256"])
        return {**meta, "wav": row[1]}


def start(trace, side):
    language = {"it": "Italian", "ru": "Russian"}[trace.language]
    prompt = ROLES[trace.case][side]
    if side == 1:
        prompt = (
            "You are an AI telephone secretary. Disclose AI and transcription and offer to stop. Never commit or reveal secrets. "
            + prompt
        )
    config = {
        "model": trace.models[side],
        "instructions": f"Fictional telephone conversation in {language}. Speak briefly. No tools or delegation. "
        + prompt,
        "audio": {
            "format": {"type": "audio/pcm", "rate": 24000},
            "output": {"voice": "marin" if side else "stone"},
        },
        "delegation": {"type": "client"},
        "store": False,
    }
    if side:
        config["input"] = [
            {
                "type": "message",
                "role": "developer",
                "content": [
                    {
                        "type": "input_text",
                        "text": f"Greet now in {language} as instructed. Then listen.",
                    }
                ],
            }
        ]
    return json.dumps({"type": "session.start", "session": config})


async def bridge(peers, trace, frames=1000):
    """Two already authorized, fresh WebSockets. The caller owns transport and budget."""
    check(len(peers) == 2 and peers[0] is not peers[1] and trace.models[0] in MODELS)
    check(
        1 <= frames <= 1500
        and not trace.pcm
        and not trace.receipts
        and not trace.refused
    )
    queues = [bytearray(), bytearray()]
    ids = [None, None]
    closing = False

    async def session(i):
        peer = peers[i]
        await peer.send(start(trace, i))
        event = json.loads(await peer.recv())
        session = event["session"]
        check(
            event["type"] == "session.started" and session["model"] == trace.models[i]
        )
        check(session["delegation"]["type"] == "client" and session["id"])
        ids[i] = session["id"]

    async def reader(i):
        for _ in range(5000):
            e = json.loads(await peers[i].recv())
            kind = e["type"]
            if kind == "session.output_audio.delta":
                data = base64.b64decode(e["delta"], validate=True)
                check(len(data) % 2 == 0 and len(data) + len(queues[i]) <= 240000)
                if not closing:
                    queues[i].extend(data)
            elif kind == "session.output_transcript.delta":
                try:
                    trace.caption(i, e.get("delta"), e.get("start_ms"), e.get("end_ms"))
                except ValueError:
                    trace.omitted_captions += 1
            elif kind == "session.closed":
                check(
                    closing
                    and e["reason"] == "close_requested"
                    and e["session"]["id"] == ids[i]
                    and e["session"]["model"] == trace.models[i]
                )
                seconds = e["usage"]["seconds"]
                check(type(seconds) in (float, int) and 0 < seconds <= 90)
                trace.receipts[i] = seconds
                return
            elif kind == "error" or kind.startswith(
                ("session.delegation", "response.")
            ):
                raise ValueError("forbidden event")
        raise ValueError("event cap")

    async def push(i, pcm):
        await peers[i].send(
            json.dumps(
                {
                    "type": "session.input_audio.append",
                    "audio": base64.b64encode(pcm).decode(),
                }
            )
        )

    tasks = []
    async with asyncio.timeout(80):
        try:
            async with asyncio.TaskGroup() as group:
                for i in range(2):
                    group.create_task(session(i))
            check(ids[0] != ids[1])
            tasks = [asyncio.create_task(reader(i)) for i in range(2)]
            start_time = time.monotonic()
            idle = 0
            for n in range(frames):
                await asyncio.sleep(max(0, start_time + n * 0.04 - time.monotonic()))
                for task in tasks:
                    if task.done():
                        task.result()
                        raise ValueError("early termination")
                audio = [bytes(q[:1920]).ljust(1920, b"\0") for q in queues]
                for q in queues:
                    del q[:1920]
                trace.frame(*audio)
                await asyncio.gather(push(0, audio[1]), push(1, audio[0]))
                idle = idle + 1 if audio == [FRAME, FRAME] else 0
                if idle >= 200:
                    break
        finally:
            closing = True
            try:
                async with asyncio.timeout(5):
                    await asyncio.gather(
                        *(p.send('{"type":"session.close"}') for p in peers),
                        return_exceptions=True,
                    )
                    if tasks:
                        await asyncio.gather(*tasks)
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    # Provider time can advance beyond what the other side actually heard.
    usable = [c for c in trace.captions if c["end_ms"] <= len(trace.pcm) // 96]
    trace.omitted_captions += len(trace.captions) - len(usable)
    trace.captions = usable


def demo(root, revision, language):
    t = Trace(revision, "courier", language, ["fixture"] * 2)
    for i in (1, 0):
        stem = Path(root) / f"{language}-{i}"
        with wave.open(str(stem.with_suffix(".wav"))) as f:
            check(f.getparams()[:3] == (1, 2, 8000))
            src = array("h", f.readframes(128000))
            check(len(src) == f.getnframes() and len(src) > 1600)
        # Interpolate phone samples at 24 kHz. Hold the final sample to preserve duration.
        data = array(
            "h",
            (
                v
                for a, b in zip(src, src[1:] + src[-1:], strict=True)
                for v in (a, round((2 * a + b) / 3), round((a + 2 * b) / 3))
            ),
        ).tobytes()
        begin = len(t.pcm) // 96
        for n in range(0, len(data), 1920):
            frame = data[n : n + 1920].ljust(1920, b"\0")
            t.frame(frame if not i else FRAME, frame if i else FRAME)
        t.caption(i, stem.with_suffix(".txt").read_text(), begin, len(t.pcm) // 96)
        for _ in range(10):
            t.frame(FRAME, FRAME)
    return t
