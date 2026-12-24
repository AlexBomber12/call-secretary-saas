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
from product_broker import Attempt, Partial, serve, needs_plan
import tempfile
import wave
import io
from product_link import PATH

REPORT = (
    "Обувная мастерская сообщает, что сапоги готовы. Завтра помещение закрывается на ремонт. Дата звонка — 2026-12-22 (UTC); местная дата не указана."
    if os.getenv("VOICE_BENCH_MODEL") == "gpt-realtime-2.1"
    else "Синтетический отчёт о телефонном разговоре. Сообщение успешно принято и передано владельцу."
)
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


native_fixture = os.getenv("NATIVE_FIXTURE") == "1"
if native_fixture:
    assert live
    row.update(experiment="native-v1", arm="B")
check_fixture = os.getenv("CHECK_FIXTURE") == "1"
if check_fixture:
    assert live
    row.update(experiment="sufficiency-v1", arm="B")
if os.getenv("TURN_FIXTURE"):
    row.update(experiment="turns-v1")
    if live:
        row.update(arm="C")
if live and os.getenv("TIMING_FIXTURE"):
    row.update(experiment="timing-v1", arm="A")
context_fixture = os.getenv("CONTEXT_FIXTURE")
if live and context_fixture:
    row.update(experiment=context_fixture + "-v1", arm="B")
hangup = asyncio.Event()


class Socket:
    closed = False

    def __init__(self):
        self.input = asyncio.Queue()
        self.output = asyncio.Queue()

    async def send(self, data):
        event = json.loads(data)
        if event["type"] in ("session.instructions.append", "session.thinking.append"):
            assert (event["type"] == "session.thinking.append") == bool(
                context_fixture and event["event_id"] == "check_route"
            )
            if check_fixture and event["delegation_id"] is None:
                assert event["event_id"] == "check_route"
                assert (
                    event["content"]
                    == json.loads(Path("/src/context.json" if context_fixture else "/src/sufficiency.json").read_text())["route"]
                )
            else:
                assert event["delegation_id"] == "del_secretary"
                assert "No external action" in event["content"]
                self.refused = True
            await self.output.put(
                dict(
                    type=event["type"] + "ed",
                    client_event_id=event["event_id"],
                )
            )
            return
        if event["type"] == "session.close":
            if native_fixture:
                assert not getattr(self, "refused", False)
            else:
                assert self.refused
        await self.input.put(data)

    async def recv(self):
        return json.dumps(await self.output.get())

    async def send_json(self, event):
        if event["type"] == "session.input_transcript.delta":
            # Continuous Live output still has PCM queued while the caller speaks.
            await self.output.put(
                dict(
                    type="session.output_audio.delta",
                    delta=base64.b64encode(bytes(4800)).decode(),
                )
            )
        if event["type"] == "session.closed":
            # The Live provider can drain audio after the phone has hung up.
            await asyncio.sleep(4)
        if event["type"] == "input_audio_buffer.speech_started":
            await self.output.put(dict(type="response.created", response={"id": "cut"}))
            await self.output.put(event)
            await self.output.put(
                dict(
                    type="response.done",
                    response=dict(
                        id="cut",
                        status="cancelled",
                        status_details=dict(type="cancelled", reason="turn_detected"),
                        usage=dict(input_tokens=2, output_tokens=1),
                    ),
                )
            )
            return
        if event["type"] == "conversation.item.input_audio_transcription.completed":
            self.final_reply = True
        if event["type"] == "response.done" and getattr(self, "final_reply", False):
            await asyncio.wait_for(hangup.wait(), 15)
            await asyncio.sleep(3.2)
        await self.output.put(event)
        if (
            check_fixture
            and event["type"] == "session.input_transcript.delta"
            and len(event["delta"]) > 3
        ):
            await asyncio.sleep(0.25)
        if event["type"] == "session.started" and native_fixture:
            await self.output.put(
                dict(
                    type="session.delegation.created",
                    delegation=dict(id="d1", target="responses", response_id="r1"),
                )
            )
            for nested in [
                dict(type="response.created", response=dict(id="r1")),
                dict(type="response.output_text.delta", delta="No further question."),
                dict(
                    type="response.completed",
                    response=dict(
                        id="r1",
                        model="gpt-6-luna",
                        usage=dict(input_tokens=86, output_tokens=4),
                    ),
                ),
            ]:
                await self.output.put(
                    dict(type="response.event", delegation_id="d1", event=nested)
                )
        elif event["type"] == "session.started":
            await self.output.put(
                dict(
                    type="session.delegation.created",
                    delegation=dict(id="del_secretary"),
                )
            )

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
    # Exercise both former PBX cutoffs with real paced RTP. Keep the opening
    # identical for the independent acoustic classifier.
    if live and text != "Assistente IA, trascrivo.":
        await emit(ws, text, data, live)

        async def sustain():
            for _ in range(40):
                await asyncio.sleep(3)
                await emit(ws, text, data, live)

        ws.sustain = asyncio.create_task(sustain())
    else:
        await emit(ws, text, data, live)


