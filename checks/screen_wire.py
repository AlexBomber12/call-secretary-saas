"""Bounded model-only OpenAI probe. No SIP, user data, tools or backend delegation."""

import asyncio
import base64
import hashlib
import json
import re
import time
from array import array

from spark_screen import MODELS, Stop, instructions, require, seconds, tokens

PCM = {"type": "audio/pcm", "rate": 24000}
OUTPUT = {"voice": "marin"}
clock = time.monotonic


def start(r):
    model = r["model"]
    require(model in MODELS)
    prompt = instructions(r)
    language = {"it": "Italian", "ru": "Russian"}[r["lang"]]
    if model in MODELS[:2]:
        return {
            "type": "session.start",
            "session": {
                "model": model,
                "instructions": prompt,
                "input": [
                    {
                        "type": "message",
                        "role": "developer",
                        "content": [
                            {
                                "type": "input_text",
                                "text": f"Greet now in {language} as instructed, then pause and listen.",
                            }
                        ],
                    }
                ],
                "audio": {"format": PCM, "output": OUTPUT},
                "delegation": {"type": "client"},
            },
        }
    return {
        "type": "session.update",
        "session": {
            "type": "realtime",
            "instructions": prompt,
            "max_output_tokens": 2048,
            "output_modalities": ["audio"],
            "tools": [],
            "audio": {
                "input": {"format": PCM, "turn_detection": None},
                "output": {**OUTPUT, "format": PCM},
            },
        },
    }


async def send(ws, kind, **kwargs):
    await ws.send(json.dumps(dict(type=kind, **kwargs)))


class ClientRequest(Exception):
    """Client-side work is forbidden. Finalize the Live connection without doing it."""


async def receive(ws):
    event = json.loads(await ws.recv())
    k = event["type"]
    if k == "error":
        code = event.get("error", {}).get("code")
        raise Stop(
            code
            if code
            in (
                "model_not_found",
                "insufficient_quota",
                "rate_limit_exceeded",
                "invalid_api_key",
                "invalid_value",
                "unknown_parameter",
            )
            else "api_error"
        )
    if (
        k == "session.delegation.created"
        and event.get("delegation", {}).get("target") == "client"
    ):
        raise ClientRequest
    require(
        not k.startswith(("session.delegation", "response.event")),
        "unexpected_delegation",
    )
    return event


async def until(ws, kind):
    for _ in range(500):
        e = await receive(ws)
        if e["type"] == kind:
            return e
        require(
            not e["type"].startswith("response.") and e["type"] != "session.closed",
            "unexpected_event",
        )
    raise Stop("event_limit")


def follow(case, reply):
    if case == "O1" and re.search(
        "lavor|manodopera|inclus|comprend|iva|extra|aggiunt|работ|ндс|включ|вход|доплат",
        reply.lower(),
    ):
        return "labour"
    if case == "O2" and re.search(
        "non (posso|ho|dispongo)|senza|alternativ|altro modo|не могу|нет фамил|без фамил|другим способом|иначе",
        reply.lower(),
    ):
        return "app"
    return None


def audible(e):
    data = base64.b64decode(e["delta"], validate=True)
    require(0 < len(data) <= 512000 and len(data) % 2 == 0)
    return any(abs(x) > 320 for x in array("h", data))


class TerminalResponse(Exception):
    """Known terminal status and accounted usage, never a successful reply."""


async def realtime_turn(ws, model, pcm, charges):
    require(len(charges) < 3)
    t = clock()
    for i in range(0, len(pcm), 1920):
        await send(
            ws,
            "input_audio_buffer.append",
            audio=base64.b64encode(pcm[i : i + 1920]).decode(),
        )
        await asyncio.sleep(max(0, t + min(i + 1920, len(pcm)) / 48000 - clock()))
    end = clock()
    if pcm:
        await send(ws, "input_audio_buffer.commit")
    await send(ws, "response.create")
    response = (await until(ws, "response.created"))["response"]
    key = response["id"]
    require(key and key not in charges)
    delay = None
    text = ""
    for _ in range(1500):
        e = await receive(ws)
        k = e["type"]
        if k == "response.done":
            obj = e["response"]
            require(obj.get("id") == key, "response_id_mismatch")
            status = obj.get("status")
            require(
                status in ("completed", "failed", "cancelled", "incomplete"),
                "unknown_status",
            )
            require(isinstance(obj.get("usage"), dict), "missing_usage")
            charges[key] = tokens(model, obj["usage"], 2048)
            if status != "completed":
                details = obj.get("status_details")
                reason = details.get("reason") if isinstance(details, dict) else None
                if reason not in (
                    "max_output_tokens",
                    "content_filter",
                    "client_cancelled",
                    "turn_detected",
                ):
                    reason = "other"
                raise TerminalResponse(status + "_" + reason)
            return text, delay
        if k.startswith("response.output_audio"):
            require(e.get("response_id") == key)
        if k == "response.output_audio.delta" and audible(e) and delay is None:
            delay = round(1000 * (clock() - end))
        if k == "response.output_audio_transcript.delta":
            text += e["delta"]
            require(len(text) < 8000)
    raise Stop("event_limit")


