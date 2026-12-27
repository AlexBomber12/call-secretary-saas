"""Disposable loopback SIP test peer. Port 5071 deliberately refuses every request."""

import hashlib
import hmac
import os
import re
import secrets
import select
import socket
from pathlib import Path

sockets = []
for port in (5070, 5071):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0" if os.environ.get("CS_DISPOSABLE_REGISTRAR") == "1" else "127.0.0.1", port))
    sockets.append(sock)
realm = "family.invalid"
nonce = secrets.token_hex(16)
if os.getenv("CS_LOOPBACK_CONTACT") == "1" and sockets[0].getsockname()[0]=="127.0.0.1":
    Path("/tmp/inbound/registrar-ready").touch(exist_ok=False)


def digest(s):
    return hashlib.md5(s.encode(), usedforsecurity=False).hexdigest()


def respond(packet, sock):
    lines = packet.decode("ascii").split("\r\n")
    if not lines[0].startswith("REGISTER "):
        return
    headers = {
        k.lower(): v.strip()
        for k, v in (line.split(":", 1) for line in lines[1:] if ":" in line)
    }
    fields = [
        "Via: " + headers["via"],
        "From: " + headers["from"],
        "To: " + headers["to"] + ";tag=lab",
        "Call-ID: " + headers["call-id"],
        "CSeq: " + headers["cseq"],
    ]
    status = "403 Forbidden"
    if sock == sockets[0]:
        if "authorization" not in headers:
            status = "401 Unauthorized"
            fields.append(
                f'WWW-Authenticate: Digest realm="{realm}", nonce="{nonce}", algorithm=MD5'
            )
        else:
            auth = dict(re.findall(r'(\w+)="([^"]*)"', headers["authorization"]))
            user = auth["username"]
            uri = lines[0].split()[1]
            for i in ("line1", "line2", "line3"):
                for slot in "AB":
                    pw = hmac.digest(
                        os.environ["SIP_FIXTURE"].encode(),
                        (i + slot).encode(),
                        "sha256",
                    ).hex()
                    a = digest(f"{user}:{realm}:{pw}")
                    expected = digest(f"{a}:{nonce}:" + digest("REGISTER:" + uri))
                    if hmac.compare_digest(auth["response"], expected):
                        status = "200 OK"
                        expires = headers.get("expires", "120")
                        fields.extend(
                            [
                                "Contact: "
                                + headers["contact"]
                                + ";expires="
                                + expires,
                                "Expires: " + expires,
                            ]
                        )
                        receipt = Path("/tmp/registrar-confirmed")
                        if (os.getenv("CS_LOOPBACK_CONTACT") == "1" and sock.getsockname()[0]=="127.0.0.1") or os.getenv("CS_CAPTURE_CONTACT")=="1":
                            Path("/tmp/loopback-contact").write_text(headers["contact"])
                        recent = (
                            receipt.read_text().splitlines()[-31:]
                            if receipt.exists()
                            else []
                        )
                        receipt.write_text(
                            "\n".join([*recent, f"{user} {i} {slot} {expires}"]) + "\n"
                        )
    return (
        "\r\n".join(["SIP/2.0 " + status, *fields, "Content-Length: 0", "", ""])
    ).encode()


while True:
    for sock in select.select(sockets, [], [])[0]:
        raw, addr = sock.recvfrom(8192)
        try:
            response = respond(raw, sock)
            if response:
                sock.sendto(response, addr)
        except (UnicodeError, KeyError, ValueError, IndexError):
            continue
