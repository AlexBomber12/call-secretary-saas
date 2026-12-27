#!/usr/bin/python3
import time, os, hmac, base64, json, socket, uuid, sys, signal, struct, pathlib


def send(v, *, key=None):
    raw = json.dumps(v).encode()
    if key is None:
        key = os.environ["CONTROL_KEY"].encode()
    msg = (
        base64.urlsafe_b64encode(hmac.digest(key, raw, "sha256")).rstrip(b"=")
        + b" "
        + raw
    )
    with socket.create_connection(("voice", 9091), timeout=0.7) as s:
        s.sendall(struct.pack("!H", len(msg)) + msg)
        if s.recv(2) != b"OK":
            raise ValueError()


def presented_number(number, presentation, did=None):
    # Asterisk presentation bits 0..3 mean allowed. Unknown or restricted
    # identities must not influence the greeting, even if digits are present.
    import re
    if presentation not in ("0", "1", "2", "3"):
        return None
    # National format is meaningful only on a verified Italian route.
    # Preserve the geographic zero. Never interpret 00 as a local prefix.
    if did and did.startswith("+39") and re.fullmatch(r"(?:3[0-9]{9}|0[1-9][0-9]{4,9})", number):
        return "+39" + number
    match = re.fullmatch(r"(?:[+]|00)([1-9][0-9]{3})[0-9]{3,11}", number)
    return "+"+number.lstrip("+").removeprefix("00") if match else None


def language_prefix(number, presentation, did=None):
    caller=presented_number(number,presentation,did)
    return caller[1:5] if caller else None


def var(key):
    print("GET VARIABLE " + key, flush=True)
    return input().partition("(")[2].rstrip(")")


spool = pathlib.Path("/var/spool/asterisk/events")
if __name__ == "__main__" and sys.argv[1] == "replay":
    for file in list(spool.glob("*.evt"))[:128]:
        try:
            if time.time() - file.stat().st_mtime < 3:
                continue
            send(dict(id=file.stem, time=int(time.time() * 1000), event=True))
            file.unlink()
        except Exception:
            break
elif __name__ == "__main__":
    signal.setitimer(signal.ITIMER_REAL, 1.1)
    env = {}
    while line := input().strip():
        key, _, value = line.partition(": ")
        if key in ("agi_callerid", "agi_callingpres"):
            env[key] = value
    if sys.argv[1] == "place":
        import re
        attempt = uuid.UUID(sys.argv[2]).hex
        entry = pathlib.Path("/dev/shm/cs-originate") / (attempt+".route")
        route = json.loads(entry.read_text())
        entry.unlink()
        channel = route["channel"]
        if not (0 < route["deadline"]-time.time() <= 11 and
                re.fullmatch(r"PJSIP/(?:700|[+][1-9][0-9]{6,14})@lab-line[123]",channel)):
            sys.exit(1)
        print("SET VARIABLE CS_TARGET " + channel, flush=True)
        input()
        sys.exit(0)
    if sys.argv[1] == "outbound":
        token = sys.argv[2]
        if len(token) != 33 or token[0] not in "123":
            sys.exit(1)
        cid = str(uuid.UUID(token[1:]))
        # Read only the one-shot commitment, never a caller-selected target.
        stamp = json.loads((pathlib.Path("/var/lib/cs-sip") / (uuid.UUID(cid).hex+".dial")).read_text())
        send(dict(id=cid, time=int(time.time()*1000), ingress="line"+token[0],
                  did="+39060000"+token[0], outbound=True, target_hash=stamp["target_hash"],
                  language_prefix=stamp["language_prefix"]))
        print("SET VARIABLE CALL_UUID " + cid, flush=True)
        input()
        sys.exit(0)
    route = sys.argv[1]
    did = "+39060000" + route[-1]
    cid = str(uuid.uuid4())
    path = spool / (cid + ".evt")
    if len(list(spool.glob("*.evt"))) >= 1024:
        (spool / "overflow").touch()
        sys.exit(1)
    path.touch()
    try:
        import re

        pair = [var(k) for k in ("DEST", "TO")]
        if not all(re.match(r"^<?sip:" + re.escape(did) + "@", x) for x in pair):
            sys.exit(1)
        send(dict(id=cid, time=int(time.time() * 1000), ingress=route, did=did,
                  caller=presented_number(env.get("agi_callerid",""),env.get("agi_callingpres"), did),
                  language_prefix=language_prefix(env.get("agi_callerid", ""),
                                                  env.get("agi_callingpres"), did)))
        path.unlink(missing_ok=True)
        print("SET VARIABLE CALL_UUID " + cid, flush=True)
        input()
    except Exception as e:
        print(type(e).__name__, file=sys.stderr)
        sys.exit(1)
