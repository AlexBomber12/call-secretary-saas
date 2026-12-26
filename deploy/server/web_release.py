"""Owner-run web-only update of the existing hellofor.me pilot."""
import json
import os
from pathlib import Path
import signal
import socket
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import upgrade_login as login

OLD = "cs-operator-hello-web:v1"
NEW = "cs-operator-lean-web:v1"
FLAGS = ["up", "-d", "--no-deps", "--force-recreate", "--no-build",
         "--pull", "never", "web"]


def switch(run, verify, previous, candidate):
    try:
        run(candidate + FLAGS)
        verify(NEW)
    except BaseException:
        print("Restoring previous web image", flush=True)
        run(previous + FLAGS)
        verify(OLD)
        raise


def restore(run, state, original, candidate, base):
    if state and state[0] not in {original, candidate}:
        raise RuntimeError("Unexpected deployment")
    if state != (original, True):
        run(base + FLAGS)


def dependencies(p):
    result = {}
    for role in ("api", "postgres", "witness", "voice", "asterisk", "site-tunnel", "identity-relay"):
        cid = p.run(p.NEW + ["ps", "-q", role], True)
        p.need(cid and cid.isalnum(), "Missing or ambiguous service: " + role)
        result[role] = cid
    return result


def release(mode):
    p = login.previous()
    p.DIR = p.ROOT / "hello-v1"
    p.HOST = "hellofor.me"
    p.ENV["PILOT_ORIGIN"] = "https://" + p.HOST
    rt = HERE / "runtime"
    p.NEW = p.BASE + ["-f", rt / "compose.yaml", "-f", p.ROOT / "carrier.json",
                      "-f", rt / "site.yaml", "-f", p.DIR / "bridge.json",
                      "-f", rt / "login.yaml"]
    overlay = HERE.parents[1] / "lean.json"
    candidate = p.NEW + ["-f", overlay]
    receipt = overlay.with_name("lean-recovery.json")
    if mode == "rollback":
        saved = json.loads(receipt.read_text())
        before = p.identity()
        p.offline(before)
        p.need(saved["line"] == before and saved["dependencies"] == dependencies(p),
               "Pilot changed since replacement")
    else:
        before = p.preflight()
    config = json.loads(p.run(p.NEW + ["config", "--format", "json"], True))
    web = config["services"]["web"]
    p.need(web["image"] == OLD and web["build"]["target"] == "siteweb"
           and not web.get("ports") and set(web["networks"]) == {"edge", "site_origin"}
           and config["services"]["api"]["image"] == "cs-operator-hello-api:v1",
           "Expected the original hellofor.me pilot")
    original = p.run(p.DOCKER + ["image", "inspect", "-f", "{{.Id}}", OLD], True)

    def running():
        return p.run(p.DOCKER + ["inspect", "-f", "{{.Image}}", "cs-operator-web-1"], True)

    def verify(image):
        expected = original if image == OLD else built
        p.need(running() == expected, "Unexpected running web image")
        login.verify(p)
        p.need(p.preflight() == before, "Operator or line changed")

    if mode == "rollback":
        current = p.run(p.DOCKER + ["image", "inspect", "-f", "{{.Id}}", NEW], True)
        p.need((original, current) == (saved["original"], saved["candidate"]), "Image tag changed")
        cid = p.run(p.NEW + ["ps", "--all", "-q", "web"], True)
        state = None
        if cid:
            status = p.run(p.DOCKER + ["inspect", "-f", "{{.Image}} {{.State.Running}}", cid], True)
            image, active = status.split()
            state = (image, active == "true")
        restore(p.run, state, original, current, p.NEW)
        verify(OLD)
        return
    verify(OLD)
    overlay.write_text(json.dumps({"services": {"web": {"image": NEW}}}))
    p.run(candidate + ["build", "web"])
    built = p.run(p.DOCKER + ["image", "inspect", "-f", "{{.Id}}", NEW], True)
    p.need(built != original, "No new web image")
    verify(OLD)
    receipt.write_text(json.dumps({"line": before, "dependencies": dependencies(p),
                                   "original": original, "candidate": built}))
    switch(p.run, verify, p.NEW, candidate)


def main():
    import fcntl
    if (os.getuid() or socket.gethostname().split(".")[0].lower() != "server"
            or sys.argv[1:] not in (["install"], ["rollback"])
            or HERE.parents[1].parent != login.ROOT):
        raise SystemExit("Run as root on SERVER from /opt/cs-operator/<release> with install or rollback")
    os.umask(0o077)

    def interrupted(*args):
        raise SystemExit("Interrupted")

    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, interrupted)
    with (login.ROOT / "site.lock").open("a") as first, (login.ROOT / "login.lock").open("a") as second:
        for lock in (first, second):
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        release(sys.argv[1])
    print("Verified hellofor.me web " + sys.argv[1])


if __name__ == "__main__":
    main()
