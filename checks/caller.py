import socket, time, struct, math, secrets, re, subprocess
from contextlib import closing


def ulaw(x):
    v = min(abs(x) + 132, 32767)
    e = max(0, v.bit_length() - 8)
    return ((e << 4) | ((v >> (e + 3)) & 15)) ^ (127 if x < 0 else 255)


def tone(n):
    return bytes(
        ulaw(int(11000 * math.sin(2 * math.pi * (400 + n * 20) * i / 8000)))
        for i in range(800)
    )


def speech(n):
    wav = subprocess.check_output(
        ["espeak-ng", "--stdout", "-s", "340", "marker " + str(n)]
    )[44:]
    return bytes(
        ulaw(struct.unpack_from("<h", wav, 2 * (i * 22050 // 8000))[0])
        for i in range(len(wav) * 4000 // 22050)
    )


class WrongAudio(AssertionError):
    pass


def verification_ack(msg, cid, tag):
    """Only acknowledge the remote hangup for this pending challenge."""
    if not msg.startswith("BYE sip:"):
        return None
    headers = []
    for key in ("Via", "From", "To", "Call-ID", "CSeq"):
        values = re.findall(rf"(?im)^{key}: *([^\r\n]+)", msg)
        if len(values) != 1:
            return None
        headers.append(values[0].strip())
    via, remote, local, call_id, seq = headers
    if (call_id != cid or not re.fullmatch(r"\d+ BYE", seq)
            or not local.endswith(";tag=" + tag)):
        return None
    return "\r\n".join([
        "SIP/2.0 200 OK", "Via: " + via, "From: " + remote, "To: " + local,
        "Call-ID: " + cid, "CSeq: " + seq, "Content-Length: 0", "", "",
    ])


def call(line, code=None, n=None, gate=None, port=None, identity='anonymous', teardown=None, probe=None,
         *, contact=None, reject=None, pcma=False, answered=None):
    if pcma and probe is None:
        raise ValueError("A-law requires a matching handset probe")
    if probe is not None and (code is not None or n is not None):
        raise ValueError("choose a single media source")
    ip = "127.0.0.1"
    target = (ip, 5060)
    dest = f"sip:+39060000{line}@{ip}"
    if contact is not None and not re.fullmatch(
        r"sip:\+39060000[19]@127\.0\.0\.1:5060(?:;line=[A-Za-z0-9._~-]+)?", contact
    ):
        raise ValueError("unexpected loopback contact")
    port = port or 5060 + line
    tag = secrets.token_hex(8)
    cid = secrets.token_hex(12)
    with (
        closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as sip,
        closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as rtp,
    ):
        sip.bind((ip, port))
        rtp.bind((ip, 0))
        sip.settimeout(4)

        branch = secrets.token_hex(10)

        def send(method, to, body="", uri=contact or dest, *, same_branch=False):
            msg = [
                f"{method} {uri} SIP/2.0",
                f"Via: SIP/2.0/UDP {ip}:{port};branch=z9hG4bK{branch if method=='INVITE' or same_branch else secrets.token_hex(10)}",
                "Max-Forwards: 70",
                f"From: Anonymous <sip:{identity}@anonymous.invalid>;tag={tag}",
                f"To: {to}",
                f"Call-ID: {cid}",
                f"CSeq: {2 if method == 'BYE' else 1} {method}",
                f"Contact: <sip:anonymous@{ip}:{port}>",
            ]
            if body:
                msg.append("Content-Type: application/sdp")
            sip.sendto(
                (
                    "\r\n".join(msg + [f"Content-Length: {len(body)}", "", body])
                ).encode(),
                target,
            )

        sound = speech(n) if n != None else b""
        if gate:
            gate.wait(timeout=10)
        send(
            "INVITE",
            "<" + dest + ">",
            "\r\n".join(
                [
                    "v=0",
                    f"o=test 1 1 IN IP4 {ip}",
                    "s=test",
                    f"c=IN IP4 {ip}",
                    "t=0 0",
                    f"m=audio {rtp.getsockname()[1]} RTP/AVP {8 if pcma else 0} 101",
                    "a=rtpmap:8 PCMA/8000" if pcma else "a=rtpmap:0 PCMU/8000",
                    "a=rtpmap:101 telephone-event/8000",
                    "a=fmtp:101 0-16",
                    "a=sendrecv",
                    "",
                ]
            ),
        )
        while True:
            msg = sip.recv(8192).decode()
            if cid in msg and "1 INVITE" in msg and not msg.startswith("SIP/2.0 1"):
                break
        if reject is not None:
            assert contact and reject in (401,403,404,603)
            assert msg.startswith(f"SIP/2.0 {reject} "), msg[:14]
            send("ACK", re.search("(?im)^To: (.*)", msg)[1].strip(),same_branch=True)
            return
        assert msg.startswith("SIP/2.0 200"), msg[:14]
        to = re.search("(?im)^To: (.*)", msg)[1].strip()
        uri = re.search("(?im)^Contact: <([^>]+)", msg)[1]
        send("ACK", to, uri=uri)
        addr = (ip, int(re.search("m=audio (\\d+)", msg)[1]))
        start = time.monotonic()
        if answered is not None:
            answered[line] = start
        packet = 0
        late_ms = 0
        ts = 20000
        media = bytearray()
        first = None
        rtp.setblocking(False)

        def frame(pt, body, t):
            nonlocal packet, first, late_ms
            if teardown is not None:
                late_ms = max(late_ms, round(1000 * (time.monotonic() - start) - 20 * packet))
            rtp.sendto(
                struct.pack("!BBHII", 128, pt, packet, t, 777 + line) + body, addr
            )
            packet += 1
            # Do not compress key presses after a scheduling pause in the lab.
            if code and contact:
                time.sleep(0.02)
            else:
                time.sleep(max(0, start + 0.02 * packet - time.monotonic()))
            try:
                while True:
                    x = rtp.recv(4096)
                    if x[1] & 127 == 0:
                        media.extend(x[12:])
                        if first is None and any(b not in (255, 127) for b in x[12:]):
                            first = time.monotonic() - start
            except BlockingIOError:
                pass

        if probe is not None:
            probe(rtp, addr, start)
        else:
            for i in range(17):
                frame(0, b"\xff" * 160, ts)
                ts += 160
            if code:
                for digit in code:
                    for j in range(8):
                        frame(
                            229 if j == 0 else 101,
                            struct.pack(
                                "!BBH",
                                int(digit),
                                138 if j >= 5 else 10,
                                min(j + 1, 6) * 160,
                            ),
                            ts,
                        )
                    ts += 1280
                    for _ in range(7 if contact else 4):
                        frame(0, b"\xff" * 160, ts)
                        ts += 160
                if contact:
                    # The verifier closes AudioSocket after its transaction commits.
                    # Wait for the PBX's BYE instead of racing it with a local BYE.
                    deadline = time.monotonic() + 3
                    while (left := deadline - time.monotonic()) > 0:
                        sip.settimeout(left)
                        try:
                            packet_in, source = sip.recvfrom(8192)
                        except TimeoutError:
                            break
                        if source == target:
                            ack = verification_ack(packet_in.decode(), cid, tag)
                            if ack:
                                sip.sendto(ack.encode(), target)
                                return
                    raise AssertionError("no verification BYE for this call")
                time.sleep(0.15)
            else:
                data = (
                    (tone(n) * 5 + sound + b"\xff" * 3200) if n != None else b"\xff" * 24000
                )
                for pos in range(0, len(data) - 159, 160):
                    frame(0, data[pos : pos + 160], ts)
                    ts += 160
        sent = time.monotonic()
        send("BYE", to, uri=uri)
        if teardown is not None:
            remote_bye = False
            while True:
                left = sent + 0.5 - time.monotonic()
                assert left > 0, "SIP BYE acknowledgement deadline"
                sip.settimeout(left)
                try:
                    reply = sip.recv(8192).decode()
                except TimeoutError:
                    raise AssertionError("SIP BYE not acknowledged") from None
                if verification_ack(reply, cid, tag):
                    remote_bye = True
                if cid in reply and "2 BYE" in reply:
                    # Fail even if the PBX hung up first. Keep only synthetic counters.
                    assert reply.startswith("SIP/2.0 200"), (
                        "handset BYE", line, n, reply[:11], remote_bye, len(media),
                        round((sent - start) * 1000), "max pacing lag ms", late_ms,
                    )
                    teardown[line] = (sent, time.monotonic() - sent)
                    break
        if code:
            return
        if n == None:
            return first
        assert len(media) >= 800, ("missing return PCM", len(media), "fixture", line, n,
                                   "max pacing lag ms", late_ms)
        block = media[-800:]
        freq = sum(a < 128 <= b for a, b in zip(block, block[1:]))
        # Complete the period. Adjacent markers must never share a decision boundary.
        freq += int(block[-1] < 128 <= block[0])
        if freq != 40 + 2 * n:
            raise WrongAudio("return frequency", freq, n, "PCMU samples", len(media), "first packet", first)
        return first
