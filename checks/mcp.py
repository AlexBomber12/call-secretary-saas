"""Only synthetic sessions in an isolated VM. Never print bearer or webhook data."""

import os, base64, json, time, uuid, requests, subprocess
from caller import call
from journey import BASE, ORIGIN, login, post

assert os.environ["VM_ONLY"] == "ramfs" and os.listdir("/sys/class/net") == ["lo"]
a, b, op = login(1), login(2), login(0)
assert post(op, "mcp", consent=True).status_code == 403
assert post(a, "mcp").status_code == 422
assert a.get(BASE + "mcp").json()["active"] is False


def grant(s):
    v = post(s, "mcp", consent=True, history=True).json()["token"]
    assert v not in s.get(BASE + "mcp").text
    return v


ta, tb = grant(a), grant(b)
url = BASE + "mcp/rpc"


def rpc(t, method, params=None, status=200, extra=None):
    r = requests.post(
        url,
        json={"jsonrpc": "2.0", "id": 9, "method": method, "params": params or {}},
        headers={
            "Authorization": "Bearer " + t,
            "Accept": "application/json, text/event-stream",
            **(extra or {}),
        },
        timeout=5,
    )
    assert r.status_code == status, (method, r.status_code)
    if status == 200:
        v = r.json()
        assert v["id"] == 9 and v["jsonrpc"] == "2.0"
        return v


def tool(t, name, **kw):
    r = rpc(t, "tools/call", dict(name=name, arguments=kw))
    return json.loads(r["result"]["content"][0]["text"]) if "result" in r else None


rpc("invalid", "initialize", status=401)
rpc(ta, "tools/list", status=403, extra={"Origin": "https://other.invalid"})
assert (
    "events"
    in rpc(
        ta,
        "initialize",
        {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "offline", "version": "1"},
        },
    )["result"]["capabilities"]
)
assert {t["name"] for t in rpc(ta, "tools/list")["result"]["tools"]} == {
    "list_messages","get_message","list_tasks","get_task","create_task","update_task","start_task"
}
assert next(t for t in rpc(ta, "tools/list")["result"]["tools"] if t["name"]=="start_task")["annotations"]["openWorldHint"] is True
msg = tool(ta, "list_messages")["items"][0]
assert tool(ta, "get_message", id=msg["id"])["transcript"] == ["marker-8 / desk1"]
assert tool(tb, "get_message", id=msg["id"]) is None
assert tool(tb, "list_messages", workspace=msg["id"]) is None
assert not tool(tb, "list_messages")["items"]
assert tool(ta, "dial", id=msg["id"]) is None
print("PASS MCP grant consent, origin, admin and cross-owner denials")
name = "secretary.updated"
delivery = dict(
    mode="webhook",
    url="https://receiver.example.invalid/mcp",
    secret="whsec_" + base64.b64encode(os.environ["MCP_FIXTURE_KEY"].encode()).decode(),
)
assert rpc(ta, "events/list")["result"]["events"][0]["name"] == name


def subscribe(t, **override):
    return rpc(
        t,
        "events/subscribe",
        dict(name=name, arguments={}, delivery={**delivery, **override}),
    )


assert "error" in subscribe(ta, url="http://127.0.0.1/")
assert "error" in subscribe(ta, secret="wrong")
sid = subscribe(ta)["result"]["id"]
assert subscribe(ta)["result"]["id"] == sid
key = str(uuid.uuid4())
task = tool(ta, "create_task", title="synthetic follow-up", idempotency_key=key)
assert task["state"] == "draft"
assert tool(ta, "create_task", title=task["title"], idempotency_key=key) == task
assert tool(ta, "create_task", title="another", idempotency_key=key) is None
assert not tool(tb, "list_tasks")["items"]
assert a.get(BASE + "tasks").json()[0]["id"] == task["id"]
assert b.get(BASE + "tasks").json() == []


def update(t, version=1):
    return tool(
        t,
        "update_task",
        id=task["id"],
        version=version,
        title="updated",
        state="cancelled",
    )


assert update(tb) is None
assert update(ta)["version"] == 2
assert update(ta) is None and update(ta, 2) is None
assert tool(ta, "list_tasks")["items"][0]["state"] == "cancelled"
print("PASS MCP private draft, idempotency, foreign update and stale version denied")
call(1, n=41)


def events():
    return requests.get("http://peer:8000/event-capture").json()


for _ in range(80):
    if len(events()) >= 4:
        break
    time.sleep(0.1)
