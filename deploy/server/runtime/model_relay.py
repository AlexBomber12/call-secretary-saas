"""Isolated voice and report service. No carrier network, no model tools, no retries."""

import asyncio
import base64
import json
import logging
import os
import re
import sys

import aiohttp
from aiohttp import web

LIVE = "gpt-live-1.2"
REPORT = "gpt-6.3-astra"


def require(ok):
    if not ok:
        raise ValueError("provider contract")


async def serve(provider, ledger=None):
    # One writer for each socket. Admission is synchronous up to increment.
    counts = {"live": 0, "report": 0}

    def select(role, name):
        return provider if name == "default" else provider.select(role, name)

    async def accept(request):
        role = "live" if request.method == "GET" else "report"
        if ledger is None and counts[role] >= 2:
            raise web.HTTPTooManyRequests()
        counts[role] += 1
        print("claimed", role, counts[role], flush=True)
        try:
            account = select(role, request.headers.get("X-Account", "default"))
            if ledger:
                claim = ledger.claim(role, request.headers["X-Call"])
            if role == "report":
                data = await request.json()
                require(
                    set(data)
                    <= {
                        "input",
                        "instructions",
                        "model",
                        "store",
                        "reasoning",
                        "max_output_tokens",
                    }
                    and data["model"] == REPORT
                    and data["store"] is False
                    and 0 < data["max_output_tokens"] <= 1200
                    and len(json.dumps(data, ensure_ascii=False).encode()) <= 16384
                )
                async with asyncio.timeout(18):
                    receipt = await account.report(data)
                require(receipt["model"] == REPORT and receipt["status"] == "completed")
                print(
                    "report receipt",
                    int(receipt["usage"]["input_tokens"]),
                    int(receipt["usage"]["output_tokens"]),
                    flush=True,
                )
                if ledger:
                    ledger.finish(
                        claim,
                        {
                            k: int(receipt["usage"][k])
                            for k in ("input_tokens", "output_tokens")
                        },
                    )
                return web.json_response(receipt)
            ws = web.WebSocketResponse(max_msg_size=32768, compress=False)
            await ws.prepare(request)
            async with asyncio.timeout(255 if ledger else 55):
                first = await ws.receive_json(timeout=3)
                s = first["session"]
                require(
                    first["type"] == "session.start"
                    and s["model"] == LIVE
                    and s["store"] is False
                    and s["speech_eagerness"] == "low"
                    and s["delegation"] == {"type": "client"}
                    and s["audio"]["output"]["voice"] in ("marin", "cedar")
                    and not s.get("tools")
                    and len(json.dumps(first).encode()) <= 16384
                )
                seconds = await account.voice(ws, first)
                if ledger:
                    ledger.finish(claim, {"seconds": float(seconds)})
            return ws
        except (
            ValueError,
            KeyError,
            TypeError,
            TimeoutError,
            OSError,
            aiohttp.ClientError,
            ExceptionGroup,
        ) as e:
            status = getattr(e, "status", None)
            category = f"HTTP{status}" if isinstance(status, int) else type(e).__name__
            print("stopped", role, category, flush=True)
            raise web.HTTPBadGateway() from None

    async def health(request):
        try:
            for role in ("live", "report"):
                select(role, request.headers.get("X-" + role + "-Account", "default"))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return web.Response(status=503)
        return web.Response(
            status=204
            if request.path == "/ready"
            or (ledger.available() if ledger else max(counts.values()) < 2)
            else 503
        )

    runners = []
    for path, method, url in [
        ("/live/live.sock", "GET", "/v1/live/sessions"),
        ("/report/report.sock", "POST", "/v1/responses"),
    ]:
        app = web.Application(client_max_size=32768)
        app.router.add_get("/ready", health)
        app.router.add_get("/admit", health)
        app.router.add_route(method, url, accept)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        runners.append(runner)
        await web.UnixSite(runner, path).start()
        os.chmod(path, 0o666)
    print("ready", flush=True)
    await asyncio.Event().wait()


def decline(event, pending):
    key = event.get("delegation_id")
    require(
        key in pending
        and event
        == {
            "type": "session.instructions.append",
            "event_id": pending[key],
            "delegation_id": key,
            "content": "No external action was taken. Continue within your original instructions. Do not claim a result.",
        }
    )
    del pending[key]


class OpenAI:
    def __init__(self, key, *, max_audio_seconds=50):
        self.max_audio_seconds = max_audio_seconds
        require(re.fullmatch(r"sk-[A-Za-z0-9_-]{16,512}", key))
        self.headers = {"Authorization": "Bearer " + key}

    def select(self, role, name):
        from pathlib import Path
        from inventory import select_ai

        return OpenAI(
            select_ai(Path("/run/secrets/openai"), name, role),
            max_audio_seconds=self.max_audio_seconds,
        )

    async def report(self, request):
        async with (
            aiohttp.ClientSession(trust_env=False) as client,
            client.post(
                "https://api.openai.com/v1/responses",
                headers=self.headers,
                json=request,
                allow_redirects=False,
            ) as response,
        ):
            response.raise_for_status()
            require(response.status == 200)
            return await response.json()

    async def voice(self, ws, first):
        trace = aiohttp.TraceConfig()

        async def reject(*_):
            raise ValueError("redirect")

        trace.on_request_redirect.append(reject)
        async with (
            aiohttp.ClientSession(trace_configs=[trace], trust_env=False) as client,
            client.ws_connect(
                "wss://api.openai.com/v1/live/sessions",
                headers=self.headers,
                max_msg_size=131072,
            ) as remote,
        ):
            await remote.send_json(first)
            pending = {}
            sequence = 0

            async def upload():
                total = 0
                while True:
                    event = await ws.receive_json()
                    if event == {"type": "session.close"}:
                        await remote.send_json(event)
                        return
                    if event["type"] == "session.instructions.append":
                        decline(event, pending)
                        await remote.send_json(event)
                        continue
                    require(
                        event["type"] == "session.input_audio.append"
                        and set(event) == {"type", "audio"}
                    )
                    total += len(base64.b64decode(event["audio"], validate=True))
                    require(total <= self.max_audio_seconds * 48000)
                    await remote.send_json(event)

            async with asyncio.TaskGroup() as group:
                group.create_task(upload())
                while True:
                    event = await remote.receive_json()
                    if event["type"] == "error":
                        raise ValueError("provider rejected")
                    if event["type"] == "session.delegation.created":
                        sequence += 1
                        token = event["delegation"]["id"]
                        require(sequence <= 4 and token not in pending)
                        pending[token] = "secretary_decline_" + str(sequence)
                    await ws.send_json(event)
                    if event["type"] == "session.closed":
                        print(
                            "voice receipt",
                            float(event["usage"]["seconds"]),
                            flush=True,
                        )
                        return event["usage"]["seconds"]


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    if sys.argv[1:] == ["service"]:
        from pathlib import Path

        sys.path.insert(0, "/opt")
        from service_limits import Ledger

        config = Path("/run/secrets/model-limits").read_text()
        os.umask(0o077)
        ledger = Ledger.configured("/state/usage.sqlite", config)
        asyncio.run(
            serve(
                OpenAI(
                    Path("/run/secrets/model-key").read_text().strip(),
                    max_audio_seconds=245,
                ),
                ledger,
            )
        )
    else:
        require(len(sys.argv) == 1)
        asyncio.run(serve(OpenAI(sys.stdin.readline(520).strip())))
