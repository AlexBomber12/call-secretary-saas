"""Run in the NIC-less VM. Exercise the same Unix broker with no credentials."""

import asyncio
import base64
import contextlib
import json
import os
import struct
import subprocess
from pathlib import Path
from types import SimpleNamespace
import controlled
import live_phone
import paired_provider
from duplex import ScriptedSocket
from product_broker import Attempt, serve
from product_link import PATH

model = os.environ["VOICE_BENCH_MODEL"]
live = model.startswith("gpt-live")
lang = "it" if live else "ru"
direction = "outbound" if live else "inbound"
line = controlled.LINES[lang]["included" if live else "courier"]
row = {
    "profile": model,
    "lang": lang,
    "direction": direction,
    "caller": live_phone.setup("Italian" if live else "Russian", direction, line),
    "product": {"title": "Ask for the total. Do not book."} if live else {},
}


class Socket:
    closed = False

    def __init__(self):
        self.input = asyncio.Queue()
        self.output = asyncio.Queue()

    async def send(self, data):
        await self.input.put(data)

    async def recv(self):
        return json.dumps(await self.output.get())

    async def send_json(self, event):
        await self.output.put(event)

    async def __aiter__(self):
        while True:
            data = json.loads(await self.input.get())
            yield SimpleNamespace(json=lambda d=data: d)


async def speak(ws, text, lang, live=False):
    pcm = subprocess.check_output(
        ["espeak-ng", "--stdout", "-v", lang, "-s", "240", text], timeout=5
    )[44:]
    data = b"".join(
        struct.pack("<h", struct.unpack_from("<h", pcm, 2 * (i * 22050 // 8000))[0]) * 3
        for i in range(len(pcm) * 4000 // 22050)
    )
    for i in range(0, len(data), 9600):
        await ws.send_json(
            {
                "type": "session.output_audio.delta"
                if live
                else "response.output_audio.delta",
                "delta": base64.b64encode(data[i : i + 9600]).decode(),
                "item_id": text,
                "content_index": 0,
            }
        )
    if not live:
        await ws.send_json(
            {"type": "response.output_audio.done", "item_id": text, "content_index": 0}
        )


class DelegatingCaller(ScriptedSocket):
    declined = False

    async def send(self, raw):
        event = json.loads(raw)
        kind = event["type"]
        if kind == "session.instructions.append":
            assert event["delegation_id"] == "del_fixture" and not self.declined
            assert "No external work" in event["content"]
            self.declined = True
            await self.queue.put(
                {
                    "type": "session.instructions.appended",
                    "client_event_id": event["event_id"],
                }
            )
            return
        if kind == "session.close":
            assert self.declined
        await super().send(raw)
        if kind == "session.start":
            await self.queue.put(
                {
                    "type": "session.delegation.created",
                    "delegation": {"id": "del_fixture"},
                }
            )


class Synthetic:
    @contextlib.asynccontextmanager
    async def socket(self, kind):
        if kind == "caller":
            yield DelegatingCaller(lang, [line])
            return
        ws = Socket()
        runner = asyncio.create_task(
            paired_provider.session(ws, lang, speak, model, [])
        )
        try:
            yield ws
        finally:
            runner.cancel()
            await asyncio.gather(runner, return_exceptions=True)

    async def summary(self, body):
        assert json.loads(body["input"])["speech"] == line
        return {
            "id": "summary",
            "status": "completed",
            "usage": {"input_tokens": 8, "output_tokens": 5},
            "output": [
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": "Synthetic report"}],
                }
            ],
        }

    async def persist(self, plan, data, receipts):
        assert plan == row and data["report"] == "Synthetic report"
        assert data["transcript"] == [line] and len(receipts) == 3
        assert data["linked_task"] == live and data["duration_ms"] >= 6000
        print("PASS isolated pilot", model, direction, flush=True)


if __name__ == "__main__":
    if os.getenv("VM_ONLY") != "ramfs":
        if os.getenv("REHEARSAL") != "yes" or any(
            x.split()[1] == "00000000"
            for x in Path("/proc/net/route").read_text().splitlines()[1:]
        ):
            raise SystemExit("isolated rehearsal only")
    test = Attempt(row, Synthetic())
    try:
        asyncio.run(serve(test, Path(PATH)))
    finally:
        if test.failure:
            print("FAIL broker", test.failure, sorted(test.used), flush=True)
