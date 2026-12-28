"""Synthetic RTP handset sharing only the isolated gateway network namespace."""

import struct
import subprocess
import sys
import time

from caller import call, ulaw
from voice_probe import active


def alaw(sample):
    magnitude = sample if sample >= 0 else -sample - 1
    exponent = max(0, magnitude.bit_length() - 8)
    mantissa = (magnitude >> max(4, exponent + 3)) & 15
    return (exponent << 4 | mantissa) ^ (0xD5 if sample >= 0 else 0x55)


def to_ulaw(code):
    value = code ^ 0x55
    exponent = (value >> 4) & 7
    level = ((value & 15) << 4) + 8
    if exponent:
        level = (level + 256) << (exponent - 1)
    return ulaw(level if value & 128 else -level)


def voice(rtp, addr, start):
    encode = alaw if pcma else ulaw
    payload = 8 if pcma else 0
    decode = bytes(map(to_ulaw, range(256))) if pcma else None
    words = [
        "Buongiorno, sono il corriere. Lascio il pacco al punto di ritiro oggi alle quindici. Non serve richiamare. Grazie.",
        "Buongiorno, chiamo dall'officina. La bicicletta è pronta. Potete ritirarla domani dopo le dieci. Grazie.",
    ][int(phase)]
    raw = subprocess.check_output(
        ["espeak-ng", "--stdout", "-v", "it", "-s", "153", words]
    )[44:]
    sound = bytes(
        encode(struct.unpack_from("<h", raw, 2 * (i * 22050 // 8000))[0])
        for i in range(len(raw) * 4000 // 22050)
    )
    heard = []
    offset = None
    finished = None
    for seq in range(2200):
        ms = round((time.monotonic() - start) * 1000)
        if ms > 45000:
            break
        if offset is None and heard and ms - heard[-1][1] > 850 and ms > 2200:
            offset = 0
            print("greeting received", flush=True)
        frame = b""
        if offset is not None and offset < len(sound):
            frame = sound[offset : offset + 160]
            offset += 160
            if offset >= len(sound):
                finished = ms
        rtp.sendto(
            struct.pack("!BBHII", 128, payload, seq, 20000 + seq * 160, 778)
            + frame.ljust(160, bytes([encode(0)])),
            addr,
        )
        time.sleep(max(0, start + 0.02 * (seq + 1) - time.monotonic()))
        try:
            while True:
                data = rtp.recv(4096)
                if data[1] & 127 == payload:
                    active(
                        heard, ms, data[12:].translate(decode) if pcma else data[12:]
                    )
        except BlockingIOError:
            pass
        if (
            finished
            and ms - finished > 4500
            and ms - heard[-1][1] > 1050
            and heard[-1][1] > finished
        ):
            print("speech delivered", int(heard[-1][1] > finished), flush=True)
            return
    raise AssertionError("no finished exchange")


pcma = sys.argv[2:] == ["pcma"]
phase = sys.argv[1]
contact = sys.stdin.readline().strip()
if phase == "verify":
    uri, digits = contact.split()
    assert len(digits) == 6 and digits.isdecimal()
    call(1, code=digits, contact=uri)
elif phase == "deny":
    call(1, port=5081, contact=contact, reject=403)
elif phase == "wrong":
    call(2, contact=contact, reject=403)
    call(1, contact=contact.split(";")[0], reject=401)
    call(1, contact=contact + "bad", reject=401)
else:
    assert phase in ("0", "1")
    call(
        9 if contact.startswith("sip:+390600009@") else 1,
        contact=contact,
        identity="anonymous" if phase == "0" else "+390600008",
        probe=voice,
        pcma=pcma,
        teardown={},
    )
