"""T04/T06/T16 synthetic handset. Only loopback signaling and the internal peers."""

import sys
import time

import requests
from caller import call
from controlled import LINES
from journey import BASE, ORIGIN, login, post
from paired_phone import Endpoint

PEER = "http://peer:8000/"
contact = sys.stdin.readline().strip()


def count():
    return requests.get(PEER + "voice-starts", timeout=3).json()


def calls(session):
    response = session.get(BASE + "calls", timeout=4)
    response.raise_for_status()
    return response.json()


def enroll():
    for _ in range(60):
        try:
            if (
                requests.get(BASE + "me", timeout=1).status_code == 401
                and requests.get(PEER + "keys", timeout=1).ok
            ):
                break
        except requests.RequestException:
            pass
        time.sleep(0.25)
    operator = login(0)
    members = []
    for i in [1, 2]:
        post(
            operator,
            "admin/lines",
            did="+39060000" + str(i),
            ingress="line" + str(i),
            secret_ref="sim" + str(i),
        ).raise_for_status()
        invitation = post(
            operator, "admin/invitations", email=f"u{i}@example.invalid", internal=True
        )
        invitation.raise_for_status()
        session = login(i, invitation.json()["invite"])
        post(session, "enrollment/claim").raise_for_status()
        # Claim rotates the Secure cookie. Use a fresh synthetic identity login.
        session = login(i)
        line = session.get(BASE + "line", timeout=4)
        line.raise_for_status()
        assert line.json()["did"] == "+39060000" + str(i)
        members.append(session)
    return members


def activate():
    owner, other = enroll()
    for forwarded in [False, True]:
        challenge = post(owner, "line/challenges")
        challenge.raise_for_status()
        call(1, code=challenge.json()["code"], contact=contact)
        assert owner.get(BASE + "line").json()["verified"]
        post(owner, "line/confirm", forwarded=forwarded).raise_for_status()
        assert count() == 0 and calls(owner) == calls(other) == []
    settings = owner.get(BASE + "assistant").json()
    settings.update(name="Mira", language="it", summary="ru")
    owner.patch(
        BASE + "assistant",
        json=settings,
        headers={"Origin": ORIGIN, "X-CSRF": "1"},
        timeout=5,
    ).raise_for_status()
    print("PASS two pending DTMF challenges, no model sessions")


def speak(case):
    owner, other = login(1), login(2)
    before = {r["id"] for r in calls(owner)}
    phone = Endpoint("it", case)
    identity = "anonymous" if case == "courier" else "+390600008"
    requests.post(PEER + "scenario/paired-it", timeout=3).raise_for_status()
    call(1, contact=contact, identity=identity, probe=phone, teardown={})
    assert phone.actions == (["ack"] if case == "courier" else ["ask", "ack"])
    for _ in range(80):
        new = [r for r in calls(owner) if r["id"] not in before]
        if len(new) == 1 and new[0]["summary"]:
            break
        time.sleep(0.15)
    else:
        raise AssertionError("no unique summary")
    (item,) = new
    assert item["outcome"] == "complete", item["outcome"]
    key = "calls/" + item["id"]
    detail = owner.get(BASE + key, timeout=4).json()
    expected = ["courier"] if case == "courier" else ["base", "supplement"]
    assert detail["transcript"] == [LINES["it"][k] for k in expected]
    assert detail["caller"] == (None if case == "courier" else identity)
    assert detail["summary"] == item["summary"]
    assert all(
        x in item["summary"]
        for x in (
            ["Курьер", "3", "пункт выдачи"]
            if case == "courier"
            else ["80", "30", "110", "итог неизвест"]
        )
    )
    assert other.get(BASE + key, timeout=4).status_code == 404 and not calls(other)
    assert login(0).get(BASE + key, timeout=4).status_code in (403, 404)
    assert (
        count() == len(before) + 1
        and len(requests.get(PEER + "voice-receipts", timeout=3).json()) == count()
    )
    print(
        "PASS",
        case,
        "duplex speech, private transcript, Russian result and foreign denial",
    )


if __name__ == "__main__":
    phase = sys.argv[1]
    if phase == "closed":
        call(1, contact=contact, reject=403)
        assert count() == 0
    elif phase == "run":
        activate()
        call(2, contact=contact, reject=403)
        # A valid registration token must never create a catch-all extension.
        call(9, contact=contact.replace("+390600001@", "+390600009@"), reject=404)
        call(1, contact=contact.split(";")[0], reject=401)
        call(1, contact=contact + "bad", reject=401)
        assert count() == 0
        print(
            "PASS conflicting destination, unknown extension, absent and forged registration token denied"
        )
        speak("courier")
        speak("extra")
    elif phase == "overlap":
        call(1, port=5081, contact=contact, reject=403)
        assert count() == 2
    elif phase == "drained":
        call(1, contact=contact, reject=403)
        assert count() == 2 and len(calls(login(1))) == 2 and not calls(login(2))
        assert not requests.get(PEER + "capture", timeout=4).json()
    else:
        raise ValueError("unknown phase")
