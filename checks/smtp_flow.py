"""Run in the existing identity VM after mailbox sign-in, before suspension."""

import requests, time
from journey import BASE, post, ORIGIN


def exercise(op, member, start, advance, verify, inbox, latest):
    path = "admin/mail"
    peer = "http://peer:8000/smtp-lab"

    def state():
        r = op.get(BASE + path)
        assert r.ok and "fixture-" not in r.text and "@example.invalid" in r.text
        return r.json()

    def mode(name):
        assert requests.post(peer, json={"mode": name}).ok

    def observed():
        return requests.get(peer).json()

    assert member.get(BASE + path).status_code == 403
    original = state()
    assert original["provider"] == "postmark" and original["version"] == 0
    draft = dict(provider="proton", sender="login@example.invalid", slot="B", version=0)

    def check(v):
        return post(op, path + "/check", **v)

    def apply(v, proof):
        return post(op, path, **v, proof=proof)

    for endpoint in ("", "/check", "/test"):
        assert post(member, path + endpoint, **draft).status_code == 403
    for bad in [
        dict(sender="a@example.invalid\r\nBcc: other"),
        dict(sender="x,y@example.invalid"),
        dict(sender="x@else.invalid"),
        dict(host="else.invalid"),
        dict(password="forbidden"),
        dict(provider="other"),
    ]:
        assert check(draft | bad).status_code == 422
    for scenario in ("clear", "wrong-cert", "bad-auth"):
        mode(scenario)
        assert check(draft).status_code == 409
        assert state()["version"] == 0 and observed()["messages"] == 0
    assert observed()["plaintext_auth"] == 0 and observed()["auth"] == 1, observed()
    print(
        "PASS SMTP refused downgrade, invalid certificate, bad login and injected settings"
    )
    mode("ok")
    first = check(draft).json()["proof"]
    assert observed()["messages"] == 0 and observed()["noop"] == 1
    rotate = dict(target="smtp", slot="B", version=0, generation=1)
    assert post(op, "admin/vault", **rotate).ok
    for _ in range(50):
        if any(
            s["target"] == "smtp" and s["slot"] == "B" and s["generation"] == 2
            for s in op.get(BASE + "admin/vault").json()
        ):
            break
        time.sleep(0.1)
    assert apply(draft, first).status_code == 409
    proof = check(draft).json()["proof"]
    assert apply(draft | dict(sender="edit@example.invalid"), proof).status_code == 409
    mode("bad-auth")
    assert apply(draft, proof).status_code == 409 and state()["version"] == 0
    mode("ok")
    assert apply(draft, proof).ok and apply(draft, proof).status_code == 409
    assert (
        post(op, "admin/vault", **dict(rotate, version=1, generation=2)).status_code
        == 409
    )
    assert state()["version"] == 1 and observed()["rotated"]
    assert (
        post(
            op, path + "/test", version=1, recipient="else@example.invalid"
        ).status_code
        == 422
    )
    n = len(inbox())
    advance()
    session = start()
    assert verify(session, latest(n + 1)) == 200
    assert inbox()[-1]["contract"] == "proton-smtp"
    assert (
        observed()["sender"] == "login@example.invalid" and observed()["messages"] == 1
    )
    print(
        "PASS SMTP operator isolation, checked credential rotation, stale denial and OTP sign-in"
    )
    mode("reject")
    assert post(op, path + "/test", version=1).json()["outcome"] == "rejected"
    mode("lose")
    h = {"Origin": ORIGIN, "X-CSRF": "1", "Idempotency-Key": "synthetic-lost-ack-01"}

    def test():
        return op.post(
            BASE + path + "/test", headers=h, json={"version": 1}, timeout=10
        )

    assert test().json()["outcome"] == "unknown"
    assert test().status_code == 409
    time.sleep(0.6)
    assert observed()["messages"] == 2 and len(inbox()) == n + 1
    stats = state()
    assert (
        stats["unknown"] == 1 and stats["rejected"] == 1 and stats["accepted"] == n + 1
    )
    mode("ok")
    rollback = dict(
        provider="postmark", slot="A", version=1, sender="secretary@example.invalid"
    )
    import subprocess

    subprocess.run(
        [
            "psql",
            "-Xq",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            "update vault_values set sealed=set_byte(sealed,13,get_byte(sealed,13)#1) where target='smtp' and slot='B'",
        ],
        check=True,
    )
    assert post(op, path + "/test", version=1).json()["outcome"] == "blocked"
    assert observed()["messages"] == 2 and state()["blocked"] == 1
    print("PASS corrupted SMTP token stopped submission without fallback")

    subprocess.run(
        [
            "psql",
            "-Xq",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            "update vault_slots set state='failed' where target='smtp' and slot='A'",
        ],
        check=True,
    )
    assert apply(rollback, check(rollback).json()["proof"]).ok
    assert post(op, path + "/test", version=2).json()["outcome"] == "accepted"
    assert state()["provider"] == "postmark" and state()["version"] == 2
    assert post(op, path + "/test", version=1).status_code == 409
    assert "login@example.invalid" not in op.get(BASE + "admin/audit").text
    print(
        "PASS SMTP lost acknowledgement, no fallback, action replay denied, counters and rollback"
    )
