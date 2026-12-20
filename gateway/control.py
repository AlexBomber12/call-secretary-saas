#!/usr/bin/python3
import time, os, hmac, base64, json, socket, uuid, sys, signal, struct, pathlib


def send(v):
    raw = json.dumps(v).encode()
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
    while input().strip():
        pass
    if sys.argv[1] == "outbound":
        token = sys.argv[2]
        if len(token) != 33 or token[0] not in "123":
            sys.exit(1)
        cid = str(uuid.UUID(token[1:]))
        send(dict(id=cid, time=int(time.time()*1000), ingress="line"+token[0],
                  did="+39060000"+token[0], outbound=True))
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
        send(dict(id=cid, time=int(time.time() * 1000), ingress=route, did=did))
        path.unlink(missing_ok=True)
        print("SET VARIABLE CALL_UUID " + cid, flush=True)
        input()
    except Exception as e:
        print(type(e).__name__, file=sys.stderr)
        sys.exit(1)
