"""Run after the isolated journey only. No external webhook or carrier."""
import base64
import concurrent.futures
import json
import os
import time
import uuid

import requests
from journey import BASE, ORIGIN, login, post
from caller import call, WrongAudio

assert os.getenv("VM_ONLY") == "ramfs" or os.getenv("OUTBOUND_LAB") == "compose"
assert not any(row.split()[1] == "00000000" for row in open("/proc/net/route").readlines()[1:])
a, b, op = login(1), login(2), login(0)
peer = "http://peer:8000/"
tokens = {s: post(s, "mcp", consent=True, history=True).json()["token"] for s in (a, b)}


def rpc(s, method, **params):
    r = requests.post(BASE+"mcp/rpc", json=dict(jsonrpc="2.0", id=1, method=method, params=params),
                      headers={"Authorization":"Bearer "+tokens[s],"Accept":"application/json, text/event-stream"}, timeout=5)
    r.raise_for_status()
    return r.json()


def tool(s, name, **args):
    v = rpc(s, "tools/call", name=name, arguments=args)
    return json.loads(v["result"]["content"][0]["text"]) if "result" in v else None


def wait(check):
    for _ in range(150):
        if check():
            return
        time.sleep(.1)
    raise AssertionError("outbound deadline")


if os.getenv("OUTBOUND_LAB") == "compose":
    # The preceding 33 triples and final singleton established this exact order.
    # Require both MCP pages to match the private inbox even after a clock step.
    first_page = tool(a, "list_messages", limit=30)
    second_page = tool(a, "list_messages", cursor=first_page["next"], limit=30)
    visible = first_page["items"] + second_page["items"]
    assert len(visible) == 36 and not second_page.get("next")
    assert [r["summary"] for r in visible[:34]] == [
        f"marker-{n} / desk1" for n in range(99, -1, -3)
    ]
    assert len({r["id"] for r in visible}) == 36
    assert all("arrival" not in r for r in visible)
    assert tool(b, "list_messages", cursor=first_page["next"])["items"] == []
    print("PASS MCP intake order across two pages and foreign cursor denial")

# NANP fictional subscriber in the reserved 555-01xx range. The SIP leg
# supplies the only geographic hint. Neither AI peer receives the digits.
prefs = a.get(BASE+"assistant").json()
prefs.update(language="en",summary="ru")
headers = {"Origin":ORIGIN,"X-CSRF":"1"}
assert a.patch(BASE+"assistant",json=prefs,headers=headers).ok
for hint, identity, marker in [("fr","+15145550123",43),("en","anonymous",44)]:
    requests.post(peer+"scenario/language-"+hint).raise_for_status()
    call(1,n=marker,identity=identity)
    wait(lambda: any(r["summary"] == "marker-"+str(marker)+" / desk1"
                     for r in a.get(BASE+"calls").json()))
    wait(lambda: any(row["text"].startswith("marker-"+str(marker)+" / desk1")
                     for row in requests.get(peer+"capture").json()))
print("PASS A01 Quebec regional greeting, hidden fallback and independent Russian summaries")

delivery = dict(mode="webhook", url="https://receiver.example.invalid/mcp",
                secret="whsec_"+base64.b64encode(os.environ["MCP_FIXTURE_KEY"].encode()).decode())
assert "result" in rpc(a,"events/subscribe", name="secretary.updated", arguments={}, delivery=delivery)
draft = dict(title="Ask for the opening time", idempotency_key=str(uuid.uuid4()))
task = tool(a,"create_task",**draft)
tid = task["id"]
assert tool(a,"get_task",id=tid)["state"] == "draft"
assert tool(b,"get_task",id=tid) is None
path = "tasks/"+tid+"/confirm"
assert tool(a,"confirm_task",id=tid,version=1) is None
assert post(op,path,version=1,destination="700").status_code == 403
assert post(b,path,version=1,destination="700").status_code == 409
assert post(a,path,version=1,destination="700@other").status_code == 422
assert post(a,path,version=2,destination="700").status_code == 409
assert tool(a,"get_task",id=tid)["state"] == "draft"
requests.post(peer+"scenario/outbound").raise_for_status()
before = len(requests.get(peer+"capture").json())
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    codes = list(pool.map(lambda s: post(s,path,version=1,destination="700").status_code,[a,login(1)]))
assert sorted(codes) == [200,409]
assert tool(a,"update_task",id=tid,version=2,title="changed",state="draft") is None
assert post(a,"tasks/"+tid+"/cancel",version=2).status_code == 409
print("PASS O01 scoped confirmation, fixed target, one winner, immutable after dispatch")
wait(lambda: tool(a,"get_task",id=tid)["state"] != "calling")
result = tool(a,"get_task",id=tid)
if result["state"] != "completed" and os.getenv("VM_ONLY")=="ramfs":
    import pathlib, subprocess
    print("FAIL stage counts for slots, admitted media, receipts",
          subprocess.check_output(["psql","-XAt","-c","select count(s.id),count(c.id) from outbound_tasks t left join slots s on s.id=t.attempt left join calls c on c.id=t.attempt where t.state='unknown'"]).strip(),
          len(list(pathlib.Path("/var/lib/cs-sip").glob("*.dial"))))
