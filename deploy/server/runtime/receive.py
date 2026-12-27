#!/usr/bin/python3
import signal
import time
import uuid
from pathlib import Path

import control

import gateway


def main():
    signal.setitimer(signal.ITIMER_REAL, 1.1)
    env = {}
    while line := input().strip():
        k, _, v = line.partition(": ")
        if k in ("agi_callerid", "agi_callingpres"):
            env[k] = v
    route = gateway.inbound()
    if not route or not gateway.matches(
        route["did"], control.var("DEST"), control.var("TO")
    ):
        return
    number = env.get("agi_callerid", "")
    pres = env.get("agi_callingpres")
    did = route["did"]
    cid = str(uuid.uuid4())
    control.send(
        {
            "id": cid,
            "time": int(time.time() * 1000),
            "ingress": route["ingress"],
            "did": did,
            "revision": int(Path("/tmp/revision").read_text()),
            "caller": control.presented_number(number, pres, did),
            "language_prefix": control.language_prefix(number, pres, did),
        },
        key=(gateway.ROOT / "control").read_bytes(),
    )
    print("SET VARIABLE CALL_UUID " + cid, flush=True)
    input()


if __name__ == "__main__":
    main()
