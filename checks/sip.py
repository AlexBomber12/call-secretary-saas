"""Exercise operator endpoints and independently read Asterisk's loaded configuration."""

import concurrent.futures
import hmac
import json
import os
import subprocess
import time
import uuid
from pathlib import Path

import requests
from caller import call
from journey import BASE, login, post

assert os.environ["VM_ONLY"] == "ramfs" and os.listdir("/sys/class/net") == ["lo"]
op, other = login(0), login(0)


def raw_control(cmd=None):
    v = {"nonce": "lab", "at": int(time.time())}
    if cmd:
        v["command"] = cmd
    raw = json.dumps(v).encode()
    return requests.post(
        "http://asterisk:9094/control",
        data=raw,
        headers={
            "X-Proof": hmac.digest(os.environ["PBX_KEY"].encode(), raw, "sha256").hex()
        },
        timeout=16,
    ).json()


def cli(cmd):
    return subprocess.check_output(["asterisk", "-rx", cmd], text=True, timeout=4)


def registrations():
    return cli("pjsip show registrations")


def status(i):
    return next(x for x in op.get(BASE + "admin/sip").json() if x["line"] == lines[i])


def save(i, version, port=5070):
    v = {
        "target": "sip-" + lines[i],
        "slot": "A",
        "version": version,
        "host": "sip.example.invalid",
        "transport": "udp",
        "port": port,
        "account": "desk" + str(i),
    }
    p = post(op, "admin/config/preview", **v)
    assert p.ok
    assert post(op, "admin/config", **v, proof=p.json()["proof"]).ok


def plan(i, action="apply"):
    s = status(i)
    v = {"line": lines[i], "epoch": s["epoch"], "version": s["draft"], "action": action}
    p = post(op, "admin/sip/preview", **v)
    assert p.ok, p.status_code
    return dict(v, proof=p.json()["proof"])


def finish(i, outcome):
    for _ in range(120):
        s = status(i)
        if s["outcome"] != "pending":
            break
        time.sleep(0.2)
    assert s["outcome"] == outcome, (s["outcome"], s["active"])
    return s


def execute(i, action="apply", expected="applied"):
    assert post(op, "admin/sip", **plan(i, action)).ok
    return finish(i, expected)


assert requests.get(BASE + "admin/sip").status_code == 401
assert requests.post("http://asterisk:9094/control", json={}).status_code == 403
for n in (1, 2, 3):
    assert post(
        op,
        "admin/lines",
        did="+39060000" + str(n),
        ingress="line" + str(n),
        secret_ref="sim" + str(n),
    ).ok
lines = {int(x["ingress"][-1]): x["id"] for x in op.get(BASE + "admin/lines").json()}
assert "Registered" not in registrations()
save(1, 0)
before = registrations()
stale = plan(1)
assert registrations() == before and status(1)["epoch"] == 0
save(1, 1)
assert post(op, "admin/sip", **stale).status_code == 409
assert post(op, "admin/sip", **dict(plan(1), proof="bad")).status_code == 409
print("PASS operator SIP preview without mutation, forged and stale plans denied")
plans = [plan(1), plan(1)]
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    assert sorted(
        pool.map(
            lambda p: post(p[0], "admin/sip", **p[1]).status_code,
            zip([op, other], plans),
        )
    ) == [200, 409]
assert finish(1, "applied")["active"] == 2
assert "cs-line1-v2" in registrations() and "Registered" in registrations()
assert "desk1" in Path("/tmp/registrar-confirmed").read_text()
assert "password" not in op.get(BASE + "admin/sip").text
print(
    "PASS competing applies, PJSIP registration and independent synthetic registrar receipt"
)

save(2, 0)
assert execute(2)["active"] == 1
save(1, 2, 5071)
assert execute(1, expected="restored")["active"] == 2
assert "cs-line1-v2" in registrations() and "cs-line1-v3" not in registrations()
assert "cs-line2-v1" in registrations()
print(
    "PASS rejected registration restored last verified revision and preserved sibling"
)
save(1, 3)
assert execute(1)["active"] == 4
assert execute(1, "rollback", "reverted")["active"] == 2
assert "cs-line1-v2" in registrations() and "cs-line1-v4" not in registrations()
assert execute(2, "rollback", "reverted")["active"] == 0
assert "cs-line2-" not in registrations()
assert "cs-line1-v2" in registrations()
assert "line3" in cli("pjsip show endpoints")
print("PASS explicit rollback to prior registration and baseline on separate lines")


def sql(q):
    return subprocess.check_output(
        ["psql", "-XAt", "-v", "ON_ERROR_STOP=1", "-c", q], text=True
    ).strip()


