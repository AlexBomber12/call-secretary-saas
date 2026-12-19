"""Same SIP caller and markers as journey. No model, network adapter or live store."""

import asyncio, os, struct, time, subprocess
from pathlib import Path
from decimal import Decimal
from caller import call
from call_secretary.calls import CallController
from call_secretary.config import Family, Profile, IngressRoute
from call_secretary.sip_audio import SipAudio
from call_secretary.routing import Incoming, SIP_INGRESS
from call_secretary.storage import Store

assert os.listdir("/sys/class/net") == ["lo"]
conf = Path("/etc/asterisk/pjsip.conf")
conf.write_text(
    conf.read_text()
    .replace("0.0.0.0:5060", "127.0.0.1:5060")
    .replace(
        "direct_media=no",
        "direct_media=no\nmedia_address=127.0.0.1\nbind_rtp_to_media_address=yes",
    )
)
profiles = tuple(
    Profile(f"desk{i}", f"desk{i}", (), "hello", "test", "en", True, str(i))
    for i in range(1, 4)
)
routes = tuple(
    IngressRoute(SIP_INGRESS, p.id, "+39060000" + p.telegram_chat_id, True)
    for p in profiles
)
family = Family(profiles, routes, "hello", Decimal(1), "UTC", 300)
store = Store(Path("/tmp/synthetic"))
dialplan = Path("/etc/asterisk/extensions.conf")
dialplan.write_text(
    "".join(
        f"""[line{i}]
exten => +39060000{i},1,Answer(0,i)
 same => n,AudioSocket(00000000-0000-4000-8000-00000000000{i},127.0.0.1:9092)
 same => n,Hangup()
"""
        for i in range(1, 4)
    )
)
results = asyncio.Queue()


async def receive(reader, writer):
    try:
        assert await reader.readexactly(3) == b"\x01\x00\x10"
        line = (await reader.readexactly(16))[-1]
        ctl = CallController(
            store, family, Incoming(SIP_INGRESS, None, f"+39060000{line}")
        )
        audio = SipAudio(reader, writer)
        data = bytearray()
        sent = False
        while pcm := await audio.read():
            if sent:
                continue
            data.extend(pcm)
            if len(data) < 4800:
                continue
            block = bytes(data[:4800])
            del data[:4800]
            samples = struct.unpack("<2400h", block)[::3]
            if any(max(samples[i : i + 40]) < 2000 for i in range(0, 800, 40)):
                continue
            count = sum(a < 0 <= b for a, b in zip(samples, samples[1:] + samples[:1]))
            if count % 2 or count < 40:
                continue
            marker = f"marker-{(count - 40) // 2} / {ctl.profile.id}"
            await ctl.text("test", "caller", marker, False, time.time())
            for _ in range(4):
                await audio.write(block)
            sent = True
        ctl.finish()
        assert sent
        job = store.claim_job("summary_jobs")
        assert job["call_id"] == ctl.cid
        (text,) = store.transcript(ctl.cid)
        assert store.complete_summary(
            ctl.cid,
            job["lease_token"],
            {"report": text["text"]},
            ctl.profile.telegram_chat_id,
        )
        row = store.claim_job("outbox")
        assert row["call_id"] == ctl.cid and row["text"] == text["text"]
        store.delivery_complete(row["id"], row["lease_token"])
        results.put_nowait((row["text"], row["chat_id"]))
    except Exception as exc:
        results.put_nowait(exc)
    finally:
        writer.close()


async def run():
    times = []
    async with await asyncio.start_server(receive, "127.0.0.1", 9092):
        for _ in range(60):
            await asyncio.sleep(0.25)
            output = subprocess.run(
                ["asterisk", "-rx", "pjsip show endpoints"], capture_output=True
            ).stdout
            if b"line3" in output:
                break
        else:
            raise RuntimeError("no PJSIP endpoints")
        subprocess.run(
            ["asterisk", "-rx", "core waitfullybooted"], check=True, timeout=30
        )
        for n in range(20):
            line = n % 3 + 1
            latency = await asyncio.to_thread(call, line, None, n)
            result = await asyncio.wait_for(results.get(), 4)
            if isinstance(result, Exception):
                raise result
            assert result == (f"marker-{n} / desk{line}", str(line))
            times.append(latency)
    print(
        "PASS pinned 20 sequential SIP calls, returned PCM, routed transcript, summary and outbox 20/20; p50/p95 seconds",
        sorted(times)[9],
        sorted(times)[18],
    )


subprocess.run(["asterisk", "-V"], check=True)
with subprocess.Popen(
    ["asterisk", "-f", "-q"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
) as pbx:
    try:
        asyncio.run(run())
    finally:
        pbx.kill()