async def emit(ws, text, data, live):
    await ws.send_json(
        dict(
            type="session.output_transcript.delta"
            if live
            else "response.output_audio_transcript.delta",
            delta=text,
            item_id=text,
            content_index=0,
        )
    )
    data += bytes(-len(data) % 960)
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
            hangup.set()
        await super().send(raw)
        if kind == "session.start":
            await self.queue.put(
                {
                    "type": "session.delegation.created",
                    "delegation": {"id": "del_fixture"},
                }
            )


class Synthetic:
    def check(self, n, snap):
        assert check_fixture and n == 1 and snap["brief"] == row["product"]["title"]
        return {"gap": "route"}

    @contextlib.asynccontextmanager
    async def socket(self, kind):
        if kind == "caller":
            yield DelegatingCaller(lang, [line])
            return
        ws = Socket()
        runner = asyncio.create_task(
            paired_provider.session(ws, lang, speak, model, [], native=native_fixture)
        )
        try:
            yield ws
        finally:
            if hasattr(ws, "sustain"):
                ws.sustain.cancel()
                await asyncio.gather(ws.sustain, return_exceptions=True)
            runner.cancel()
            await asyncio.gather(runner, return_exceptions=True)

    async def summary(self, body):
        if os.getenv("TURN_FIXTURE"):
            assert body["model"] == "gpt-6.3-astra" and body["reasoning"] == {"effort":"low"}
        turns = json.loads(body["input"])["speech"]
        assert " ".join(t["other_party"] for t in turns) == line
        assert turns[0]["assistant_before"] == (
            "Assistente IA, trascrivo." if live else "Я ИИ. Перевожу речь в текст."
        )
        assert json.loads(body["input"])["report_language"] == "ru"
        assert body["instructions"].endswith("Write the final report only in Russian.")
        return {
            "id": "summary",
            "status": "completed",
            "usage": {"input_tokens": 8, "output_tokens": 5},
            "output": [
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": "Heute fällt die Probe aus. Der Saal ist geschlossen."
                            if os.getenv("WRONG_REPORT")
                            else REPORT,
                        }
                    ],
                }
            ],
        }

    async def persist(self, plan, data, receipts):
        assert plan == row and data["report"] == REPORT
        assert data["transcript"] == [line] and len(receipts) == 3
        if not live:
            assert receipts["realtime"]["interrupted"] == ["cut"]
        with (
            wave.open(str(self.partial.path), "rb") as running,
            wave.open(io.BytesIO(data["wav"]), "rb") as final,
        ):
            n = running.getnframes()
            assert n > 0 and final.getnframes() - n in (0, 480)
            assert running.readframes(n) == final.readframes(n)
        assert self.partial.size > 0
        assert data["termination"] == ("time_limit" if live else "silence")
        if live:
            assert data["duration_ms"] == 119000
            print("PASS deadline with closed sessions and verified report", flush=True)
        assert data["linked_task"] == live and data["duration_ms"] >= (
            30000 if live else 6000
        )
        print("PASS isolated pilot", model, direction, flush=True)


if __name__ == "__main__":
    if os.getenv("VM_ONLY") != "ramfs":
        if os.getenv("REHEARSAL") != "yes" or any(
            x.split()[1] == "00000000"
            for x in Path("/proc/net/route").read_text().splitlines()[1:]
        ):
            raise SystemExit("isolated rehearsal only")
    tmp = tempfile.TemporaryDirectory()
    provider = Synthetic()
    provider.out = Path(tmp.name)
    provider.partial = Partial(Path(tmp.name))
    if needs_plan(row):
        expected = dict(brief=row["product"]["title"], plan=dict(
            outcome="Total price", evidence="What is included?", alternative=""))
        (provider.out / "preparation.json").write_text(json.dumps(expected))
    test = Attempt(row, provider)
    try:
        asyncio.run(serve(test, Path(PATH)))
        assert not os.getenv("WRONG_REPORT")
        if native_fixture:
            assert (
                json.loads((provider.out / "native-1.json").read_bytes())[
                    "input_tokens"
                ]
                == 86
            )
            assert not list(provider.out.glob("check*"))
            print("PASS native completion metered without local advisor", flush=True)
        if needs_plan(row):
            assert (provider.out / "plan.applied").exists()
            assert not list(provider.out.glob("check*"))
            print("PASS prepared brief delivered without in-call hints", flush=True)
        if check_fixture:
            assert (provider.out / "check_route.ack").exists()
            print("PASS independent hint acknowledged", flush=True)
    except ValueError:
        if not os.getenv("WRONG_REPORT") or test.failure != "report_language":
            raise
        assert test.receipts["summary"]["output_tokens"] == 5
        assert test.evidence is None and "evidence" not in test.used
        print("PASS wrong-language report withheld", flush=True)
    finally:
        provider.partial.close()
        tmp.cleanup()
        if test.failure and not os.getenv("WRONG_REPORT"):
            print(
                "FAIL broker",
                test.failure,
                sorted(test.used),
                test.location,
                test.events,
                flush=True,
            )
