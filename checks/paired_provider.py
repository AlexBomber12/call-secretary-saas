"""Closed-vocabulary offline Realtime peer. Receives no case ID or scoring key."""

import asyncio
import base64
import struct

from acoustic import classify, references
from controlled import LINES, action


async def session(ws, lang, speak):
    templates = references(lang, False)
    greeting = {
        "it": "Assistente IA, trascrivo.",
        "ru": "Я ИИ. Перевожу речь в текст.",
    }[lang]
    audio = bytearray()
    heard = []
    silent = 0
    opened = False
    async for msg in ws:
        event = msg.json()
        if event["type"] == "session.update":
            await ws.send_json({"type": "session.updated"})
        if event["type"] == "response.create" and not opened:
            opened = True
            await speak(ws, greeting, lang=lang)
        if event["type"] != "input_audio_buffer.append":
            continue
        audio.extend(base64.b64decode(event["audio"]))
        while len(audio) >= 4800:
            samples = struct.unpack("<2400h", audio[:4800])[::3]
            del audio[:4800]
            loud = max(map(abs, samples)) > 650
            if not loud and not heard:
                continue
            if not heard:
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
            await ws.send_json(
                {
                    "type": "conversation.item.input_audio_transcription.completed",
                    "transcript": LINES[lang][key],
                }
            )
            # Both base-price branches leave the same pause for a remote hang-up.
            if key == "base":
                await asyncio.sleep(0.8)
                if ws.closed:
                    return
            await speak(ws, LINES[lang][action(key)], lang=lang)
