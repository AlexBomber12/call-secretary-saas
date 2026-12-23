"""Closed-vocabulary offline Realtime peer. Receives no case ID or scoring key."""

import asyncio
import base64
import struct
import uuid

from acoustic import classify, references
from controlled import LINES, action


async def session(ws, lang, speak, model=None, receipts=None, *, native=False):
    live = bool(model and model.startswith("gpt-live-"))
    token = str(uuid.uuid4())
    identity = {"id": token, "model": model}
    index = 0
    configured = False
    templates = references(lang, False)
    greeting = {
        "it": "Assistente IA, trascrivo.",
        "ru": "Я ИИ. Перевожу речь в текст.",
    }[lang]
    audio = bytearray()
    heard = []
    silent = 0
    opened = False

    async def reply(text):
        if not model or live:
            await speak(ws, text, lang=lang, live=live)
            return
        response = {"id": str(uuid.uuid4())}
        await ws.send_json({"type": "response.created", "response": response})
        await speak(ws, text, lang=lang)
        await ws.send_json(
            {
                "type": "response.done",
                "response": {
                    **response,
                    "status": "completed",
                    "usage": {"input_tokens": 20, "output_tokens": 7},
                },
            }
        )
        if not index:
            receipts.append(identity)

    async for msg in ws:
        event = msg.json()
        if not configured and model:
            if event["type"] != ("session.start" if live else "session.update"):
                raise ValueError("wrong handshake")
            s = event["session"]
            if (
                s["audio"]["output"]["voice"] != "marin"
                or f"Opening language: {lang}." not in s["instructions"]
            ):
                raise ValueError("voice or language")
            if live:
                delegation = {"type": "client"}
                if native:
                    import json
                    from pathlib import Path

                    delegation = json.loads(Path("/src/native.json").read_text())[
                        "delegation"
                    ]
                if (
                    s["model"] != model
                    or s["store"] is not False
                    or s["input"][0]["role"] != "developer"
                    or "Begin" not in s["input"][0]["content"][0]["text"]
                    or s["delegation"] != delegation
                    or "tools" in s
                ):
                    raise ValueError("invalid live profile")
                if model == "gpt-live-1.2":
                    import os
                    expected = "medium" if os.getenv("TIMING_FIXTURE") else "low"
                    if s.get("speech_eagerness") != expected:
                        raise ValueError("wrong reply timing")
                    identity["speech_eagerness"] = s["speech_eagerness"]
                await ws.send_json({"type": "session.started", "session": identity})
                await speak(ws, greeting, lang=lang, live=True)
                opened = True
            elif (
                s["tools"] != []
                or s["audio"]["input"]["transcription"]["model"] != "gpt-transcribe"
            ):
                raise ValueError("invalid realtime profile")
            configured = True
        if live and event["type"] == "session.close":
            if index:
                receipts.append(identity)
            await ws.send_json(
                {
                    "type": "session.closed",
                    "session": identity,
                    "reason": "close_requested",
                    "usage": {"seconds": 5},
                }
            )
            return
        if live and event["type"] not in (
            "session.start",
            "session.input_audio.append",
        ):
            raise ValueError("invalid live event")
        if event["type"] == "session.update":
            await ws.send_json({"type": "session.updated", "session": identity})
        if event["type"] == "response.create" and not opened:
            opened = True
            await reply(greeting)
        if event["type"] != (
            "session.input_audio.append" if live else "input_audio_buffer.append"
        ):
            continue
        audio.extend(base64.b64decode(event["audio"]))
        while len(audio) >= 4800:
            samples = struct.unpack("<2400h", audio[:4800])[::3]
            del audio[:4800]
            loud = max(map(abs, samples)) > 650
            if not loud and not heard:
                continue
            if not heard and not live:
                await ws.send_json({"type": "input_audio_buffer.speech_started"})
            heard.extend(samples)
            if len(heard) > 80000:
                raise ValueError("unbounded input")
            silent = 0 if loud else silent + 1
            if silent < 5:
                continue
            key = classify(heard, templates)
            heard.clear()
            silent = 0
            if not key:
                await ws.send_json({"type": "error"})
                return
            line = LINES[lang][key]
            if live:
                for i, chunk in enumerate([line[:3], line[3:]]):
                    start = index * 2000 + i * 300
                    await ws.send_json(
                        {
                            "type": "session.input_transcript.delta",
                            "delta": chunk,
                            "start_ms": start,
                            "end_ms": start + 300,
                        }
                    )
            else:
                await ws.send_json(
                    {
                        "type": "conversation.item.input_audio_transcription.completed",
                        "transcript": line,
                    }
                )
            index += 1
            # Both base-price branches leave the same pause for a remote hang-up.
            if key == "base":
                await asyncio.sleep(0.8)
                if ws.closed:
                    return
            await reply(LINES[lang][action(key)])
