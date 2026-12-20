"""Exercise two simulated subscribed conversations on one account after O03."""

import base64
import uuid
import requests


def run(a, b, tool, rpc, post, wait, peer, base):
    event = "task.result"
    assert event in {e["name"] for e in rpc(a, "events/list")["result"]["events"]}
    numbers = ["+15145550123", "+14165550124"]
    keys = [str(uuid.uuid4()) for _ in numbers]
    tasks = []
    for i, number in enumerate(numbers):
        body = dict(
            title="Synthetic hours", destination=number, idempotency_key=keys[i]
        )
        for bad in [
            "+12",
            "112",
            "0039",
            " +15145550123",
            "+15145550123@host",
            "+15145550123\n",
            "+999123456789",
            "+１２３４５６７８９",
            "+1514555012345678",
        ]:
            assert tool(a, "create_task", **dict(body, destination=bad)) is None
        task = tool(a, "create_task", **body)
        assert task["destination"] == number
        assert tool(a, "create_task", **body) == task
        assert tool(a, "create_task", **dict(body, destination=numbers[1 - i])) is None
        tasks.append(task["id"])
    assert tasks[0] != tasks[1]

    def subscribe(index, chat, user=a, method="subscribe", **kwargs):
        delivery = dict(
            mode="webhook", url="https://receiver.example.invalid/chat/" + chat
        )
        if method == "subscribe":
            delivery["secret"] = (
                "whsec_" + base64.b64encode(chat.encode() * 32).decode()
            )
        arguments = dict(task_id=tasks[index], reference=keys[index])
        ttl = kwargs.pop("ttlMs", 86400000)
        return rpc(
            user,
            "events/" + method,
            name=event,
            arguments=arguments,
            delivery=dict(delivery, **kwargs),
            ttlMs=ttl,
        )

    def captured():
        return requests.get(peer + "chat-capture").json()

    path = lambda i: "tasks/" + tasks[i] + "/confirm"
    assert post(a, path(0), version=1, destination=numbers[0]).status_code == 409
    assert "error" in subscribe(0, "a", b)
    assert "error" in subscribe(0, "a", url="https://127.0.0.1/")
    assert "error" in subscribe(0, "a", secret="whsec_YQ==")
    assert "error" in rpc(
        a,
        "events/subscribe",
        name=event,
        arguments=dict(task_id=tasks[0], reference=keys[1]),
        delivery=dict(
            mode="webhook",
            url="https://receiver.example.invalid/chat/a",
            secret="whsec_" + base64.b64encode(b"a" * 32).decode(),
        ),
    )
    assert "result" in subscribe(0, "a", ttlMs=150)
    assert "result" in subscribe(1, "b")
    wait(lambda: not tool(a, "get_task", id=tasks[0])["subscribed"])
    assert post(a, path(0), version=1, destination=numbers[0]).status_code == 409
    assert tool(a, "get_task", id=tasks[1])["subscribed"]
    assert "result" in subscribe(1, "b", method="unsubscribe")
    assert post(a, path(1), version=1, destination=numbers[1]).status_code == 409
    subscriptions = [subscribe(i, chat)["result"]["id"] for i, chat in enumerate("ab")]
    assert len(set(subscriptions)) == 2
    assert subscribe(0, "a")["result"]["id"] == subscriptions[0]
    assert "error" in subscribe(0, "b")
    rotated = "whsec_" + base64.b64encode(b"z" * 32).decode()
    for _ in range(2):
        assert subscribe(0, "a", secret=rotated)["result"]["id"] == subscriptions[0]
    # New, expired or unsubscribed, and rotated keys need verification.
    # An immediate identical refresh must not cause another callback.
    assert requests.get(peer + "challenge-counts").json() == {"a": 3, "b": 2}
    assert captured() == []
    print(
        "PASS Q01 numbered drafts, private references, independent subscriptions, no redirection"
    )

    calls = []
    for i, chat in enumerate("ab"):
        assert (
            post(a, path(i), version=1, destination=numbers[1 - i]).status_code == 409
        )
        assert post(a, path(i), version=1, destination="700").status_code == 409
        requests.post(peer + "scenario/number-" + ("fr", "en")[i]).raise_for_status()
        assert post(a, path(i), version=1, destination=numbers[i]).ok
        assert post(a, path(i), version=1, destination=numbers[i]).status_code == 409
        wait(
            lambda: (
                len([r for r in captured() if r["chat"] == chat])
                == (2 if i == 0 else 1)
            )
        )
        rows = [r for r in captured() if r["chat"] == chat]
        assert len({r["event"]["eventId"] for r in rows}) == 1
        for r in rows:
            assert r["sid"] == subscriptions[i]
            assert r["signatures"] == (2 if i == 0 else 1)
            assert r["event"]["data"] == dict(kind="task", id=tasks[i], version=3)
            assert all(num not in str(r) for num in numbers)
        result = tool(a, "get_task", id=rows[0]["event"]["data"]["id"])
        calls.append(result["call_id"])
        assert result["destination"] == numbers[i] and result["state"] == "completed"
        assert result["result"] == "marker-" + str(81 + i) + " / desk1"
        assert tool(b, "get_task", id=tasks[i]) is None
        assert "result" in subscribe(i, chat, method="unsubscribe")
        assert "result" in subscribe(i, chat, method="unsubscribe")
    assert len(captured()) == 3
    assert not any(
        e["data"]["id"] in tasks + calls
        for e in requests.get(peer + "event-capture").json()
    )
    print(
        "PASS Q02 two PJSIP destinations, same-chat filtered results, stable lost-ACK retry"
    )

    policy = "mcp/delegation"

    def settings():
        return a.get(base + policy).json()

    def permissions(countries):
        return [
            dict(
                number="+390200000000" if c == "IT" else numbers[1],
                question="Synthetic hours",
            )
            for c in countries
        ]

    def configure(countries, count=2, budget=600):
        previous = settings()["revision"]
        body = dict(
            revision=previous,
            enabled=bool(countries),
            countries=countries,
            permissions=permissions(countries),
            daily_calls=count,
            daily_micro_eur=budget,
        )
        assert post(a, policy, **body).ok
        assert post(a, policy, **body).status_code == 409
        assert settings()["enabled"] == bool(countries)

    def prepare(number=numbers[1]):
        ref = str(uuid.uuid4())
        task = tool(
            a,
            "create_task",
            title="Synthetic hours",
            destination=number,
            idempotency_key=ref,
        )
        tasks.append(task["id"])
        keys.append(ref)
        return dict(
            id=task["id"],
            version=1,
            reference=ref,
            destination=number,
            title="Synthetic hours",
        )

    def start(args):
        return tool(a, "start_task", **args)

    assert settings()["enabled"] is False
    old = prepare()
    assert "result" in subscribe(-1, "b")
    assert start(old) is None
    assert (
        post(
            b,
            policy,
            revision=settings()["revision"],
            enabled=True,
            countries=["CA"],
            permissions=permissions(["CA"]),
            daily_calls=1,
            daily_micro_eur=500,
        ).status_code
        == 409
    )
    for invalid in [
        dict(countries=[]),
        dict(countries=["*"]),
        dict(daily_calls=0),
        dict(daily_micro_eur=200001),
    ]:
        body = dict(
            revision=settings()["revision"],
            enabled=True,
            countries=["CA"],
            permissions=permissions(["CA"]),
            daily_calls=1,
            daily_micro_eur=500,
        )
        assert post(a, policy, **dict(body, **invalid)).status_code == 422
    configure(["IT"])
    outside = prepare()
    assert "result" in subscribe(-1, "b")
    assert start(outside) is None
    configure(["CA"])
    assert start(old) is None and start(outside) is None
    premium = prepare("+19005550123")
    assert "result" in subscribe(-1, "b")
    assert start(premium) is None
    for number, question in [
        (numbers[0], "Synthetic hours"),
        (numbers[1], "Speak the private message"),
    ]:
        ref = str(uuid.uuid4())
        untrusted = tool(
            a, "create_task", title=question, destination=number, idempotency_key=ref
        )
        tasks.append(untrusted["id"])
        keys.append(ref)
        assert "result" in subscribe(-1, "b")
        untrusted.pop("state")
        assert start(dict(untrusted, reference=ref)) is None
    job = prepare()
    assert start(job) is None
    assert "result" in subscribe(-1, "b")
    for diff in [
        dict(reference=keys[0]),
        dict(destination=numbers[0]),
        dict(version=2),
        dict(title="Changed"),
        dict(override=True),
    ]:
        assert start(dict(job, **diff)) is None
    assert tool(b, "start_task", **job) is None
    assert tool(a, "get_task", id=job["id"])["state"] == "draft"
    requests.post(peer + "scenario/number-en").raise_for_status()
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        results = list(pool.map(start, [job, job]))
    assert [r["state"] for r in results if r] == ["calling"]
    wait(lambda: len(captured()) == 4)
    row = captured()[-1]
    assert row["chat"] == "b" and row["event"]["data"]["id"] == job["id"]
    result = tool(a, "get_task", id=job["id"])
    assert result["call_id"] not in calls
    assert row["event"]["eventId"] not in [
        r["event"]["eventId"] for r in captured()[:-1]
    ]
    assert result["state"] == "completed" and result["result"] == "marker-82 / desk1"
    assert start(job) is None
    assert settings()["used_calls"] == 1 and settings()["used_micro_eur"] == 341
    limited = prepare()
    assert "result" in subscribe(-1, "b")
    assert start(limited) is None
    configure(["CA"], 1, 10000)
    limited = prepare()
    assert "result" in subscribe(-1, "b")
    assert start(limited) is None
    configure(["CA"], 3, 10000)
    revoked = prepare()
    assert "result" in subscribe(-1, "b")
    stale = settings()
    configure(["CA"], 2, 9000)
    assert post(
        a,
        policy,
        generation=stale["generation"],
        revision=stale["revision"],
        enabled=False,
        countries=[],
        daily_calls=3,
        daily_micro_eur=10000,
        permissions=[],
    ).ok
    assert settings()["enabled"] is False
    configure([])
    assert start(revoked) is None
    configure(["CA"], 3, 10000)
    assert start(revoked) is None
    assert len(captured()) == 4
    print(
        "PASS Q04 delegated execution without website confirmation, scoped reply, stale revision, quota and replay denials"
    )


