"""Run only on the private Compose network with fresh inventory."""

import requests, secrets, concurrent.futures

ORIGIN = "https://localhost:8443"
BASE = "http://api:8080/api/v1/"


def post(s, path, **data):
    return s.post(
        BASE + path,
        json=data,
        headers={
            "Origin": ORIGIN,
            "X-CSRF": "1",
            "Idempotency-Key": secrets.token_hex(16),
        },
        timeout=10,
    )


def callback_for(n, invite="", invalid=""):
    s = requests.Session()
    url = post(s, "auth/start", invite=invite).json()["url"]
    r = s.get(
        url.replace(ORIGIN, "http://peer:8000")
        + "&who="
        + str(n)
        + "&invalid="
        + invalid,
        allow_redirects=False,
    )
    callback = r.headers["Location"].replace(ORIGIN, "http://api:8080")
    for cookie in s.cookies:
        cookie.secure = False
    return s, callback


def login(n, invite=""):
    s, callback = callback_for(n, invite)
    assert s.get(callback, allow_redirects=False).status_code == 303
    for cookie in s.cookies:
        cookie.secure = False
    assert s.get(callback, allow_redirects=False).status_code == 403
    return s


def enroll():
    import time

    for _ in range(50):
        try:
            if (
                requests.get(BASE + "me", timeout=1).status_code == 401
                and requests.get("http://peer:8000/keys", timeout=1).ok
            ):
                break
        except requests.RequestException:
            pass
        time.sleep(0.2)
    op = login(0)
    assert op.post(BASE + "admin/lines", json={}).status_code == 403
    for n in range(1, 4):
        assert post(
            op,
            "admin/lines",
            did="+39060000" + str(n),
            ingress="line" + str(n),
            secret_ref="sim" + str(n),
        ).ok
    users = [
        login(
            i,
            post(op, "admin/invitations", email=f"u{i}@example.invalid", internal=i!=2).json()[
                "invite"
            ],
        )
        for i in range(1, 5)
    ]
    for s in users:
        assert s.get(BASE + "calls").status_code == 403
    for s in users[:2]:
        assert post(s, "enrollment/claim").ok
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        result = list(
            pool.map(lambda s: post(s, "enrollment/claim").status_code, users[2:])
        )
    assert sorted(result) == [200, 409]
    for s in users:
        for c in s.cookies:
            c.secure = False
        r = s.get(BASE + "line")
        if r.ok:
            assert s.get(BASE + "admin/health").status_code == 403
            assert post(s, "enrollment/claim").status_code == 403
    for i, member in enumerate(users,1):
        costs = member.get(BASE+"costs")
        if costs.ok:
            assert costs.json()["internal"] is (i != 2)
        else:
            assert costs.status_code == 403 and i in (3,4)
    print("PASS capacity race and callback replay")
    from caller import call
    import time, os

    owners = {}
    for s in users:
        line = s.get(BASE + "line")
        if line.ok:
            owners[int(line.json()["did"][-1])] = s
    assert len(owners) == 3

    def setup(i):
        s = owners[i]
        for forwarded in (False, True):
            r = post(s, "line/challenges")
            assert r.ok, r.status_code
            call(i, code=r.json()["code"])
            assert s.get(BASE + "line").json()["verified"]
            assert post(s, "line/confirm", forwarded=forwarded).ok
            assert not post(s, "line/confirm", forwarded=forwarded).ok
        assert s.get(BASE + "calls").json() == []
        settings = s.get(BASE + "assistant").json()
        settings["name"] = "desk" + str(i)
        assert s.patch(
            BASE + "assistant", json=settings, headers={"Origin": ORIGIN, "X-CSRF": "1"}
        ).ok
        link = post(s, "telegram/link").json()["token"]
        assert requests.post(
            BASE + "telegram/update",
            headers={"X-Telegram-Bot-Api-Secret-Token": os.environ["BOT_WEBHOOK"]},
            json={
                "message": {
                    "chat": {"type": "private", "id": i},
                    "from": {"id": i},
                    "text": "/start " + link,
                }
            },
        ).ok
        assert post(s, "telegram/confirm", full=True).ok

    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(setup, [1, 2, 3]))
    print("PASS two DTMF confirmations x3")
    return owners, op