assert result["state"] == "completed", result["state"]
assert result["result"] == "marker-80 / desk1"
cid = result["call_id"]
assert tool(a,"get_message",id=cid)["transcript"] == [result["result"]]
assert tool(b,"get_message",id=cid) is None
assert tool(b,"get_task",id=tid) is None
assert tool(a,"create_task",**draft)["id"] == tid
assert a.get(BASE+"tasks").json()[0] == result
assert not b.get(BASE+"tasks").json()
wait(lambda: len(requests.get(peer+"capture").json()) > before)
sent = requests.get(peer+"capture").json()[before:]
assert len(sent) == 1 and sent[0]["chat_id"] == 1 and result["result"] in sent[0]["text"]
assert tid[:10] in sent[0]["text"]
def versions():
    data = [v["data"] for v in requests.get(peer+"event-capture").json()]
    assert all(set(row)=={"kind","id","version"} for row in data)
    return {row["version"] for row in data if row["kind"]=="task" and row["id"]==tid}
wait(lambda: versions()=={1,2,3})
assert result["version"] == 3
print("PASS O02 PJSIP media, owner result, signed task events, one verified Telegram report")


# A deleted answer must disappear on every read and generate a new version.
assert a.delete(BASE+"calls/"+cid,headers={"Origin":ORIGIN,"X-CSRF":"1"}).ok
removed = tool(a,"get_task",id=tid)
assert removed["result"] is None and removed["call_id"] is None
assert removed["state"] == "removed" and removed["version"] == 4
wait(lambda: versions()=={1,2,3,4})
assert tool(a,"get_message",id=cid) is None
print("PASS O03 deletion removed task feedback and issued a metadata update")

from chat_results import run
tokens[a] = post(a, "mcp", consent=True).json()["token"]
assert a.get(BASE+"mcp").json()["history"] is False
assert tool(a,"get_task",id=tid) is None
assert tool(a,"get_message",id=cid) is None
assert tool(a,"list_messages") is None
assert "error" in rpc(a,"events/subscribe", name="secretary.updated", arguments={}, delivery=delivery)
print("PASS task-only grant denies prior results, transcripts and general events")
run(a,b,tool,rpc,post,wait,peer,BASE)
prior=a.get(BASE+"mcp/delegation").json()
tokens[a]=post(a,"mcp",consent=True).json()["token"]
assert post(a,"mcp/delegation",generation=prior["generation"],revision=prior["revision"],enabled=False,countries=[],permissions=[],daily_calls=3,daily_micro_eur=10000).status_code==409
reset=a.get(BASE+"mcp/delegation").json()
assert not reset["enabled"] and reset["used_calls"]==1 and reset["used_micro_eur"]==341
print("PASS Q05 replacing a grant resets permission and retains same-day usage")

from chat_results import booking_check
booking_check(a,b,tool,rpc,post,wait,peer,BASE)

