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


def start(proc, errors=subprocess.DEVNULL):
    return subprocess.Popen(
        [proc],
        env={
            **{k:v for k,v in os.environ.items() if k not in ("API_ROOT","VOICE_ROOT","PBX_KEY")},
            "LAB_VAULT_KEY":os.environ[proc.upper()+"_ROOT"],
            **({"PBX_KEY":os.environ["PBX_KEY"]} if proc=="api" else {}),
            "DATABASE_URL": f"postgres://cs_{proc}@postgres/family_test",
        },
        stdout=subprocess.DEVNULL,
        stderr=errors,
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


subprocess.run(
    ["psql", "-Xq", "-v", "ON_ERROR_STOP=1", "-f", "/checks/roles.sql"], check=True
)
print("PASS restrictive roles reused connection, missing scope and foreign writes")
from checkpoint import verify_privileges

verify_privileges()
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
for collection in ("members", "invitations", "integrations"):
    assert s.get(BASE + "admin/" + collection).status_code == 403
    assert op.get(BASE + "admin/" + collection).status_code == 200
issued = post(op, "admin/invitations", email="u9@example.invalid").json()
invites = op.get(BASE + "admin/invitations")
assert issued["invite"] not in invites.text and "token" not in invites.text
pending = next(x for x in invites.json() if x["id"] == issued["id"])
assert set(pending) == {"id", "email", "expires", "internal"}
assert pending["internal"] is False
assert post(op, "admin/invitations", email="u9@example.invalid", internal="yes").status_code == 422
assert post(s, "admin/invitations", email="u9@example.invalid", internal=True).status_code == 403
assert op.delete(
    BASE + "admin/invitations/" + pending["id"],
    headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
).ok
blocked_session, cb = callback_for(9, issued["invite"])
assert blocked_session.get(cb, allow_redirects=False).status_code == 403
members = op.get(BASE + "admin/members").json()
assert len(members) == 3 and all(
    set(x) == {"id", "email", "disabled", "version", "did"} for x in members
)
member = next(x for x in members if x["did"] == "+390600002")
target = "admin/members/" + member["id"] + "/access"
assert post(s, target, disabled=True, version=0).status_code == 403
assert (
    post(
        op,
        "admin/members/" + sql("select id from accounts where admin") + "/access",
        disabled=True,
        version=0,
    ).status_code
    == 409
)
assert post(op, target, disabled=True, version=member["version"]).ok
assert holders[2].get(BASE + "me").status_code == 401 and s.get(BASE + "me").ok
denied(route(2))
assert post(op, target, disabled=False, version=member["version"]).status_code == 409
assert post(op, target, disabled=False, version=member["version"] + 1).ok
assert holders[2].get(BASE + "me").status_code == 401
holders[2] = login(2)
assert not holders[2].get(BASE + "line").json()["linked"]
assert s.get(BASE + "line").json()["linked"]
assert count("audit where action in ('disable','enable')") == 2
assert all(x["mode"] == "synthetic" for x in op.get(BASE + "admin/integrations").json())
print(
    "PASS operator projections, invite revocation, guarded suspension, stale update and new login"
)
# A disabled identity cannot use a previously valid session.
sql(
    "update accounts set disabled=true where ws=(select ws from assignments join lines on line=lines.id where did='+390600001')"
)
assert s.get(BASE + "me").status_code == 401
denied(route(1))
sql("update accounts set disabled=false where disabled")
assert s.get(BASE + "me").ok
assert op.get(BASE + "export").status_code == 403
assert post(op, "export").status_code == 403
assert holders[2].get(BASE + "calls", headers={"X-Search": "desk1"}).json() == []
assert all("desk1" not in str(x) for x in post(holders[2], "export").json())
assert all(
    "marker-" not in op.get(BASE + "admin/" + p).text
    for p in ["usage", "health", "audit", "lines"]
)
print("PASS disabled account, search, export, redacted admin")


# A stalled Realtime service must end with partial outcome; never fabricate a report.
def inject(mode):
    requests.post("http://peer:8000/scenario/" + mode).raise_for_status()


def wait_closed(sock):
    sock.settimeout(8)
    while sock.recv(8192):
        pass
    sock.close()


destinations = count("bindings where revoked is null")
inject("malicious")
sock, meta = connect(1)
check(lambda: count("utterances where id='%s'" % meta["id"]) == 1)
sock.close()
check(lambda: any("<b>attacker</b>" in x["text"] for x in capture()))
assert all(
    "parse_mode" not in x and x["chat_id"] == 1
    for x in capture()
    if "attacker" in x["text"]
)
assert count("bindings where revoked is null") == destinations
assert count("lines where state='active'") == 3
print("PASS untrusted instructions inert, no markup or change of destination")
inject("upstream-error")
before_error=count("calls where outcome='partial'")
delay=call(1)
assert delay and delay<3, "missing local message at caller"
check(lambda: count("calls where outcome='partial'")==before_error+1)
print("PASS phone heard local fallback after provider error",delay)
inject("timeout")
sock, meta = connect(1)
sock.settimeout(8)
local=bytearray()
while frame:=sock.recv(323, socket.MSG_WAITALL):
    assert len(frame)==323 and frame[:3]==bytes([16,1,64])
    local.extend(frame[3:])
sock.close()
assert 16000<len(local)<=64000 and any(local)
print("PASS neutral fallback frames after upstream timeout")
check(lambda: count("calls where id='%s' and outcome='partial'" % meta["id"]) == 1)
inject("barge")
sock, meta = connect(1)
sock.settimeout(2)
raw = bytearray()
until = time.monotonic() + 1
while time.monotonic() < until:
    try:
        sock.settimeout(0.18)
        b = sock.recv(8192)
        if not b:
            break
        raw.extend(b)
    except TimeoutError:
        if raw:
            break
assert 323 <= len(raw) <= 3 * 323
check(lambda: count("utterances where id='%s' and body='truncate-received'" % meta["id"]) == 1)
sock.close()
check(lambda: count("slots where state='active'") == 0)
inject("voice-monologue")
sock, meta = connect(1)
sock.settimeout(30)
assert sock.recv(323, socket.MSG_WAITALL) == bytes([16,1,64])+bytes(320)
sock.sendall(bytes(3))
sock.close()
check(lambda: count("utterances where id='%s' and body='monologue-finished'" % meta["id"]) == 1)
check(lambda: count("slots where state='active'") == 0)
for mode in ("asr-commit", "asr-delayed", "asr-late-start"):
    inject(mode)
    sock, meta = connect(1)
    sock.settimeout(4)
    assert len(sock.recv(323, socket.MSG_WAITALL)) == 323
    if mode == "asr-late-start":
        sock.sendall(bytes([16,1,64])+bytes([0,8])*160)
    if mode == "asr-commit":
        sock.sendall(bytes(3))
    sock.close()
    check(lambda: count("calls where id='%s' and outcome='complete'" % meta["id"]) == 1)
    assert sql("select string_agg(body,',' order by seq) from utterances where id='%s'" % meta["id"]) == "turn-0,callback at five"
print("PASS hangup preserves last words after commit and delayed ASR")
inject("many-turns")
sock, meta = connect(1)
check(lambda: count("utterances where id='%s'" % meta["id"]) == 40, 8)
sock.close()
check(lambda: count("calls where id='%s' and outcome='complete'" % meta["id"]) == 1)
print("PASS forty short turns")
inject("idle-success")
sock, meta = connect(1)
sock.settimeout(36)
notice = bytearray()
while frame:=sock.recv(323, socket.MSG_WAITALL):
    assert len(frame)==323 and frame[:3]==bytes([16,1,64])
    notice.extend(frame[3:])
sock.close()
lang = sql("select settings->>'language' from calls where id='%s'" % meta["id"])
lang = lang if lang in ("it", "ru") else "en"
def padded(kind):
    pcm = Path(f"/checks/{kind}-{lang}.sln").read_bytes()
    assert 16000 < len(pcm) <= 64000 and any(pcm)
    return pcm + bytes(-len(pcm) % 320)
assert notice == padded("ask") + padded("bye")
check(lambda: count("calls where id='%s' and outcome='complete'" % meta["id"]) == 1)
print("PASS idle after message closes normally")
inject("idle-resume")
sock, meta = connect(1)
sock.settimeout(36)
for _ in range(len(padded("ask"))//320+1):
    assert len(sock.recv(323, socket.MSG_WAITALL)) == 323
sock.sendall(bytes([16,1,64])+bytes([0,8])*160)
check(lambda: count("utterances where id='%s' and body='one more thing'" % meta["id"]) == 1)
sock.sendall(bytes(3))
sock.close()
check(lambda: count("calls where id='%s' and outcome='complete'" % meta["id"]) == 1)
print("PASS caller can interrupt the goodbye")
inject("asr-pending")
sock, meta = connect(1)
check(lambda: count("utterances where id='%s' and body='previous-turn'"%meta["id"]) == 1)
sock.sendall(bytes(3))
sock.close()
check(lambda: count("calls where id='%s' and outcome='partial'"%meta["id"]) == 1)
print("PASS hangup with outstanding transcription remains partial")
inject("flood")
sock, meta = connect(1)
wait_closed(sock)
check(lambda: count("calls where id='%s' and outcome='partial'" % meta["id"]) == 1)
time.sleep(0.6)
assert not monitor()["hold"]
print("PASS upstream timeout, barge-in, bounded output overflow")

# Stop API before a new call, revoke while the peer delays the summary.
os.kill(api, signal.SIGKILL)
call(1, n=101)
time.sleep(0.3)
assert count("jobs where kind='summary' and state='pending'") == 1
before = len(capture())
ap = start("api")
check(lambda: count("jobs where kind='summary' and state='running'") == 1)
assert monitor()["hold"]
assert s.delete(BASE + "telegram/link", headers=headers).ok
bind(999)
time.sleep(2)
assert len(capture()) == before
assert not monitor()["hold"]
print("PASS local hold alert raised and cleared")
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
check(lambda: count("slots where state='active' and media_started") == 3)
old = sql("select fence from slots where id='%s'" % cv["id"])
sql("update slots set lease=now()-interval '1 second' where id='%s'" % cv["id"])
check(lambda: count("slots where state='blocked'") == 1)
assert count("slots where state='active'") == 2
assert count(f"slots where fence='{old}'") == 0
assert count("calls where outcome='interrupted'") == 1
assert (
    sql(
        f"update slots set state='closed' where id='{cv['id']}' and fence='{old}' and state='active' and lease>clock_timestamp()"
    )
    == "UPDATE 0"
)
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

bind(997)
call(1, n=106)
check(lambda: s.get(BASE + "calls").json()[0]["summary"] == "marker-106 / desk1")
check(lambda: capture()[-1]["chat_id"] == 997)
sent_count = len(capture())
assert post(s, "mcp", consent=True).ok
assert count("ai_grants")==1
# A broken witness boundary must prevent success but not preserve a live grant.
marker=Path("/ledger/next")
with marker.open("x") as f:
    f.write("simulated unfinished checkpoint")
try:
    assert s.delete(BASE+"mcp",headers=headers).status_code==503
    assert count("ai_grants")==0
    assert count("pending_restrictions")==1
    assert s.get(BASE+"mcp").ok
finally:
    marker.unlink()
ap.kill()
ap.wait()
ap=start("api")
check(lambda:count("pending_restrictions")==0)
check(lambda:ap.poll() is None and s.get(BASE+"mcp").ok)
print("PASS R04 revoke persisted during checkpoint outage, retry witnessed after restart")
assert post(s, "mcp", consent=True).ok
assert count("ai_grants") == 1
older = backup()
assert s.delete(BASE + "mcp", headers=headers).ok
assert count("ai_grants") == 0
call(1, n=107)
check(lambda: len(capture()) == sent_count + 1)
assert s.delete(BASE + "telegram/link", headers=headers).ok
print("PASS sent and revoked after older backup")
expired = sql("select id from calls where summary like 'marker-8 / %' limit 1")
assert expired
sql(f"update calls set ended=now()-interval '31 days' where id='{expired}'")
ap.kill()
ap.wait()
ap = start("api")
check(lambda: count(f"calls where id='{expired}'") == 0)
assert count(f"utterances where id='{expired}'") == 0
assert count(f"jobs where id='{expired}'") == 0
print("PASS retention removed content and dependent jobs")
deleted = holders[2].get(BASE + "calls").json()[0]["id"]
kept = sql("select id from calls where summary='marker-106 / desk1'")
assert kept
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
bad_event = route(2, event=True)
send(bad_event)
send(bad_event)
assert count("events where id='%s'" % bad_event["id"]) == 1
send(route(2, event=True, id=deleted))
assert count("events where id='%s'" % deleted) == 0
assert replacement.get(BASE + "calls").json() == []
print("PASS late gateway event replay deduplicated across reassignment")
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
# Existing handler must survive a graceful termination.
draining, accepted = connect(2)
check(lambda: count("slots where id='%s' and media_started"%accepted["id"])==1)
os.kill(voice,signal.SIGTERM)
time.sleep(.4)
denied(route(2))
draining.sendall(bytes(3))
draining.close()
check(lambda: count("slots where id='%s' and state='closed'"%accepted["id"])==1)
check(lambda: not Path("/proc/"+str(voice)).exists() or ") Z " in Path("/proc/"+str(voice)+"/stat").read_text())
voice=start("voice").pid
time.sleep(1)
print("PASS graceful voice drain")
# Actual disconnect of the voice worker mid-stream. No claim of successful playback.
with cf.ThreadPoolExecutor(1) as pool:
    task = pool.submit(call, 2)
    check(lambda: count("slots where state='active'") == 1)
    check(lambda: count("slots where state='active' and session_tag is not null")==1)
    os.kill(voice, signal.SIGKILL)
    assert task.result() is None
dead = sql("select id from slots where state='active'")
assert dead
sql("update slots set lease=now()-interval '1 second' where id='%s'" % dead)
voice = start("voice").pid
check(lambda: count("slots where id='%s' and state='blocked'" % dead) == 1)
assert count("calls where id='%s' and outcome='interrupted'" % dead) == 1
# Exact process death and no external peers in this VM, allow the test line to resume. Hold remains.
endpoint="admin/blocked-sessions"
before=sql("select hold from slots where id='%s'" % dead)
assert int(before)>0
assert replacement.get(BASE+endpoint).status_code==403
items=op.get(BASE+endpoint).json()
row=next(i for i in items if i["id"]==dead)
assert set(row)=={"id","started","proof","session_tag"}
assert len(row["session_tag"])==64
request=dict(id=dead,proof=row["proof"],closure="confirmed")
assert post(replacement,endpoint,**request).status_code==403
assert post(op,endpoint,**{**request,"proof":"stale"}).status_code==409
assert post(op,endpoint,**{**request,"closure":"unknown"}).status_code==422
assert post(op,endpoint,**request).ok
assert post(op,endpoint,**request).status_code==409
assert count("slots where id='%s' and state='closed' and hold=%s"%(dead,before))==1
assert count("slots where state='blocked'")==1
assert count("audit where action='remote_closure_confirmed' and target='%s'"%dead)==1
print("PASS voice killed mid-stream, no playback observed, interrupted result")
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
before_bridge = call(2)
assert before_bridge and before_bridge < 3
print("PASS voice absent local playback", before_bridge)
# Roll the local ledger AND its old size marker back together in this disposable VM.
events, mark = Path("/ledger/events"), Path("/ledger/watermark")
complete = events.read_bytes()
previous = b"".join(complete.splitlines(keepends=True)[:-1])
try:
    from restore import substitute

    for damaged in (previous, substitute(complete)):
        events.write_bytes(damaged)
        mark.write_text(str(len(damaged)))
        stale = start("api", subprocess.PIPE)
        assert stale.wait(timeout=6) != 0
        assert b"suppression checkpoint mismatch" in stale.stderr.read()
        assert len(capture()) == sent_count + 1
    print("PASS rejected equal-length substitution and joint rollback before startup")
finally:
    events.write_bytes(complete)
    mark.write_text(str(len(complete)))
repaired = start("api")
time.sleep(0.7)
assert repaired.poll() is None and op.get(BASE + "admin/health", timeout=2).ok
from checkpoint import witness

# Deliberate matching rollback of BOTH stores behind the live writer.
witness(
    "create table saved as select * from checkpoints order by end_byte desc limit 1; delete from checkpoints where end_byte=(select end_byte from saved)",
    role="postgres",
)
try:
    events.write_bytes(previous)
    mark.write_text(str(len(previous)))
    assert not s.delete(BASE + "calls/" + kept, headers=headers).ok
    assert s.get(BASE + "calls/" + kept).ok
    assert events.read_bytes() == previous
finally:
    events.write_bytes(complete)
    mark.write_text(str(len(complete)))
    witness(
        "insert into checkpoints select * from saved; drop table saved", role="postgres"
    )
print("PASS active API rejected rollback of both stores")
# Force a failure after fsync but before the independent witness accepts the row.
witness("revoke insert on checkpoints from cs_checkpoint", role="postgres")
try:
    assert not s.delete(BASE + "calls/" + kept, headers=headers).ok
    assert s.get(BASE + "calls/" + kept).ok
    assert events.read_bytes().startswith(complete) and events.stat().st_size > len(complete)
    repaired.kill()
    repaired.wait()
    stale = start("api", subprocess.PIPE)
    assert stale.wait(timeout=6) != 0
    assert b"suppression checkpoint mismatch" in stale.stderr.read()
finally:
    # Disposable fixture only. Production requires independent reconciliation.
    witness("grant insert on checkpoints to cs_checkpoint", role="postgres")
    events.write_bytes(complete)
    mark.write_text(str(len(complete)))
print("PASS R05 unwitnessed append blocks restart")
print("PASS API refused joint rollback and resumed with complete witnessed prefix")
inspect(older, "old_copy", deleted, kept)
inspect(backup(), "new_copy", deleted, kept)
assert len(capture()) == sent_count + 1 and connections() == 0
restarted = start("voice")
time.sleep(0.6)
assert restarted.poll() is None
subprocess.run(["su", "postgres", "-c", "pg_ctl -D /data/pg -m fast stop"], check=True)
from checkpoint import latest

assert latest()[0] == len(complete)
print("PASS checkpoint survives primary shutdown")
latency = call(1)
assert latency and latency < 3 and connections() == 0
restarted.kill()
print("PASS DB offline rejection, no AI and local playback", latency)