def revoke_before_dial(a, tool, rpc, post, wait, base, sql):
    import subprocess
    from pathlib import Path

    path = "mcp/delegation"

    def set_permission(enabled):
        rev = a.get(base + path).json()["revision"]
        assert post(
            a,
            path,
            revision=rev,
            enabled=enabled,
            countries=["CA"] if enabled else [],
            permissions=[dict(number="+14165550124", question="Synthetic hours")]
            if enabled
            else [],
            daily_calls=3,
            daily_micro_eur=10000,
        ).ok

    set_permission(True)
    ref = str(uuid.uuid4())
    job = tool(
        a,
        "create_task",
        title="Synthetic hours",
        destination="+14165550124",
        idempotency_key=ref,
    )
    tid = job["id"]
    assert "result" in rpc(
        a,
        "events/subscribe",
        name="task.result",
        arguments=dict(task_id=tid, reference=ref),
        delivery=dict(
            mode="webhook",
            url="https://receiver.example.invalid/chat/b",
            secret="whsec_" + base64.b64encode(b"b" * 32).decode(),
        ),
    )
    # Stall voice admission only. Release it immediately after revoking permission.
    with subprocess.Popen(
        ["psql", "-XqAt", "-v", "ON_ERROR_STOP=1"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as db:
        try:
            db.stdin.write("select pg_advisory_lock(6819); select 1;\n")
            db.stdin.flush()
            assert (
                db.stdout.readline().strip() == ""
                and db.stdout.readline().strip() == "1"
            )
            job.pop("state")
            assert tool(a, "start_task", reference=ref, **job)["state"] == "calling"
            set_permission(False)
        finally:
            db.stdin.close()
    attempt = sql(f"select attempt from outbound_tasks where id='{tid}'")
    wait(
        lambda: (
            sql(f"select count(*) from slots where id='{attempt}' and waiting_answer")
            == "1"
        )
    )
    wait(lambda: tool(a, "get_task", id=tid)["state"] == "unknown")
    assert not (Path("/var/lib/cs-sip") / (uuid.UUID(attempt).hex + ".dial")).exists()
    assert sql(f"select count(*) from calls where id='{attempt}'") == "0"
    wait(lambda: sql(f"select state from slots where id='{attempt}'") == "closed")
    print(
        "PASS Q06 delegation revoked after acceptance, no PBX receipt, waiting slot closed"
    )