# Replay a committed gateway receipt after loss of the acknowledgement at the API.
command = json.loads(
    sql(
        "select command from sip_changes where line='"
        + lines[2]
        + "' order by epoch desc limit 1"
    )
)
receipt = Path("/tmp/registrar-confirmed").read_text()
assert raw_control(command)["outcome"] == "reverted"
assert Path("/tmp/registrar-confirmed").read_text() == receipt
assert raw_control(dict(command, id="stale"))["outcome"] == "blocked"
print(
    "PASS duplicate gateway command returned stored receipt and older epoch was fenced"
)


inv = post(op, "admin/invitations", email="u1@example.invalid").json()["invite"]
user = login(1, inv)
assert post(user, "enrollment/claim").ok
for c in user.cookies:
    c.secure = False
for forwarded in (False, True):
    call(1, code=post(user, "line/challenges").json()["code"])
    assert post(user, "line/confirm", forwarded=forwarded).ok
assert user.get(BASE + "admin/sip").status_code == 403
assert post(user, "admin/sip/preview").status_code == 403
s = status(1)
assert (
    post(
        op,
        "admin/sip/preview",
        line=lines[1],
        epoch=s["epoch"],
        version=s["draft"],
        action="rollback",
    ).status_code
    == 409
)
move = plan(2)
with concurrent.futures.ThreadPoolExecutor(1) as pool:
    underway = pool.submit(call, 1, None, 42)
    for _ in range(80):
        if requests.get("http://peer:8000/connections").json() == 1:
            break
        time.sleep(0.025)
    else:
        raise AssertionError("no concurrent media")
    assert post(op, "admin/sip", **move).ok
    for _ in range(80):
        if "cs-line2-v1" in registrations():
            break
        time.sleep(0.025)
    else:
        raise AssertionError("missing live reload")
    assert not underway.done()
    underway.result()
assert finish(2, "applied")["active"] == 1
print(
    "PASS member denied, active route protected and sibling RTP marker survived reload"
)

# Construct crash boundaries in this disposable guest, without gateway fault switches.


conf = Path("/etc/asterisk/family-managed.conf")
journal = Path("/var/lib/cs-sip/state.json")
stable = conf.read_bytes()


def interrupted(epoch):
    q = {
        "id": str(uuid.uuid4()),
        "line": "line3",
        "epoch": epoch,
        "before": 0,
        "revision": 1,
        "action": "apply",
        "deadline": int(time.time()) - 60,
        "profile": {
            "slot": "A",
            "revision": 1,
            "account": "desk3",
            "port": 5070,
            "transport": "udp",
            "host": "sip.example.invalid",
        },
    }
    return q


def seed(q):
    sql(f"""begin;
    update lines set state='maintenance' where id='{lines[3]}';
    insert into sip_changes(id,line,epoch,actor,prior_state,active,command,outcome)
    select '{q["id"]}','{lines[3]}',{q["epoch"]},id,'available',0,'{json.dumps(q)}','pending' from accounts where admin;
    commit;""")


conf.write_bytes(stable + b"; out of band edit\n")
seed(interrupted(1))
assert finish(3, "blocked")["state"] == "maintenance"
assert not status(3)["healthy"]
assert post(op, "admin/sip/reconcile", line=lines[3], epoch=99).status_code == 409
conf.write_bytes(stable)
assert post(op, "admin/sip/reconcile", line=lines[3], epoch=1).ok
assert finish(3, "refused")["state"] == "available"
assert "cs-line3-" not in registrations()
q = interrupted(2)
state = json.loads(journal.read_text())
state["pending"] = q
journal.write_text(json.dumps(state))
conf.write_text("; interrupted write\n")
seed(q)
assert finish(3, "restored")["active"] == 0
assert conf.read_bytes() == stable
assert "pending" not in json.loads(journal.read_text())
assert "cs-line3-" not in registrations()
assert status(1)["registered"] and status(2)["registered"]
print(
    "PASS drift fenced, stale reconciliation denied, expired intent refused, interrupted journal restored"
)

# An outstanding slot must fence even an administratively suspended endpoint.
route = "admin/lines/" + lines[1] + "/transition"
line = status(1)
assert post(op, route, state="suspended", reason="drain", ver=line["ver"]).ok
slot = str(uuid.uuid4())
sql(
    f"insert into slots(id,ws,hold,rate,state) select '{slot}',ws,1,'fixture','blocked' from assignments where line='{lines[1]}' and ended is null"
)
assert (
    post(
        op,
        "admin/sip/preview",
        line=lines[1],
        epoch=line["epoch"],
        version=line["draft"],
        action="rollback",
    ).status_code
    == 409
)
assert sql(f"select count(*) from slots where id='{slot}'") == "1"
sql(f"delete from slots where id='{slot}'")
assert execute(1, "rollback", "reverted")["state"] == "suspended"
assert post(op, route, state="active", reason="verified", ver=line["ver"]).ok
assert status(1)["registered"]
print(
    "PASS unresolved slot prevented changes, clean rollback preserved suspension until explicit resume"
)
