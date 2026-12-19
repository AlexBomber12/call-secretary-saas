"""Destructive offline probes. Only enter in a new NIC-less initramfs."""

import os, sys, time, signal, subprocess, threading, uuid, struct, socket, requests, concurrent.futures as cf
from pathlib import Path

assert os.environ["VM_ONLY"] == "ramfs" and os.environ["PGDATABASE"] == "family_test"
assert os.listdir("/sys/class/net") == ["lo"]
sys.path.insert(0, "/gateway")
from control import send
from journey import post, login, BASE, ORIGIN
from caller import call


def sql(q):
    return subprocess.check_output(
        ["psql", "-XAt", "-v", "ON_ERROR_STOP=1", "-c", q], text=True
    ).strip()


def count(table):
    return int(sql("select count(*) from " + table))


def check(f, timeout=4):
    end = time.monotonic() + timeout
    while not f():
        assert time.monotonic() < end
        time.sleep(0.1)


def start(proc):
    return subprocess.Popen(
        [proc],
        env={
            **os.environ,
            "DATABASE_URL": f"postgres://cs_{proc}@postgres/family_test",
        },
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def route(i, **kw):
    obj = dict(
        id=str(uuid.uuid4()),
        time=int(time.time() * 1000),
        ingress=f"line{i}",
        did=f"+39060000{i}",
    )
    obj.update(kw)
    return obj


def denied(obj):
    try:
        send(obj)
    except (ValueError, OSError):
        return
    raise AssertionError("route accepted")


def connect(i):
    v = route(i)
    send(v)
    s = socket.create_connection(("voice", 9092), timeout=2)
    s.sendall(b"\x01\x00\x10" + uuid.UUID(v["id"]).bytes)
    return s, v


def capture():
    return requests.get("http://peer:8000/capture").json()


api = int(os.environ["API_PID"])
voice = int(os.environ["VOICE_PID"])
op = login(0)
holders = {
    int(row.split("|")[0][-1]): login(int(row.split("|")[1][1:]))
    for row in sql(
        "select did,sub from assignments a join accounts u using(ws) join lines l on l.id=a.line"
    ).splitlines()
}
s = holders[1]
headers = {"Origin": ORIGIN, "X-CSRF": "1"}


def bind(chat):
    token = post(s, "telegram/link").json()["token"]
    b = {
        "message": {
            "chat": {"type": "private", "id": chat},
            "from": {"id": chat},
            "text": "/start " + token,
        }
    }
    bot = {"X-Telegram-Bot-Api-Secret-Token": os.environ["BOT_WEBHOOK"]}
    assert requests.post(BASE + "telegram/update", headers=bot, json=b).ok
    assert (
        requests.post(BASE + "telegram/update", headers=bot, json=b).status_code == 403
    )
    assert post(s, "telegram/confirm").ok


assert not requests.post(BASE + "telegram/update", json={}).ok
from journey import callback_for

for invalid in [
    "signature",
    "nonce",
    "iss",
    "aud",
    "exp",
    "unverified",
    "sub",
    "state",
]:
    session, url = callback_for(1, invalid=invalid)
    if invalid == "state":
        url = url.replace("state=", "state=bad")
    assert session.get(url, allow_redirects=False).status_code == 403
inv = post(op, "admin/invitations", email="u7@example.invalid").json()["invite"]
session, url = callback_for(8, inv)
assert session.get(url, allow_redirects=False).status_code == 403
pending = login(7, inv)
assert count("accounts where sub='u7'") == 0
sql(
    "update invites set expires=now()-interval '1 second' where email='u7@example.invalid'"
)
assert post(pending, "enrollment/claim").status_code == 409
assert count("accounts where sub='u7'") == 0
assert post(pending, "logout").ok and pending.get(BASE + "me").status_code == 401
assert op.get(BASE + "calls").status_code == 403
print("PASS OIDC invalid tokens/state, interrupted enrollment, address and subject")
base = count("slots")
for _ in range(20):
    denied(route(1, ingress=""))
denied(route(1, did="+390600002"))
denied(route(1, time=1))
assert count("slots") == base
print("PASS unknown x20 conflict stale zero admissions")


# At a one-call remaining system allowance serialize two different tenants.
def attempt(i):
    try:
        return connect(i)
    except (ValueError, OSError):
        return None


pad = 1000000 - 341 - int(sql("select sum(spent+hold) from slots"))
sql(
    f"insert into slots(id,ws,hold,rate,state) select gen_random_uuid(),ws,{pad},'fixture','closed' from accounts where ws is not null and ws not in(select ws from assignments join lines on line=lines.id where did in ('+390600001','+390600002')) limit 1"
)
with cf.ThreadPoolExecutor(2) as pool:
    winners = [x for x in pool.map(attempt, [1, 2]) if x]
assert len(winners) == 1
from alert import observe


def monitor():
    return observe(
        op.get(BASE + "admin/health").json(),
        op.get(BASE + "admin/usage").json(),
        Path("/tmp/alerts"),
    )


winners[0][0].close()
sql("delete from slots where rate='fixture'")
time.sleep(0.6)
assert not monitor()["hold"]
print("PASS last reservation race")
# Stop API before a new call, revoke while the peer delays the summary.
os.kill(api, signal.SIGKILL)
call(1, n=101)
time.sleep(0.3)
assert count("jobs where kind='summary' and state='pending'") == 1
before = len(capture())
ap = start("api")
check(lambda: count("jobs where kind='summary' and state='running'") == 1)
assert s.delete(BASE + "telegram/link", headers=headers).ok
bind(999)
time.sleep(2)
assert len(capture()) == before
assert s.get(BASE + "calls").json()[0]["summary"] == "marker-101 / desk1"
call(1, n=102)
check(lambda: len(capture()) == before + 1)
check(lambda: count("jobs where state='unknown'") == 1)
ap.kill()
ap.wait()
ap = start("api")
time.sleep(1)
assert len(capture()) == before + 1
assert s.get(BASE + "calls").json()[0]["summary"] == "marker-102 / desk1"
print(
    "PASS API down capture, revoke during summary, ambiguous delivery survives restart"
)
assert s.delete(BASE + "telegram/link", headers=headers).ok
bind(998)
call(1, n=104)
check(lambda: len(capture()) == before + 2)
ap.kill()
ap.wait()
assert count("jobs where kind='send' and state='running'") == 1
sql("update jobs set due=now()-interval '1 second' where state='running'")
ap = start("api")
check(lambda: count("jobs where state='unknown'") == 2)
time.sleep(0.6)
assert len(capture()) == before + 2
assert s.get(BASE + "calls").json()[0]["summary"] == "marker-104 / desk1"
assert s.delete(BASE + "telegram/link", headers=headers).ok
print("PASS killed worker after remote acceptance, no resend")
pad = 1000000 - 341 - int(sql("select sum(spent+hold) from slots"))
sql(
    f"insert into slots(id,ws,hold,rate,state) select gen_random_uuid(),ws,{pad},'fixture','closed' from assignments join lines on line=lines.id where did='+390600003'"
)
call(1, n=105)
check(lambda: requests.get("http://peer:8000/accepted").json() == 1)
assert monitor()["hold"]
ap.kill()
ap.wait()
sql("update jobs set due=now()-interval '1 second' where state='running'")
ap = start("api")
check(lambda: count("jobs where kind='summary' and state='unknown'") == 1)
denied(route(2))
assert count("slots where state='closed' and hold=341") == 1
sql("delete from slots where rate='fixture'")
assert requests.get("http://peer:8000/accepted").json() == 1
print("PASS ambiguous summary held at one-call cap through restart")
# Three occupied slots, expire only C while fencing off its worker.
a, av = connect(1)
b, bv = connect(2)
c, cv = connect(3)
denied(av)
denied(route(1))
old = sql("select fence from slots where id='%s'" % cv["id"])
sql("update slots set lease=now()-interval '1 second' where id='%s'" % cv["id"])
check(lambda: count("slots where state='blocked'") == 1)
assert count("slots where state='active'") == 2
assert count(f"slots where fence='{old}'") == 0
assert count("calls where outcome='interrupted'") == 1
denied(route(3))
a.close()
b.close()
c.close()
time.sleep(0.6)
assert count("slots where state='active'") == 0
assert count("slots where state='blocked' and hold>0") == 1
print("PASS C expired and blocked while A+B continued; stale fence denied")
# Verify the gateway fallback while the listener accepts no work.
os.kill(voice, signal.SIGSTOP)
try:
    latency = call(2)
    assert latency and latency < 3, latency
finally:
    os.kill(voice, signal.SIGCONT)
print("PASS stalled control fallback", latency)
# Explicit route rollback by suspension, no effects on other owners.
line = next(x for x in op.get(BASE + "admin/lines").json() if x["did"].endswith("2"))


def transition(state, clear=False):
    return post(
        op,
        "admin/lines/" + line["id"] + "/transition",
        ver=line["ver"],
        state=state,
        reason="drill",
        cancelled=clear,
    )


start_time = time.monotonic()
assert transition("suspended").ok
denied(route(2))
assert transition("active").ok
call(2, n=103)
check(
    lambda: holders[2].get(BASE + "calls").json()[0]["summary"] == "marker-103 / desk2"
)
print("PASS isolated suspend/resume", time.monotonic() - start_time)
from restore import backup, inspect

older = backup()
deleted = holders[2].get(BASE + "calls").json()[0]["id"]
kept = s.get(BASE + "calls").json()[0]["id"]
assert holders[2].delete(BASE + "calls/" + deleted, headers=headers).ok
assert holders[2].get(BASE + "calls/" + deleted).status_code == 404
assert post(holders[2], "line/disconnect").ok
assert transition("available").status_code == 409
assert transition("available", True).ok
replacement = login(
    5, post(op, "admin/invitations", email="u5@example.invalid").json()["invite"]
)
assert post(replacement, "enrollment/claim").ok
for cookie in replacement.cookies:
    cookie.secure = False
assert replacement.get(BASE + "calls").json() == []
assert replacement.get(BASE + "line").json()["state"] == "pending"
assert not replacement.get(BASE + "line").json()["linked"]
print("PASS quarantine and clean manual reassignment")
# Missing digits, lockout, expiry, fresh replacement, replay under the new owner.
prior = count("calls")


def enter(code):
    sock, _ = connect(2)
    if code:
        sock.sendall(b"".join(bytes([3, 0, 1, int(d) + 48]) for d in code))
    time.sleep(0.15)
    sock.close()


def verified():
    return replacement.get(BASE + "line").json()["verified"]


code = post(replacement, "line/challenges").json()["code"]
assert post(replacement, "line/challenges").status_code == 429
enter(None)
assert not verified()
wrong = f"{(int(code) + 1) % 1000000:06}"
for _ in range(3):
    enter(wrong)
enter(code)
assert not verified() and count("challenges where attempts=0") == 1
sql("update challenges set expires=now()-interval '1 second'")
second = post(replacement, "line/challenges").json()["code"]
sql("update challenges set expires=now()-interval '1 second'")
enter(second)
assert not verified()
third = post(replacement, "line/challenges").json()["code"]
enter(third)
assert verified()
assert post(replacement, "line/confirm", forwarded=False).ok
enter(third)
assert not verified() and count("calls") == prior
print("PASS pending missing, lockout, expiry, replacement, replay")
# Synthetic activation follows the same second call.
fresh = post(replacement, "line/challenges").json()["code"]
enter(fresh)
assert post(replacement, "line/confirm", forwarded=True).ok
frozen, fm = connect(2)
time.sleep(0.4)
os.kill(voice, signal.SIGSTOP)
try:
    sql("update slots set lease=now()-interval '1 second' where id='%s'" % fm["id"])
    assert count("slots where state='active' and lease<now()") == 1
finally:
    os.kill(voice, signal.SIGCONT)
check(lambda: count("slots where state='blocked'") == 2)
denied(route(2))
frozen.close()
print("PASS frozen worker expired, slot blocked")


# Simulate a voice-only DB partition. The TCP media channel must close before lease expiry.
def connections():
    return requests.get("http://peer:8000/connections").json()


check(lambda: connections() == 0)
sock, meta = connect(1)
check(lambda: connections() == 1)
start_time = time.monotonic()
sql("alter role cs_voice nologin")
sql("select pg_terminate_backend(pid) from pg_stat_activity where usename='cs_voice'")
try:
    sock.settimeout(13)
    assert sock.recv(3) == b""
    check(lambda: connections() == 0, 2)
    assert time.monotonic() - start_time < 15
finally:
    sql("alter role cs_voice login")
print("PASS voice-only DB partition cutoff", time.monotonic() - start_time)
check(lambda: count("slots where state='blocked'") == 3, 12)
denied(route(1))
ap.kill()
ap.wait()
os.kill(voice, signal.SIGKILL)
inspect(older, "old_copy", deleted, kept)
inspect(backup(), "new_copy", deleted, kept)
