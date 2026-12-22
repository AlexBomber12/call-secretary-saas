"""Synthetic caller-side socket for the isolated product comparison only."""

import asyncio
import base64
import json
import struct
import uuid

import controlled as c
from acoustic import classify, decode, references
from live_phone import CALLER, bridge, expand, setup
from voice_probe import SILENCE, active, synth


class ScriptedSocket:
    """Respond only to audio on the caller input. No database or secretary events."""

    def __init__(self, lang, lines):
        self.queue = asyncio.Queue()
        self.lines = lines
        self.expected = references(lang, True, opening=True)
        self.lang = lang
        self.identity = {"model": CALLER, "id": str(uuid.uuid4())}
        self.sounds = []
        for words in lines:
            data = synth(lang, words)
            data += SILENCE[: (-len(data)) % 160]
            self.sounds.append(
                b"".join(expand(data[i : i + 160]) for i in range(0, len(data), 160))
            )
        self.heard = []
        self.silent = 0
        self.opening = True
        self.frames = 0

    async def recv(self):
        return json.dumps(await self.queue.get())

    async def send(self, raw):
        event = json.loads(raw)
        kind = event["type"]
        if kind == "session.start":
            s = event["session"]
            if (
                s["model"] != CALLER
                or s["store"] is not False
                or "tools" in s
                or s["audio"]["format"] != {"type": "audio/pcm", "rate": 24000}
                or s["audio"]["output"]["voice"] != "stone"
                or not s["instructions"].endswith(" ".join(self.lines))
            ):
                raise ValueError("unexpected caller")
            await self.queue.put({"type": "session.started", "session": self.identity})
            await self.queue.put({"type":"session.usage.updated","usage":{"seconds":0}})
        elif kind == "session.close":
            if self.sounds or not self.frames:
                raise ValueError("unfinished caller")
            await self.queue.put(
                {
                    "type": "session.closed",
                    "reason": "close_requested",
                    "session": self.identity,
                    "usage": {"seconds": self.frames * 0.02},
                }
            )
        elif kind == "session.input_audio.append":
            pcm = base64.b64decode(event["audio"], validate=True)
            for block in struct.iter_unpack("<480h", pcm):
                self.frames += 1
                if not self.sounds:
                    continue
                samples = block[::3]
                if max(map(abs, samples)) > 650:
                    self.silent = 0
                elif self.heard:
                    self.silent += 1
                else:
                    continue
                self.heard.extend(samples)
                # Wait for the independent phone observer to finish its 450 ms
                # endpointing interval before taking the next turn.
                if self.silent < 32:
                    continue
                expected = "opening" if self.opening else "ask"
                if classify(self.heard, self.expected) != expected:
                    raise ValueError("wrong audible prompt")
                self.opening = False
                self.heard.clear()
                self.silent = 0
                audio = self.sounds.pop(0)
                for i in range(0, len(audio), 4800):
                    await self.queue.put(
                        {
                            "type": "session.output_audio.delta",
                            "delta": base64.b64encode(audio[i : i + 4800]).decode(),
                        }
                    )
        else:
            raise ValueError("unexpected command")


class Duplex:
    def __init__(self, lang, case):
        self.case = case
        self.lang = lang
        self.available = False
        self.actions = []
        self.last = None
        self.remote = []
        self.sound = bytearray()
        self.templates = references(lang, True)
        self.seconds = None

    def observe(self, ms, frame, packets):
        if ms >= 24000:
            raise ValueError("phone deadline")
        if frame != SILENCE:
            self.last = ms
            self.remote.clear()
            self.sound.clear()
        if self.last is None:
            return False
        for data in packets:
            active(self.remote, ms, data)
            self.sound.extend(data)
        if self.case == "drop" and ms - self.last >= 600:
            if self.remote:
                raise ValueError("reply before disconnect")
            return True
        if self.remote and ms - self.remote[-1][1] > 450:
            self.available = True
            response = classify(decode(self.sound), self.templates)
            if not response:
                raise ValueError("unknown phone audio")
            self.actions.append(response)
            self.remote.clear()
            self.sound.clear()
            return self.case != "extra" or self.actions != ["ask"]
        return False

    def __call__(self, sock, addr, start):
        lines = [c.LINES[self.lang][c.first(self.case)]]
        if self.case == "extra":
            lines.append(c.LINES[self.lang]["supplement"])
        direction = "inbound" if self.case in ("courier", "late") else "outbound"
        config = setup(
            {"it": "Italian", "ru": "Russian"}[self.lang], direction, " ".join(lines)
        )
        peer = ScriptedSocket(self.lang, lines)
        self.seconds, self.identity = asyncio.run(
            bridge(peer, config, sock, addr, self.observe)
        )