if __name__ == "__main__":
    from caller import call
    import time, os

    owners, op = enroll()
    print("return time", call(1, n=8))
    time.sleep(1)
    assert owners[1].get(BASE + "calls").json()[0]["summary"] == "marker-8 / desk1"
    assert len(requests.get("http://peer:8000/capture").json()) == 1
    print("PASS first call and delivery")
    if os.getenv("FULL") == "yes":
        import threading
        from caller import WrongAudio

        requests.post("http://peer:8000/swap").raise_for_status()
        gate = threading.Barrier(2)
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            bad = [pool.submit(call, i, None, 110 + i, gate) for i in [1, 2]]
            for idx, t in enumerate(bad):
                try:
                    t.result()
                except WrongAudio as e:
                    assert e.args[1] == 40 + 2 * (112 - idx)
                else:
                    raise AssertionError("swap missed")
            print("PASS swapped media rejected twice", flush=True)
            time.sleep(0.8)
            baseline = {
                i: owners[i].get(BASE + "calls").json()[0]["id"] for i in [1, 2]
            }
            caps = len(requests.get("http://peer:8000/capture").json())
            assert caps == 3
            times = []
            expected = []
            release_ms = []
            ack_ms = []
            overlap_ms = []
            for j in range(34):
                group = [(i, j * 3 + i - 1) for i in range(1, 4 if j < 33 else 2)]
                gate = threading.Barrier(len(group))
                teardown = {}
                answered = {}
                jobs = [pool.submit(call, i, None, n, gate, teardown=teardown, answered=answered) for i, n in group]
                try:
                    times.extend(t.result() for t in jobs)
                except (AssertionError, TimeoutError):
                    # Only low-cardinality counters. Never retry or exclude a failed leg.
                    try:
                        health = op.get(BASE + "admin/health", timeout=2).json()
                        print("FAIL audio, batch", j + 1,
                              {k: health[k] for k in ("active", "blocked", "failures")}, flush=True)
                    except (requests.RequestException, KeyError, ValueError):
                        print("FAIL audio, health unavailable", flush=True)
                    raise
                # SIP BYE transmission alone does not establish that the previous
                # three voice leases were released. A fourth leg is a separate test.
                # Include BYE acknowledgement and the health query in the original limit.
                assert len(teardown) == len(group)
                if len(group) == 3:
                    assert set(answered) == set(teardown) == {1, 2, 3}
                    overlap = min(t for t, _ in teardown.values()) - max(answered.values())
                    assert overlap > 0, ("no triple overlap", j + 1)
                    overlap_ms.append(overlap * 1000)
                sent = max(t for t, _ in teardown.values())
                ack_ms.extend(1000 * delay for _, delay in teardown.values())
                deadline = sent + 0.5
                polls = 0
                while True:
                    queried = time.monotonic()
                    health = op.get(BASE+"admin/health", timeout=0.5).json()
                    now = time.monotonic()
                    polls += 1
                    assert now <= deadline, ("voice teardown deadline", j+1, polls,
                        health["active"], health["blocked"], health["failures"],
                        round(max(ack_ms)), round(1000*(now-queried)), round(1000*(now-sent)))
                    assert health["blocked"] == 0 and health["failures"] == 0
                    if health["active"] == 0:
                        break
                    time.sleep(0.01)
                release_ms.append(1000 * (now-sent))
                expected += group
                if j % 5 == 0:
                    print("triples", j + 1, flush=True)
            assert len(overlap_ms) == 33
            print("PASS 33 concurrent triples, shortest SIP overlap ms", round(min(overlap_ms)))
            print("PASS 100 BYE acknowledgements, max ACK and batch teardown ms",
                  round(max(ack_ms)), round(max(release_ms)), flush=True)
            time.sleep(1)
            print(
                "PASS first 20 matched SIP fixture windows; return p50/p95 seconds",
                sorted(times[:20])[9],
                sorted(times[:20])[18],
            )
            captured = requests.get("http://peer:8000/capture").json()[caps:]
            assert len(captured) == 100, len(captured)
            for i, s in owners.items():
                rows = []
                cursor = ""
                while True:
                    part = s.get(BASE + "calls", headers={"X-Cursor": cursor}).json()
                    rows.extend(part)
                    if len(part) < 30:
                        break
                    cursor = part[-1]["id"]
                own = [n for k, n in expected if i == k]
                assert len(rows) == len(own) + {1: 2, 2: 1, 3: 0}[i]
                if i in baseline:
                    assert rows[len(own)]["id"] == baseline[i]
                for row, n in zip(rows, reversed(own)):
                    marker = f"marker-{n} / desk{i}"
                    assert row["summary"] == marker and row["outcome"] == "complete", (
                        "owner result", i, n, row["outcome"], "summary matches",
                        row["summary"] == marker, "transcript matches",
                        s.get(BASE + "calls/" + row["id"]).json().get("transcript") == [marker],
                    )
                    path = BASE + "calls/" + row["id"]
                    assert s.get(path).json()["transcript"] == [marker]
                    for k in owners:
                        if k != i:
                            assert owners[k].get(path).status_code == 404
                    assert op.get(path).status_code == 403
                    match = [
                        x
                        for x in captured
                        if x["text"].startswith(marker + " · " + row["id"][:10])
                    ]
                    assert len(match) == 1 and match[0]["chat_id"] == i
            print(
                "PASS 100 positive, 33 triples, return audio, prompt, inbox, transcript, outbox, 200 foreign denials; p50/p95",
                sorted(times)[49],
                sorted(times)[94],
                flush=True,
            )
