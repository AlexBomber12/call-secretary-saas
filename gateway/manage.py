"""Private lab-only control plane. No operator-supplied paths, CLI or network destinations."""

import hmac
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path("/var/lib/cs-sip")
ROOT.mkdir(mode=0o700, exist_ok=True)
STATE = ROOT / "state.json"
CONF = Path("/etc/asterisk/family-managed.conf")
KEY = os.environ["PBX_KEY"].encode()
if len(KEY) != 64 or os.environ.get("PBX_MODE") != "synthetic":
    raise RuntimeError("lab disabled")
LINES = ("line1", "line2", "line3")


def write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data.encode())
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save(state):
    write(STATE, json.dumps(state, sort_keys=True))


def read():
    return json.loads(STATE.read_text())


def render(profiles):
    result = "; Managed loopback registrations only\n"
    for line, p in sorted(profiles.items()):
        if (
            line not in LINES
            or p["slot"] not in ("A", "B")
            or p["port"] not in (5070, 5071)
            or p["transport"] != "udp"
            or p["host"] != "sip.example.invalid"
        ):
            raise ValueError()
        if not re.fullmatch(
            "[a-z0-9][a-z0-9-]{0,62}", p["account"]
        ) or not re.fullmatch("[1-9][0-9]{0,17}", str(p["revision"])):
            raise ValueError()
        name = f"cs-{line}-v{p['revision']}"
        account = p["account"]
        password = hmac.digest(
            os.environ["SIP_FIXTURE"].encode(), (line + p["slot"]).encode(), "sha256"
        ).hex()
        uri = f"127.0.0.1:{p['port']}"
        result += f"""[{name}-auth]
type=auth
auth_type=userpass
username={account}
password={password}
[{name}]
type=registration
transport=transport
outbound_auth={name}-auth
server_uri=sip:{uri}
client_uri=sip:{account}@{uri}
contact_user={line}
expiration=120
max_random_initial_delay=0
retry_interval=30
max_retries=1
"""
    return result


def cli(cmd):
    return subprocess.check_output(
        ["asterisk", "-rx", cmd], text=True, timeout=2, stderr=subprocess.DEVNULL
    )


def inspect(profiles):
    endpoints = cli("pjsip show endpoints")
    regs = cli("pjsip show registrations")
    if not all(
        re.search(r"Endpoint:\s+" + name + r"(?:/|\s)", endpoints) for name in LINES
    ):
        return False
    desired = {f"cs-{line}-v{p['revision']}" for line, p in profiles.items()}
    rows = [line for line in regs.splitlines() if "/sip:" in line]
    return (
        len(rows) == len(desired)
        and all(
            any(
                r.strip().startswith(name + "/sip:127.0.0.1:5070") and "Registered" in r
                for r in rows
            )
            for name in desired
        )
        and ("No objects found" in regs or "Objects found:" in regs)
    )


def activate(profiles):
    try:
        write(CONF, render(profiles))
        cli("module reload res_pjsip.so")
        cli("module reload res_pjsip_outbound_registration.so")
        for _ in range(16):
            time.sleep(0.2)
            if inspect(profiles):
                return True
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return False


def finish(s, q, result):
    line = q["line"]
    s["heads"][line] = {"epoch": q["epoch"], "id": q["id"], "result": result}
    s.pop("pending", None)
    save(s)
    return result


def originate(q, *, carrier_routes=None):
    from dial import target, receipt as stamp, dispatch_valid
    import uuid

    route = q["line"]
    attempt = uuid.UUID(q["attempt"]).hex
    if route not in LINES or not dispatch_valid(q, time.time()):
        raise ValueError()
    channel = target(q["destination"], route, carrier_routes=carrier_routes)
    # Persist a one-shot receipt before handing the attempt to the PBX.
    now = time.time()
    for path in ROOT.glob("*.dial"):
        if now - path.stat().st_mtime > 60:
            path.unlink()
    receipt = ROOT / (attempt + ".dial")
    if receipt.exists():
        return "submitted"
    write(receipt, json.dumps(stamp(q["destination"])))
    # Never include the number in process arguments or the persistent receipt.
    # The local channel consumes a volatile single-use route before Dial.
    scratch = Path("/dev/shm/cs-originate")
    scratch.mkdir(mode=0o700, exist_ok=True)
    for old in scratch.glob("*.route"):
        if now-old.stat().st_mtime>15:
            old.unlink(missing_ok=True)
    entry = scratch / (attempt+".route")
    with entry.open("x") as f:
        json.dump({"channel":channel, "deadline":min(q["deadline"], q["dispatch_until"] / 1000)}, f)
    if not dispatch_valid(q, time.time()):
        raise ValueError()
    cli(f"channel originate Local/1{attempt}@cs-place/n extension {route[-1]}{attempt}@outbound")
    return "submitted"


def operate(q):
    if "originate" in q:
        return originate(q["originate"])
    s = read()
    line = q["line"]
    if line not in LINES:
        raise ValueError()
    head = s["heads"].get(line, {"epoch": 0})
    previous = s["profiles"]
    if "pending" in s:
        if not activate(previous):
            return "blocked"
        finish(s, s["pending"], "restored")
        head = s["heads"].get(line, {"epoch": 0})
    if q["id"] == head.get("id"):
        return head["result"] if inspect(previous) else "blocked"
    if q["epoch"] != head["epoch"] + 1 or q["before"] != previous.get(line, {}).get(
        "revision", 0
    ):
        return "blocked"
    if CONF.read_text() != render(previous) or not inspect(previous):
        return "blocked"
    if time.time() > q["deadline"] or any(
        c.startswith("PJSIP/" + line + "-")
        for c in cli("core show channels concise").splitlines()
    ):
        return finish(s, q, "refused")
    candidate = previous.copy()
    if q["profile"] is None:
        candidate.pop(line, None)
    else:
        candidate[line] = q["profile"]
    render(candidate)
    s["pending"] = q
    save(s)
    if activate(candidate):
        s["profiles"] = candidate
        return finish(s, q, "applied" if q["action"] == "apply" else "reverted")
    if activate(previous):
        return finish(s, q, "restored")
    return "blocked"


def sign(data):
    return hmac.digest(KEY, data, "sha256").hex()


class Control(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if self.path != "/control" or not 1 <= n <= 4096:
                raise ValueError()
            raw = self.rfile.read(n)
            if not hmac.compare_digest(sign(raw), self.headers.get("X-Proof", "")):
                return self.send_error(403)
            req = json.loads(raw)
            if abs(time.time() - req["at"]) > 15:
                raise ValueError()
            if "command" in req:
                data = {"outcome": operate(req["command"])}
            else:
                s = read()
                data = {
                    "healthy": "pending" not in s
                    and CONF.read_text() == render(s["profiles"])
                    and inspect(s["profiles"]),
                    "heads": {k: v["epoch"] for k, v in s["heads"].items()},
                    "versions": {k: v["revision"] for k, v in s["profiles"].items()},
                }
            body = json.dumps({"nonce": req["nonce"], **data}).encode()
            self.send_response(200)
            self.send_header("X-Proof", sign(body))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            self.send_error(503)


class PrivateServer(HTTPServer):
    def get_request(self):
        s, a = super().get_request()
        s.settimeout(3)
        return s, a


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        if not STATE.exists():
            save({"profiles": {}, "heads": {}})
        write(CONF, render(read()["profiles"]))
    else:
        PrivateServer(("0.0.0.0", 9094), Control).serve_forever()
