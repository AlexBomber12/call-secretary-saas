"""Synthetic phone endpoints for the isolated quality VM. Never accepts a dial target."""

import json
import os
import re
import socket
import struct
import subprocess
import time
import uuid

import requests
from caller import call, tone, ulaw
from journey import BASE, login, post
from voice_quality import check_yield, metrics, validate_media

IP = "127.0.0.1"
PEER = "http://peer:8000/scenario/"
SILENCE = b"\xff" * 160


def synth(lang, words):
    raw = subprocess.check_output(
        ["espeak-ng", "--stdout", "-v", lang, "-s", "225", words]
    )[44:]
    return bytes(
        ulaw(struct.unpack_from("<h", raw, 2 * (i * 22050 // 8000))[0])
        for i in range(len(raw) * 4000 // 22050)
    )


def active(intervals, ms, pcm):
    # PCMU magnitude codes, 20 ms frames, bridge only short intra-word gaps.
    if sum((x & 127) < 70 for x in pcm) < 5:
        return
    if intervals and ms <= intervals[-1][1] + 120:
        intervals[-1][1] = max(ms + 20, intervals[-1][1])
    else:
        intervals.append([ms, ms + 20])


def detect(block):
    if len(block) != 800:
        raise ValueError("short return media")
    count = sum(a < 128 <= b for a, b in zip(block, block[1:] + block[:1]))
    if block[:600] != block[200:] or count % 2:
        raise ValueError("ambiguous watermark")
    return (count - 40) // 2


class Phone:
    def __init__(self, marker, lang, words, interrupt=False):
        self.marker = marker
        self.speech = synth(lang, words)
        self.interrupt = interrupt
        self.remote = None

    def __call__(self, sock, addr, start):
        self.start = start
        received, sent, returned = [], [], bytearray()
        # A separate in-band tone closes the remote utterance. No case ID
        # or expected answer is passed to the provider.
        data = (
            self.speech + SILENCE[: (-len(self.speech)) % 160] + tone(self.marker) * 3
        )
        sock.setblocking(False)
        begin = None
        for seq in range(850):
            now = round((time.monotonic() - start) * 1000)
            if (
                begin is None
                and received
                and (
                    (self.interrupt and now - received[0][0] >= 180)
                    or now - received[-1][1] > 420
                )
            ):
                if self.marker==18:
                    # Recover the last 100 ms of sound before the silence gap.
                    pcm=bytes(returned).rstrip(b"\xff\x7f")
                    tail=pcm[-800:]
                    edges=sum(a<128<=b for a,b in zip(tail,tail[1:]))
                    if not 95<=edges<=105:
                        raise ValueError("burst lost its 1 kHz tail")
                begin = seq
            offset = (seq - begin) * 160 if begin is not None else -1
            payload = (
                data[offset : offset + 160] if 0 <= offset < len(data) else SILENCE
            )
            if 0 <= offset < len(self.speech):
                active(sent, now, payload)
            sock.sendto(
                struct.pack("!BBHII", 128, 0, seq, 20000 + 160 * seq, 777) + payload,
                addr,
            )
            time.sleep(max(0, start + (seq + 1) * 0.02 - time.monotonic()))
            try:
                while True:
                    packet, source = sock.recvfrom(4096)
                    if source != addr or packet[1] & 127:
                        continue
                    body = packet[12:]
                    active(received, round((time.monotonic() - start) * 1000), body)
                    returned.extend(body)
            except BlockingIOError:
                pass
            if offset >= len(data) + 12000:
                break
        if not sent or not received:
            raise ValueError("missing phone turn")
        self.remote = detect(bytes(returned[-800:]))
        self.times = metrics(received, sent)
        self.times["opening_span"] = (
            max(b for a, b in received if a < sent[-1][1]) - received[0][0]
        )
        if self.times["reply"] is None:
            raise ValueError("missing audible reply", received, sent, self.remote)


def answer(sip, phone, destination="700"):
    """Single-use PCMU UAS. Only the exact expected loopback request is accepted."""
    sip.settimeout(8)
    packet, source = sip.recvfrom(8192)
    if source[0] != IP or not packet.startswith(f"INVITE sip:{destination}@".encode("ascii")):
        raise ValueError("unexpected lab route")
    msg = packet.decode()

    def header(name):
        return re.search("(?im)^" + name + r": (.*)", msg)[1].strip()

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as rtp:
        rtp.bind((IP, 0))
        remote = (IP, int(re.search(r"m=audio (\d+)", msg)[1]))
        local = f"sip:{destination}@{IP}:5098"
        to = header("To") + ";tag=quality"
        body = "\r\n".join(
            [
                "v=0",
                "o=test 1 1 IN IP4 " + IP,
                "s=lab",
                "c=IN IP4 " + IP,
                "t=0 0",
                f"m=audio {rtp.getsockname()[1]} RTP/AVP 0",
                "a=rtpmap:0 PCMU/8000",
                "a=sendrecv",
                "",
            ]
        )
        response = [
            "SIP/2.0 200 OK",
            "Via: " + header("Via"),
            "From: " + header("From"),
            "To: " + to,
            "Call-ID: " + header("Call-ID"),
            "CSeq: " + header("CSeq"),
            f"Contact: <{local}>",
            "Content-Type: application/sdp",
            f"Content-Length: {len(body)}",
            "",
            body,
        ]
        sip.sendto("\r\n".join(response).encode(), source)
        start = time.monotonic()
        for _ in range(3):
            reply, addr = sip.recvfrom(8192)
            if addr != source or header("Call-ID").encode() not in reply:
                raise ValueError("unexpected lab dialog")
            if reply.startswith(b"ACK "):
                break
            if reply != packet:
                raise ValueError("invalid answer ACK")
            sip.sendto("\r\n".join(response).encode(), source)
        else:
            raise ValueError("missing answer ACK")
        phone(rtp, remote, start)
        uri = re.search("<([^>]+)", header("Contact"))[1]
        bye = [
            f"BYE {uri} SIP/2.0",
            f"Via: SIP/2.0/UDP {IP}:5098;branch=z9hG4bK{uuid.uuid4().hex}",
            "From: " + to,
            "To: " + header("From"),
            "Call-ID: " + header("Call-ID"),
            "CSeq: 2 BYE",
            "Max-Forwards: 70",
            "Content-Length: 0",
            "",
            "",
        ]
        sip.sendto("\r\n".join(bye).encode(), source)
        reply, addr = sip.recvfrom(8192)
        verify_bye(reply, addr, source, header("Call-ID"))


def verify_bye(reply, addr, source, cid):
    fields = reply.split(b"\r\n\r\n", 1)[0].split(b"\r\n")
    def values(name):
        return [v.strip() for h in fields[1:] for k, sep, v in [h.partition(b":")] if sep and k.lower() == name]
    if addr != source or values(b"call-id") != [cid.encode()]:
        raise ValueError("unrelated BYE dialog")
    if fields[0].startswith(b"BYE "):
        raise ValueError("remote BYE before local hangup")
    if not fields[0].startswith(b"SIP/2.0 200 ") or values(b"cseq") != [b"2 BYE"]:
        raise ValueError("missing BYE ACK")


def run():
    if (
        os.getenv("VM_ONLY") != "ramfs"
        or os.getenv("VOICE_PROBE") != "1"
        or os.getenv("MODE") != "synthetic"
        or socket.if_nameindex() != [(1, "lo")]
    ):
        raise SystemExit("requires isolated quality VM")
    owner, other = login(1), login(2)
    controls = set()
    other_leg = None
    short_span = None
    for case, marker, lang, words in [
        ("ignored-interruption", 48, "en", "I will drop off the keys tonight."),
        ("I1", 12, "it", "Sono il corriere. Aspetto tre minuti."),
        ("I1-burst", 18, "it", "Sono il corriere. Aspetto tre minuti."),
        ("I1-long", 16, "it", "Sono il corriere. Aspetto tre minuti."),
        ("I6", 24, "en", "I will drop off the keys tonight."),
        ("O1", 36, "it", "Centocinquanta euro. Il lavoro è a parte."),
    ]:
        phone = Phone(marker, lang, words, case in ("I6", "ignored-interruption"))
        before = {x["id"] for x in owner.get(BASE + "calls").json()}
        mode = {
            "ignored-interruption": "voice-uninterrupted",
            "I1-burst": "voice-burst",
            "I1-long": "voice-long",
        }.get(case, "voice-probe")
        requests.post(PEER + mode, timeout=3).raise_for_status()
        task = None
        if case.startswith("O"):
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sip:
                sip.bind((IP, 5098))
                task = post(
                    owner,
                    "tasks",
                    title="Ask for the total repair price",
                    destination="700",
                    idempotency_key=str(uuid.uuid4()),
                ).json()["id"]
                post(
                    owner, "tasks/" + task + "/confirm", version=1, destination="700"
                ).raise_for_status()
                answer(sip, phone)
        else:
            call(1, probe=phone,identity="+12025550116" if case=="I1-burst" else "anonymous")
        for _ in range(60):
            rows = [
                x for x in owner.get(BASE + "calls").json() if x["id"] not in before
            ]
            if len(rows) == 1 and rows[0]["summary"]:
                break
            time.sleep(0.1)
        else:
            raise ValueError("missing or duplicate outcome")
        (row,) = rows
        validate_media(marker, phone.remote, row["summary"], "desk1")
        assert row["outcome"]=="complete"
        detail=owner.get(BASE+"calls/"+row["id"]).json()
        assert detail["caller"]==("+12025550116" if case=="I1-burst" else None)
        assert "+12025550116" not in json.dumps(rows)
        if other.get(BASE + "calls/" + row["id"]).status_code != 404:
            raise ValueError("foreign result")
        if task:
            (result,) = [x for x in owner.get(BASE + "tasks").json() if x["id"] == task]
            if result["call_id"] != row["id"] or result["result"] != row["summary"]:
                raise ValueError("task result mismatch")
        if case == "ignored-interruption":
            if phone.times["overlap"] <= 300:
                raise ValueError("negative control did not overlap")
            try:
                check_yield(phone.times)
            except ValueError:
                other_leg = phone.remote
                controls.add("interruption")
                continue
            raise ValueError("ignored interruption escaped detection")
        if case == "I6":
            check_yield(phone.times)
        if case=="I1-burst" and phone.times["opening_span"]<7800:
            raise ValueError("burst greeting incomplete")
        if case == "I1-long" and (
            short_span is None or phone.times["opening_span"] <= max(3000, short_span)
        ):
            raise ValueError("long greeting was truncated")
        if case == "I1":
            short_span = phone.times["opening_span"]
            try:
                validate_media(marker, other_leg, row["summary"], "desk1")
            except ValueError:
                controls.add("substitution")
            else:
                raise ValueError("substitution escaped detection")
        phone.times["result"] = round((time.monotonic() - phone.start) * 1000)
        print("VQ " + json.dumps({"case": case, "ms": phone.times}))
    if controls != {"interruption", "substitution"}:
        raise ValueError("missing controls")
    print("VQ " + json.dumps({"release": "BLOCKED", "peer": "scripted"}))


if __name__ == "__main__":
    run()
