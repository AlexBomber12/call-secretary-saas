"""Read the pinned transport into memory only. Do not initialize a legacy store."""

import subprocess, sys, types, asyncio, struct, math, time, statistics
from pathlib import Path

if len(sys.argv) > 2:
    sys.path.insert(0, str(Path(sys.argv[2]).resolve()))
import audioop

pin = "bdc88c7ce877efe0338f5172b04ca7ec548becf2"


def source(name):
    return subprocess.check_output(
        ["git", "-C", sys.argv[1], "show", pin + ":src/call_secretary/" + name + ".py"]
    )


assert b"RATE = 24000" in source("audio")
audio = types.ModuleType("call_secretary.audio")
audio.RATE = 24000
audio.AudioError = RuntimeError
sys.modules["call_secretary.audio"] = audio
legacy = {}
exec(compile(source("sip_audio"), "pinned:sip_audio.py", "exec"), legacy)


class Peer:
    def __init__(self):
        self.body = bytearray()

    def write(self, b):
        assert b[0] == 16 and int.from_bytes(b[1:3], "big") == len(b) - 3
        self.body.extend(b[3:])

    async def drain(self):
        pass


async def run():
    durations = []
    for i in range(20):
        r = asyncio.StreamReader()
        peer = Peer()
        service = legacy["SipAudio"](r, peer)
        raw = b"".join(
            struct.pack(
                "<h", int(11000 * math.sin(2 * math.pi * (400 + 20 * i) * k / 8000))
            )
            for k in range(800)
        )
        for k in range(0, len(raw), 320):
            r.feed_data(bytes([16, 1, 64]) + raw[k : k + 320])
        r.feed_data(bytes(3))
        start = time.monotonic()
        while pcm := await service.read():
            await service.write(pcm)
        durations.append(time.monotonic() - start)
        assert len(peer.body) == 1600
        samples = struct.unpack("<800h", peer.body)
        assert (
            abs(sum(a < 0 <= b for a, b in zip(samples, samples[1:])) - (40 + 2 * i))
            <= 1
        )
    print(
        "PASS pinned SipAudio read/write 20/20 marker windows; median paced ms",
        round(1000 * statistics.median(durations), 1),
    )


asyncio.run(run())
