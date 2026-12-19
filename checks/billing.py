"""Only after a synthetic call journey. No real invoice IDs or amounts."""

import os, subprocess
from journey import BASE, post, login

assert os.environ["VM_ONLY"] == "ramfs" and os.listdir("/sys/class/net") == ["lo"]
op = login(0)
a = login(1)
b = login(2)
path = "admin/charges"
assert a.get(BASE + path).status_code == 403
rows = op.get(BASE + path).json()
assert len(rows) == 1
r = rows[0]
assert (
    r["input"] == 28
    and r["output"] == 12
    and r["estimate"] == 341
    and r["invoiced"] == 0
)
assert r["currency"] == "EUR" and "summary" not in r and "email" not in r


def charges(s):
    return s.get(BASE + "costs").json()


assert charges(a)["input"] == 28 and charges(b)["input"] == 0
bill = dict(
    id=r["id"],
    provider="openai",
    reference="fixture-line-01",
    amount=405,
    currency="EUR",
)
assert post(a, path, **bill).status_code == 403
for bad in [dict(currency="USD"), dict(amount=-1), dict(provider="other")]:
    assert post(op, path + "/preview", **(bill | bad)).status_code == 422
p = post(op, path + "/preview", **bill).json()
assert p["budget"] == 405 and charges(a)["invoiced"] == 0
assert post(op, path, **dict(bill, amount=1), proof=p["proof"]).status_code == 409
assert post(op, path, **bill, proof=p["proof"]).ok
assert post(op, path, **bill, proof=p["proof"]).status_code == 409
assert charges(a)["invoiced"] == 405 and charges(b)["invoiced"] == 0
carrier = dict(bill, provider="carrier", reference="fixture-line-02", amount=19)
q = post(op, path + "/preview", **carrier).json()
assert post(op, path, **carrier, proof=q["proof"]).ok
assert charges(a)["budget"] == 424
assert charges(a)["estimate"] == 341 and charges(a)["carrier"] == 19
assert "fixture-line" not in op.get(BASE + "admin/audit").text
assert (
    subprocess.check_output(
        ["psql", "-XAt", "-c", "select count(*) from metering"]
    ).strip()
    == b"2"
)
print(
    "PASS provider units deduped, scoped costs, invoice preview, conflict and admission surcharge"
)
