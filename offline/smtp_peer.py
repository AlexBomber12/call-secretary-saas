"""Isolated SMTP fixture. Never use outside the synthetic peer."""

import asyncio, base64, datetime, hmac, os, re, ssl, tempfile
from email import policy
from email.parser import BytesParser
from aiohttp import web
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization as ser
from cryptography.hazmat.primitives.asymmetric import ec


def certificate(host):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, host)])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=2))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), False)
        .sign(key, hashes.SHA256())
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with tempfile.NamedTemporaryFile() as f:
        f.write(
            key.private_bytes(
                ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()
            )
        )
        f.write(cert.public_bytes(ser.Encoding.PEM))
        f.flush()
        ctx.load_cert_chain(f.name)
    return ctx, cert.public_bytes(ser.Encoding.DER)


def install(routes, mailbox):
    normal, der = certificate("peer")
    wrong, _ = certificate("invalid.example.invalid")
    stats = dict(mode="ok", messages=0, plaintext_auth=0, auth=0, noop=0, rotated=False)

    @routes.get("/smtp-root")
    async def root(_):
        stats["stage"] = "root"
        tag = hmac.digest(
            os.environ["MCP_FIXTURE_KEY"].encode(), b"smtp-root:" + der, "sha256"
        )
        return web.Response(
            body=der, headers={"X-Fixture": base64.b64encode(tag).decode()}
        )

    @routes.get("/smtp-lab")
    async def observe(_):
        return web.json_response(stats)

    @routes.post("/smtp-lab")
    async def scenario(request):
        stats["mode"] = (await request.json())["mode"]
        return web.Response(status=204)

    async def connection(reader, writer):
        async def send(line):
            writer.write(line.encode() + b"\r\n")
            await writer.drain()

        async def receive():
            line = await asyncio.wait_for(reader.readline(), 6)
            if not line:
                raise EOFError
            return line.decode("ascii").strip()

        try:
            mode = stats["mode"]
            stats["stage"] = "greeting"
            await send("220 peer ESMTP")
            assert (await receive()).startswith("EHLO ")
            await send(
                "250-peer\r\n250 AUTH PLAIN"
                if mode == "clear"
                else "250-peer\r\n250 STARTTLS"
            )
            cmd = await receive()
            if cmd.startswith("AUTH"):
                stats["plaintext_auth"] += 1
            if cmd != "STARTTLS" or mode == "clear":
                return
            stats["stage"] = "starttls"
            await send("220 begin TLS")
            await writer.start_tls(wrong if mode == "wrong-cert" else normal)
            assert (await receive()).startswith("EHLO ")
            await send("250-peer\r\n250 AUTH PLAIN")
            stats["stage"] = "auth"
            auth = await receive()
            assert auth.startswith("AUTH PLAIN ")
            _, sender, token = base64.b64decode(auth.split()[2]).decode().split("\0")
            stats["auth"] += 1
            assert sender.endswith("@example.invalid")
            if mode == "bad-auth" or not re.fullmatch(
                r"fixture-smtp-[AB]-(init|[\w-]{43})", token
            ):
                await send("535 invalid")
                return
            stats.update(sender=sender, rotated=not token.endswith("-init"))
            await send("235 authenticated")
            cmd = await receive()
            if cmd == "NOOP":
                stats["noop"] += 1
                await send("250 ok")
            else:
                assert cmd.startswith(f"MAIL FROM:<{sender}>")
                await send("250 ok")
                rcpt = await receive()
                dest = re.fullmatch(r"RCPT TO:<([\w.+-]+@example\.invalid)>", rcpt)[1]
                if mode == "reject":
                    await send("550 refused")
                    return
                await send("250 ok")
                assert await receive() == "DATA"
                await send("354 ready")
                raw = await reader.readuntil(b"\r\n.\r\n")
                msg = BytesParser(policy=policy.default).parsebytes(raw[:-3])
                assert msg["From"].addresses[0].addr_spec == sender
                assert msg["To"].addresses[0].addr_spec == dest and "Bcc" not in msg
                body = msg.get_content()
                assert msg["From"].addresses[0].display_name == "hellofor.me"
                assert msg["Subject"] in ("hellofor.me test", "hellofor.me login")
                if msg["Subject"] == "hellofor.me test":
                    assert dest == sender and not re.search(r"\d{6}", body)
                else:
                    (code,) = re.findall(r"\b[0-9]{6}\b", body)
                    mailbox.append(dict(email=dest, code=code, contract="proton-smtp"))
                    del mailbox[:-32]
                stats["messages"] += 1
                if mode == "lose":
                    return
                await send("250 queued")
            if await receive() == "QUIT":
                await send("221 bye")
        except (EOFError, ConnectionError, ssl.SSLError, TimeoutError):
            pass
        except Exception:
            print("smtp_fixture_protocol_error", flush=True)
        finally:
            writer.close()

    async def lifecycle(_):
        async with await asyncio.start_server(connection, "0.0.0.0", 1587):
            yield

    return lifecycle
