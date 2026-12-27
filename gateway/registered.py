#!/usr/bin/python3
"""Disposable registered-line fixture. No carrier credentials or dial targets."""

import hmac
import os
import re
import secrets
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path("/tmp/inbound")
# Same synthetic inventory as checks/journey.py. Never derive ownership from From.
DID = "+390600001"
INGRESS = "line1"


def matches(did, dest, to):
    # CHANNEL(pjsip,local_uri) may render a bracketed name-addr.
    if to.startswith("<") and to.endswith(">"):
        to = to[1:-1]
    address = r"sip:" + re.escape(did) + r"@[a-zA-Z0-9.-]+(?::[0-9]+)?"
    return bool(
        re.fullmatch(address + r";line=[a-zA-Z0-9._~-]+", dest)
        and re.fullmatch(address, to)
    )


def opened(root):
    return (root / "enabled").is_file() and not (root / "drained").exists()


def transition(root, action):
    if action == "arm" and not opened(root) and not (root / "drained").exists():
        (root / "enabled").touch(exist_ok=False)
    elif action == "drain" and opened(root):
        (root / "enabled").rename(root / "drained")
    else:
        raise RuntimeError("stale route change")


def launch():
    import gateway as pilot

    ROOT.mkdir(mode=0o700)
    seed = secrets.token_hex(32)
    password = hmac.digest(seed.encode(), b"line1A", "sha256").hex()
    config = pilot.render("127.0.0.1", 5070, "pilot001", password)
    if (
        config.count("contact_user=pilot001") != 1
        or config.count("bind=0.0.0.0:5060") != 1
    ):
        raise RuntimeError("unexpected registration template")
    config = config.replace("contact_user=pilot001", "contact_user=" + DID)
    # Only the loopback test carrier can deliver signaling.
    config = config.replace("bind=0.0.0.0:5060", "bind=127.0.0.1:5060")
    if [v for v in config.splitlines() if v.startswith("bind=")] != [
        "bind=127.0.0.1:5060"
    ]:
        raise RuntimeError("expected loopback transport")
    Path("/tmp/pilot.conf").write_text(config)
    registrar = subprocess.Popen(
        ["/usr/bin/python3", "-IB", "/offline/registrar.py"],
        env={"SIP_FIXTURE": seed, "CS_LOOPBACK_CONTACT": "1"},
    )
    for _ in range(60):
        if registrar.poll() is not None:
            raise SystemExit("test registrar exited")
        if (ROOT / "registrar-ready").is_file():
            break
        time.sleep(0.05)
    else:
        raise SystemExit("test registrar not ready")
    os.execvp("asterisk", ["asterisk", "-f", "-q"])


def admit():
    import control

    signal.setitimer(signal.ITIMER_REAL, 1.1)
    env = {}
    while line := input().strip():
        key, _, value = line.partition(": ")
        if key in ("agi_callerid", "agi_callingpres"):
            env[key] = value
    dest, to = control.var("DEST"), control.var("TO")
    if not matches(DID, dest, to):
        print("route mismatch", file=sys.stderr)
        return
    caller = env.get("agi_callerid", "")
    pres = env.get("agi_callingpres")
    cid = str(uuid.uuid4())
    with lock(False):
        if not opened(ROOT):
            return
        control.send(
            {
                "id": cid,
                "time": int(time.time() * 1000),
                "ingress": INGRESS,
                "did": DID,
                "caller": control.presented_number(caller, pres, DID),
                "language_prefix": control.language_prefix(caller, pres, DID),
            }
        )
        print("SET VARIABLE CALL_UUID " + cid, flush=True)
        input()


def lock(exclusive):
    import fcntl

    f = (ROOT / "gate").open("a")
    fcntl.flock(f, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
    return f


if __name__ == "__main__":
    os.umask(0o077)
    if os.getenv("PBX_MODE") != "synthetic" or os.getenv("CS_REGISTERED_LAB") != "1":
        raise SystemExit("lab only")
    if sys.argv[1:] == ["launch"]:
        launch()
    elif sys.argv[1:] in (["arm"], ["drain"]):
        with lock(True):
            transition(ROOT, sys.argv[1])
    elif sys.argv[1:] == ["admit"]:
        admit()
    else:
        raise SystemExit(2)
