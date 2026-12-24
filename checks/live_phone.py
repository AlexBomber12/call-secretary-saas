"""One caller-side Live socket and one loopback PCMU phone. No dial or key access."""

import asyncio
import base64
import json
import struct
import time
import uuid
from collections import deque

from acoustic import decode
from caller import ulaw

CALLER = "gpt-live-1.2"
SILENCE = bytes([255]) * 160


def accept_receipt(seen, model, receipt):
    key = uuid.UUID(receipt["id"])
    if receipt["model"] != model or key in seen:
        raise ValueError("duplicate or mismatched session")
    seen.add(key)


def setup(language, direction, role):
    opening = {
        "inbound": "You placed this call. Wait for the greeting.",
        "outbound": "You received this call. Wait for the question.",
    }[direction]
    return {
        "type": "session.start",
        "session": {
            "model": CALLER,
            "instructions": (
                f"Fictional telephone conversation in {language}. {opening} "
                "Speak naturally, only for yourself. No tools or delegation. "
                "Keep your notes private. Exchange one goodbye then remain silent. "
                + role
            ),
            "audio": {
                "format": {"type": "audio/pcm", "rate": 24000},
                "output": {"voice": "stone"},
            },
            "delegation": {"type": "client"},
            "store": False,
        },
    }


def expand(frame):
    if len(frame) != 160:
        raise ValueError("expected 20 ms PCMU")
    return b"".join(struct.pack("<h", sample) * 3 for sample in decode(frame))


class Playout:
    """Bounded loopback jitter buffer. Feed one PCMU frame per media tick."""

    def __init__(self):
        self.queue = deque()
        self.delay = 2

    def tick(self, batch):
        if len(self.queue) + len(batch) > 16:
            raise ValueError("RTP backlog")
        self.queue.extend(batch)
        if not self.queue:
            self.delay = 2
            return SILENCE
        if self.delay:
            self.delay -= 1
            return SILENCE
        return self.queue.popleft()


class Stream:
    def __init__(self):
        self.identity = None
        self.closing = False
        self.seconds = None
        self.audio = bytearray()

    def accept(self, event):
        kind = event["type"]
        if self.seconds is not None:
            raise ValueError("event after closure")
        if self.identity is None:
            if kind != "session.started":
                raise ValueError("missing caller handshake")
            key = event["session"].get("id")
            if (
                not isinstance(key, str)
                or not 1 <= len(key) <= 256
                or event["session"]["model"] != CALLER
            ):
                raise ValueError("wrong caller session")
            self.identity = key
        elif kind == "session.output_audio.delta":
            data = base64.b64decode(event["delta"], validate=True)
            if not data or len(data) % 2 or len(self.audio) + len(data) > 240000:
                raise ValueError("invalid or excessive caller audio")
            if not self.closing:
                self.audio.extend(data)
        elif kind == "session.usage.updated":
            seconds = event.get("usage", {}).get("seconds")
            if type(seconds) not in (int, float) or not 0 <= seconds <= 140:
                raise ValueError("invalid interim usage")
        elif kind == "session.closed":
            seconds = event["usage"]["seconds"]
            if (
                not self.closing
                or event["reason"] != "close_requested"
                or event["session"]["id"] != self.identity
                or event["session"]["model"] != CALLER
                or type(seconds) not in (int, float)
                or not 0 < seconds <= 140
            ):
                raise ValueError("unreconciled caller closure")
            self.seconds = seconds
        elif kind not in (
            "session.output_transcript.delta",
            "session.input_transcript.delta",
        ):
            raise ValueError("unexpected caller event")

    def frame(self):
        if len(self.audio) < 960:
            return SILENCE
        pcm = struct.unpack_from("<480h", self.audio)
        del self.audio[:960]
        return bytes(ulaw(sum(pcm[i : i + 3]) // 3) for i in range(0, 480, 3))

    def close(self):
        if self.identity is None or self.closing:
            raise ValueError("invalid close")
        self.closing = True
        return {"type": "session.close"}


async def handshake(ws, start_event):
    stream = Stream()
    async with asyncio.timeout(4):
        await ws.send(json.dumps(start_event))
        stream.accept(json.loads(await ws.recv()))
    return stream


async def bridge(
    ws, start_event, sock, addr, observe, *, admitted=None, checkpoint=None
):
    """Borrow an admitted socket. Never connect, reconnect or choose a destination."""
    if addr[0] != "127.0.0.1" or sock.getsockname()[0] != "127.0.0.1":
        raise ValueError("loopback only")
    sock.setblocking(False)
    stream = admitted or await handshake(ws, start_event)
    playout = Playout()

    async def receive():
        raw = await ws.recv()
        if len(raw) > 1048576:
            raise ValueError("oversized event")
        stream.accept(json.loads(raw))

    async def listen():
        for _ in range(24000):
            await receive()
            if stream.seconds is not None:
                return
        raise ValueError("caller event limit")

    reader = asyncio.create_task(listen())
    try:
        start = time.monotonic()
        async with asyncio.timeout(120):
            for seq in range(6000):
                if reader.done():
                    await reader
                    raise ValueError("early closure")
                frame = stream.frame()
                sock.sendto(
                    struct.pack("!BBHII", 128, 0, seq, 20000 + 160 * seq, 777) + frame,
                    addr,
                )
                received = []
                for _ in range(16):
                    try:
                        packet, source = sock.recvfrom(4096)
                    except BlockingIOError:
                        break
                    if source != addr:
                        continue
                    if len(packet) != 172 or packet[0] != 128 or packet[1] & 127:
                        raise ValueError("unexpected RTP format")
                    received.append(packet[12:])
                played = playout.tick(received)
                pcm = expand(played)
                stop = observe(seq * 20, frame, [played])
                event = {
                    "type": "session.input_audio.append",
                    "audio": base64.b64encode(pcm).decode(),
                }
                if checkpoint is not None:
                    event["_phone"] = base64.b64encode(checkpoint()).decode()
                await ws.send(json.dumps(event))
                if stop:
                    break
                delay = start + (seq + 1) * 0.02 - time.monotonic()
                if delay < -0.25:
                    raise ValueError("caller fell behind")
                await asyncio.sleep(max(0, delay))
            else:
                raise ValueError("phone deadline")
        async with asyncio.timeout(8 if checkpoint is not None else 3):
            await ws.send(json.dumps(stream.close()))
            await reader
        return stream.seconds, {"id": stream.identity, "model": CALLER}
    finally:
        if not reader.done():
            reader.cancel()
        await asyncio.gather(reader, return_exceptions=True)