if os.getenv("VM_ONLY") == "ramfs":
    import subprocess

    def sql(q):
        return subprocess.check_output(["psql","-XAt","-v","ON_ERROR_STOP=1","-c",q]).decode().strip()

    def pending():
        body = dict(title="Synthetic interrupted dispatch", idempotency_key=str(uuid.uuid4()))
        draft = post(a,"tasks",**body).json()
        assert post(a,"tasks",**body).json() == draft
        assert draft["state"] == "draft"
        # Crash boundary after durable approval but before HTTP submission.
        sql(f"""update outbound_tasks t set state='calling',version=2,
             attempt=gen_random_uuid(),assignment=a.id,line_version=a.ver,
             deadline=now()+interval '10 seconds' from assignments a
             where a.ws=t.ws and a.ended is null and t.id='{draft["id"]}'""")
        return draft["id"]

    from pathlib import Path
    from chat_results import revoke_before_dial
    revoke_before_dial(a,tool,rpc,post,wait,BASE,sql)
    sql("insert into slots(id,ws,hold,rate,state) select gen_random_uuid(),ws,200000,'fixture','closed' from accounts where email='u1@example.invalid'")
    count = sql("select count(*) from slots")
    denied = post(a,"tasks",title="Budget denied",destination="+15145550123",idempotency_key=str(uuid.uuid4())).json()
    assert post(a,"tasks/"+denied["id"]+"/confirm",version=1,destination=denied["destination"]).ok
    assert tool(a,"get_task",id=denied["id"]) is None
    tokens[a]=post(a,"mcp",consent=True,history=True).json()["token"]
    wait(lambda: tool(a,"get_task",id=denied["id"])["state"]=="unknown")
    attempt=sql(f"select attempt from outbound_tasks where id='{denied['id']}'")
    assert not (Path("/var/lib/cs-sip")/(uuid.UUID(attempt).hex+".dial")).exists()
    assert sql("select count(*) from slots")==count
    print("PASS Q03 budget exhausted before PBX receipt and no extra slot")
    lost = pending()
    sql(f"update outbound_tasks set deadline=now()-interval '1 second' where id='{lost}'")
    wait(lambda: tool(a,"get_task",id=lost)["state"]=="unknown")
    assert post(a,"tasks/"+lost+"/confirm",version=3,destination="700").status_code == 409
    locked = pending()
    member = next(m for m in op.get(BASE+"admin/members").json() if m["email"]=="u1@example.invalid")
    access = "admin/members/"+member["id"]+"/access"
    assert post(op,access,disabled=True,version=0).ok
    assert post(op,access,disabled=False,version=1).ok
    assert sql(f"select state from outbound_tasks where id='{locked}'") == "unknown"
    assert sql("select count(*) from slots") == count
    print("PASS O04 unacknowledged and suspended attempts cannot restart")
    # Rehearse a rejected inbound leg with the marker from the Compose incident.
    # The independent PCM check must reject fallback speech even on an answered SIP leg.
    assert post(op,access,disabled=True,version=2).ok
    try:
        call(1,n=75)
    except WrongAudio as e:
        assert e.args[2] == 75
        print("PASS denied marker 75 rejected, fallback crossings",e.args[1])
    else:
        raise AssertionError("gateway fallback passed the media oracle")
    assert sql("select count(*) from slots") == count

    # R01. A confirmed admission without any AudioSocket must not strand a line.
    import sys
    sys.path.insert(0,"/gateway")
    from control import send
    probe=uuid.uuid4()
    send(dict(id=str(probe),time=int(time.time()*1000),ingress="line2",did="+390600002"))
    assert sql(f"select state from slots where id='{probe}'")=="active"
    sql(f"update slots set lease=now()-interval '1 second' where id='{probe}'")
    wait(lambda:sql(f"select state from slots where id='{probe}'")=="closed")
    assert sql(f"select outcome from calls where id='{probe}'")=="interrupted"
    call(2,n=10)
    wait(lambda:sql("select count(*) from calls where summary='marker-10 / desk2'")=="1")
    print("PASS R01 admitted without media, second SIP call on same line succeeds")
    # R02. Expired unconfirmed pairing must be replaceable without moving a verified chat.
    owner=login(int(sql("select substring(sub from 2)::int from accounts join assignments using(ws) join lines l on l.id=line where did='+390600002' and ended is null")))
    assert post(owner,"telegram/link").status_code==409
    assert owner.delete(BASE+"telegram/link",headers=headers).ok
    first=post(owner,"telegram/link").json()["token"]
    sql("update bindings set expires=now()-interval '1 second' where not confirmed and revoked is null")
    second=post(owner,"telegram/link").json()["token"]
    assert second!=first
    assert sql("select count(*) from bindings where not confirmed and revoked is null")=="1"
    print("PASS R02 expired Telegram pairing replaced, active pairing protected")
    # R03. A failed summary must retain the original transcript and notify neutrally.
    call(3,n=108)
    wait(lambda:sql("select count(*) from calls where outcome='partial' and summary='' and id in (select id from utterances where body='marker-108 / desk3')")=="1")
    wait(lambda:any(x["text"].startswith("Summary unavailable") for x in requests.get(peer+"capture").json()))
    print("PASS R03 unavailable summary, partial call and neutral alert")
