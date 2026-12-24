"""Fresh, internal-only Compose project. No real numbers or SIP credentials."""
import concurrent.futures
import os
import time
import uuid

import requests
from caller import call
from journey import BASE, login, post

assert os.getenv("OUTBOUND_LAB") == "compose"
assert not any(row.split()[1] == "00000000" for row in open("/proc/net/route").readlines()[1:])
op = login(0)
assert post(op, "admin/invitations", email="u9@example.invalid", outbound_only=True).status_code == 422
users = []
for i in range(1, 5):
    invitation = post(op, "admin/invitations", email=f"u{i}@example.invalid",
                      internal=True, outbound_only=True).json()["invite"]
    member = login(i, invitation)
    assert post(member, "enrollment/claim").ok
    for cookie in member.cookies:
        cookie.secure = False
    assert member.get(BASE+"line").status_code == 404
    assert member.get(BASE+"costs").json()["internal"] is True
    assert post(member, "mcp", consent=True, history=True).ok
    users.append(member)
assert post(users[0], "admin/invitations", email="u9@example.invalid",
            internal=True, outbound_only=True).status_code == 403
assert op.get(BASE+"admin/lines").json() == []
assert post(users[2], "line/request").status_code == 409
print("PASS four private workspaces without inventory")

def draft(member):
    return post(member, "tasks", title="Ask for the opening time",
                idempotency_key=str(uuid.uuid4())).json()["id"]

def start(pair):
    member, task = pair
    return post(member, f"tasks/{task}/confirm", version=1, destination="700").status_code

pairs = [(u, draft(u)) for u in users[:2]]
assert start(pairs[0]) == 409
assert post(op, "admin/lines", did="+390600001", ingress="line1", secret_ref="sim1", shared=True).ok
assert post(users[2], "line/request").status_code == 409
assert start((users[1], pairs[0][1])) == 409
requests.post("http://peer:8000/scenario/outbound").raise_for_status()
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    codes = list(pool.map(start, pairs))
assert sorted(codes) == [200, 409], codes
winner, other = codes.index(200), codes.index(409)
assert users[winner].get(BASE+"line").status_code == 404

def completed(member):
    for _ in range(180):
        row = member.get(BASE+"tasks").json()[0]
        assert "source_call" not in row
        if row["state"] != "calling":
            assert row["state"] == "completed" and row["result"], row["state"]
            return row["call_id"]
        time.sleep(.1)
    raise AssertionError("no terminal outcome")

first = completed(users[winner])
assert users[other].get(BASE+"calls").json() == []
assert start(pairs[other]) == 200
second = completed(users[other])
assert first != second
assert users[other].get(BASE+"calls/"+first).status_code == 404
assert users[winner].get(BASE+"calls/"+second).status_code == 404
call(1)
assert [len(u.get(BASE+"calls").json()) for u in users] == [1, 1, 0, 0]
print("PASS exclusive outbound lease, reuse without history or inbound fallback")
assert post(op, "admin/lines", did="+390600002", ingress="line2", secret_ref="sim2").ok
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    codes = list(pool.map(lambda s: post(s, "line/request").status_code, users[2:]))
assert sorted(codes) == [200, 409], codes
assert users[2+codes.index(200)].get(BASE+"line").json()["state"] == "pending"
print("PASS forwarding capacity race")

follow = dict(source_call=first, destination="+15145550123", title="Ask about the unresolved point",
              idempotency_key=str(uuid.uuid4()))
assert post(users[winner], "tasks", **{k:v for k,v in follow.items() if k != "destination"}).status_code == 422
assert post(users[other], "tasks", **follow).status_code == 404
child = post(users[winner], "tasks", **follow).json()
assert child["state"] == "draft"
assert post(users[winner], "tasks", **follow).json()["id"] == child["id"]
assert post(users[winner], "tasks", **{k:v for k,v in follow.items() if k != "source_call"}).status_code == 409
assert users[winner].get(BASE+"tasks").json()[0]["source_call"] == first
assert len(users[winner].get(BASE+"calls").json()) == 1
print("PASS private follow-up draft linked once with fresh destination and no dispatch")
