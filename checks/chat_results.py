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
