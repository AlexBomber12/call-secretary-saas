"""Only transport to the dedicated per-attempt Unix socket. No TCP target."""

import asyncio
import json
from contextlib import asynccontextmanager

PATH = "/run/cs-product/attempt.sock"


class Channel:
    def __init__(self, r, w):
        self.r, self.w = r, w

    async def send(self, raw):
        if not raw or len(raw) > 18000000 or "\n" in raw:
            raise ValueError("invalid pilot frame")
        self.w.write(raw.encode() + b"\n")
        await self.w.drain()

    async def recv(self):
        data = await self.r.readline()
        if not data.endswith(b"\n"):
            raise EOFError("unconfirmed pilot close")
        return data.decode().strip()


@asynccontextmanager
async def connect(kind):
    r, w = await asyncio.open_unix_connection(PATH, limit=1048576)
    channel = Channel(r, w)
    try:
        await channel.send(kind)
        yield channel
    finally:
        w.close()
        await w.wait_closed()


async def summary(body):
    async with connect("summary") as channel:
        await channel.send(json.dumps(body))
        return json.loads(await channel.recv())


async def relay(ws, path):
    from aiohttp import WSMsgType

    kind = {
        "/v1/live/sessions": "live",
        "/v1/realtime?model=gpt-realtime-2.1": "realtime",
    }[path]
    async with connect(kind) as channel:

        async def send():
            async for event in ws:
                if event.type != WSMsgType.TEXT:
                    raise ValueError("unexpected binary")
                await channel.send(json.dumps(json.loads(event.data)))

        async def receive():
            while True:
                data = await channel.recv()
                await ws.send_str(data)
                if json.loads(data)["type"] == "session.closed":
                    return

        tasks = [asyncio.create_task(fn()) for fn in (send, receive)]
        try:
            done, _ = await asyncio.wait(
                tasks, return_when=asyncio.FIRST_COMPLETED, timeout=140
            )
            if not done:
                raise TimeoutError()
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
