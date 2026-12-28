"""Deterministic model contract, deliberately no API key or Internet."""

import asyncio
import base64
import math
import secrets
import struct
import sys

sys.path.insert(0, "/offline")
from model_relay import LIVE, REPORT, OpenAI, decline, serve


class Local:
    def __init__(self):
        self.counter = 0

    def select(self, role, name):
        # Resolve the actual credentials through the production adapter. Never open its transports.
        candidate = OpenAI("sk-synthetic-bootstrap-only").select(role, name)
        assert candidate.headers["Authorization"] == "Bearer sk-synthetic-test-" + name
        assert name == {"live": "voice-next", "report": "reports-next"}[role]

        class Selected:
            async def voice(_, ws, first):
                print("used", role, name, flush=True)
                return await self.voice(ws, first)

            async def report(_, request):
                print("used", role, name, flush=True)
                return await self.report(request)

        return Selected()

    async def report(self, request):
        text = (
            "Курьер оставит посылку в пункте выдачи в пятнадцать часов."
            if self.counter == 1
            else "Мастер сообщил, что велосипед можно забрать завтра после десяти часов."
        )
        if self.counter == 3:
            text = "Книгу можно вернуть в библиотеку до пятницы."
        return {
            "model": REPORT,
            "status": "completed",
            "id": secrets.token_hex(8),
            "usage": {
                "input_tokens": 40,
                "output_tokens": 30,
                "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
            },
            "output": [
                {"type": "message", "content": [{"type": "output_text", "text": text}]}
            ],
        }

    async def voice(self, ws, first):
        self.counter += 1
        session = {
            "model": LIVE,
            "id": secrets.token_hex(12),
            "speech_eagerness": "low",
        }
        await ws.send_json({"type": "session.started", "session": session})
        block = struct.pack(
            "<480h",
            *(int(7000 * math.sin(2 * math.pi * 400 * i / 24000)) for i in range(480)),
        )

        async def tone():
            for _ in range(28):
                await ws.send_json(
                    {
                        "type": "session.output_audio.delta",
                        "delta": base64.b64encode(block).decode(),
                    }
                )

        await tone()
        await ws.send_json(
            {"type": "session.delegation.created", "delegation": {"id": "test1"}}
        )
        pending = {"test1": "secretary_decline_1"}
        audio = 0
        silence = 0
        replied = False
        while True:
            e = await ws.receive_json()
            if e["type"] == "session.instructions.append":
                decline(e, pending)
                await ws.send_json(
                    {
                        "type": "session.instructions.appended",
                        "client_event_id": e["event_id"],
                    }
                )
                continue
            if e["type"] == "session.close":
                assert not pending
                print("voice receipt 10", flush=True)
                await ws.send_json(
                    {
                        "type": "session.closed",
                        "session": session,
                        "usage": {"seconds": 10},
                        "reason": "close_requested",
                    }
                )
                return 10
            raw = base64.b64decode(e["audio"])
            if max(memoryview(raw).cast("h"), default=0) > 200:
                audio += 1
                silence = 0
            else:
                silence += 1
            if audio >= 60 and silence >= 65 and not replied:
                replied = True
                text = (
                    "Corriere, pacco alle quindici."
                    if self.counter == 1
                    else "Bicicletta pronta domani alle dieci."
                )
                if self.counter == 3:
                    text = "Restituisca il libro in biblioteca entro venerdì."
                await ws.send_json(
                    {
                        "type": "session.input_transcript.delta",
                        "delta": text,
                        "start_ms": 1500,
                        "end_ms": 3600,
                    }
                )
                await tone()
                audio += 1


if __name__ == "__main__":
    from service_limits import Ledger

    ledger = (
        Ledger("/report/fixture.sqlite", 2, 3) if sys.argv[1:] == ["ledger"] else None
    )
    if sys.argv[1:] == ["managed"]:
        import os
        from pathlib import Path

        snapshot = Path("/run/provider/current")
        assert snapshot.stat().st_uid == os.geteuid()
        assert snapshot.stat().st_mode & 0o777 == 0o400
        with snapshot.open("rb"):
            pass
        ledger = Ledger("/report/fixture.sqlite", 3, 3)
    asyncio.run(serve(Local(), ledger))