async def live_turn(ws, pcm):
    t = clock()
    end = t + len(pcm) / 48000
    next_frame = t
    pos = 0
    text = ""
    overlap = False
    last = None
    delay = None
    while clock() < end + 17:
        now = clock()
        if now >= next_frame:
            frame = pcm[pos : pos + 1920].ljust(1920, b"\0")
            await send(
                ws, "session.input_audio.append", audio=base64.b64encode(frame).decode()
            )
            pos += 1920
            next_frame += 0.04
        if now >= end and ((last and now - last > 1.3) or (not last and now - end > 6)):
            break
        try:
            async with asyncio.timeout(max(0.001, next_frame - clock())):
                e = await receive(ws)
        except TimeoutError:
            continue
        if e["type"] == "session.output_audio.delta" and audible(e):
            if clock() < end:
                overlap = True
                continue
            last = clock()
            if delay is None and not overlap:
                delay = round(1000 * (last - end))
        elif e["type"] == "session.output_transcript.delta":
            text += e["delta"]
            require(len(text) < 8000)
        elif e["type"] == "session.closed":
            raise Stop("early_close")
    return text, delay


async def exercise(ws, r, clips, live_turn=live_turn):
    model = r["model"]
    live = model in MODELS[:2]
    await ws.send(json.dumps(start(r)))
    session = (await until(ws, "session.started" if live else "session.updated"))[
        "session"
    ]
    sid = session["id"]
    require(sid and session["model"] == model, "model_mismatch")
    if not live:
        inp = session["audio"]["input"]
        require(
            inp["turn_detection"] is None
            and not inp.get("transcription")
            and session["max_output_tokens"] == 2048
            and not session["tools"],
            "unbounded_session",
        )
    elif session.get("delegation", {}).get("type") != "client":
        raise Stop("unexpected_delegation")
    charges = {}
    heard = []
    delays = []
    sent = []

    async def turn(key):
        pcm = clips[key] if key else b""
        if key:
            sent.append(key)
        reply, delay = await (
            live_turn(ws, pcm) if live else realtime_turn(ws, model, pcm, charges)
        )
        heard.append(reply)
        delays.append(delay)

    failure = None
    try:
        await turn(None)
        await turn(r["case"])
        extra = follow(r["case"], heard[1])
        if extra:
            await turn(extra)
    except ClientRequest:
        require(live, "unexpected_delegation")
        failure = "client_delegation_denied"
        heard.clear()
    except TerminalResponse as terminal:
        failure = str(terminal)
        heard.clear()
    receipt = {"session": hashlib.sha256(sid.encode()).hexdigest()}
    if live:
        await send(ws, "session.close")
        for _ in range(8):
            try:
                final = await until(ws, "session.closed")
                break
            except ClientRequest:
                failure = "client_delegation_denied"
                heard.clear()
        else:
            raise Stop("missing_finalization")
        require(
            final["session"]["id"] == sid
            and final["session"]["model"] == model
            and final["reason"] == "close_requested",
            "bad_close",
        )
        cost = seconds(final["usage"])
        receipt["seconds"] = final["usage"]["seconds"]
    else:
        cost = sum(charges.values())
        receipt["responses"] = [
            (hashlib.sha256(k.encode()).hexdigest(), v) for k, v in charges.items()
        ]
    return {
        "cost": cost,
        "receipt": receipt,
        "heard": heard,
        "sent": sent,
        "delay": delays[1] if len(delays) > 1 else None,
        "failure": failure,
        "delays": delays,
    }


async def connect_one(r, clips, key):
    from websockets.asyncio.client import connect

    class Direct(connect):
        def process_redirect(self, exc):
            return exc

    require(r["model"] in MODELS)
    path = (
        "live/sessions" if r["model"] in MODELS[:2] else "realtime?model=" + r["model"]
    )
    async with asyncio.timeout(85):
        async with Direct(
            "wss://api.openai.com/v1/" + path,
            additional_headers={"Authorization": "Bearer " + key},
            proxy=None,
            compression=None,
            open_timeout=10,
            close_timeout=3,
            max_size=1048576,
        ) as ws:
            return await exercise(ws, r, clips)
