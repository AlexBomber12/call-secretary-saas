"""Run with offline/compose.py inbound in the isolated WSL lab."""
import re
import time
from pathlib import Path


def exercise(run):
    def gateway(*args):
        return run("exec","-T","asterisk",*args,read=True).decode().strip()

    for _ in range(30):
        contact=gateway("sh","-c","if test -f /tmp/loopback-contact; then cat /tmp/loopback-contact; fi")
        if contact:
            break
        time.sleep(.4)
    assert re.fullmatch(r"<sip:\+390600001@127\.0\.0\.1:5060;line=[A-Za-z0-9._~-]+>",contact)
    assert gateway("cat","/tmp/registrar-confirmed").endswith(" 120")

    def handset(phase):
        try:
            run("run","--rm","--no-deps","-T","acceptance","python3","-Bu","/checks/registered_call.py",phase,contact[1:-1])
        except Exception:
            logs=run("logs","--no-color","asterisk","voice","peer",read=True)
            for label in ["Error loading module","route mismatch","ingress_denial","stream_closed",
                           "Permission denied","Traceback","not registered","Failed to execute","Unable to execute"]:
                if label.encode() in logs:
                    print(label,flush=True)
            raise

    def switch(action):
        gateway("python3","-B","/gateway/registered.py",action)

    handset("closed")
    switch("arm")
    handset("run")
    start=time.monotonic()
    switch("drain")
    handset("drained")
    assert "0 active channels" in gateway("asterisk","-rx","core show channels count")
    gateway("asterisk","-rx","pjsip send unregister pilot")
    for _ in range(30):
        if gateway("cat","/tmp/registrar-confirmed").endswith(" 0"):
            break
        time.sleep(.3)
    else:
        raise AssertionError("missing unregister receipt")
    run("stop","asterisk")
    duration=time.monotonic()-start
    assert duration<300
    print("PASS drain, refusal and unregister in",round(duration,2),"seconds",flush=True)
    run("restart","voice","api")
    run("run","--rm","--no-deps","-T","--entrypoint","node","browser","--input-type=module","-e",Path("checks/inbound.mjs").read_text())