rows = events()
assert len(rows) == 4 and len(set(x["eventId"] for x in rows)) == 3
assert len({json.dumps(x, sort_keys=True) for x in rows}) == 3
assert all(set(x["data"]) == {"kind", "id", "version"} for x in rows)
assert sorted(x["data"]["kind"] for x in {x["eventId"]: x for x in rows}.values()) == [
    "message",
    "task",
    "task",
]
assert len(tool(ta, "list_messages", limit=1)["items"]) == 1
page = tool(ta, "list_messages", limit=1)
assert tool(ta, "list_messages", cursor=page["next"])["items"][0]["id"] == msg["id"]
assert "result" in rpc(
    ta,
    "events/unsubscribe",
    dict(
        name=name,
        arguments={},
        delivery={k: v for k, v in delivery.items() if k != "secret"},
    ),
)
assert tool(ta, "create_task", title="no push", idempotency_key=str(uuid.uuid4()))
time.sleep(1)
assert len(events()) == 4
print(
    "PASS signed verification, message and task updates, stable retry and unsubscribe"
)
assert subscribe(ta)["result"]["id"] == sid
web_data = dict(title="website only", idempotency_key=str(uuid.uuid4()))
web = post(a, "tasks", **web_data).json()
assert post(a, "mcp", consent=True, history="yes").status_code == 422
assert tool(ta, "get_task", id=web["id"])["title"] == web["title"]
fresh = post(a, "mcp", consent=True).json()["token"]
assert a.get(BASE+"mcp").json()["history"] is False
assert {t["name"] for t in rpc(fresh, "tools/list")["result"]["tools"]} == {
    "list_tasks","get_task","create_task","update_task","start_task"
}
assert [e["name"] for e in rpc(fresh,"events/list")["result"]["events"]] == ["task.result"]
assert "error" in subscribe(fresh)
assert tool(fresh,"get_message",id=msg["id"]) is None
assert tool(fresh,"list_messages") is None
assert tool(fresh,"list_tasks")["items"] == []
assert tool(fresh,"get_task",id=web["id"]) is None
assert tool(fresh,"create_task",**web_data) is None
assert tool(fresh,"update_task",id=web["id"],title="other",state="cancelled",version=1) is None
own_data = dict(title="own task", idempotency_key=str(uuid.uuid4()))
own = tool(fresh,"create_task",**own_data)
assert tool(fresh,"create_task",**own_data) == own
assert [r["id"] for r in tool(fresh,"list_tasks")["items"]] == [own["id"]]
assert tool(fresh,"get_task",id=own["id"])["title"] == "own task"
assert tool(fresh,"update_task",id=own["id"],version=1,state="cancelled",title="own task")["version"] == 2
assert next(r for r in a.get(BASE+"tasks").json() if r["id"]==web["id"])["state"]=="draft"
print("PASS task-only grant denies unrelated tasks, replay, edits, messages and general events")
assert not a.get(BASE + "mcp").json()["subscribed"]
rpc(ta, "tools/list", status=401)
assert a.delete(BASE + "mcp", headers={"Origin": ORIGIN, "X-CSRF": "1"}).ok
rpc(fresh, "tools/list", status=401)
assert "result" in subscribe(tb)
member = next(
    m
    for m in op.get(BASE + "admin/members").json()
    if m["email"] == "u2@example.invalid"
)
path = "admin/members/" + member["id"] + "/access"
assert post(op, path, disabled=True, version=0).ok
rpc(tb, "tools/list", status=401)
assert post(op, path, disabled=False, version=1).ok
rpc(tb, "tools/list", status=401)
b = login(2)
assert b.get(BASE + "mcp").json() == {
    "active": False,
    "expires": None,
    "subscribed": False,
    "history": False,
}
tb = grant(b)
subprocess.run(
    [
        "psql",
        "-Xq",
        "-v",
        "ON_ERROR_STOP=1",
        "-c",
        "update ai_grants set expires=now()-interval '1 second'",
    ],
    check=True,
)
rpc(tb, "tools/list", status=401)
tb = grant(b)
assert post(b, "line/disconnect").ok
assert post(b, "mcp", consent=True).status_code == 403
rpc(tb, "tools/list", status=401)
assert (
    subprocess.check_output(
        ["psql", "-XAt", "-c", "select count(*) from calls"]
    ).strip()
    == b"2"
)
print("PASS rotation, revoke, suspension, expiry, disconnect and zero outgoing calls")
