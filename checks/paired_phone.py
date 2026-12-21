"""Isolated Asterisk + Rust + PostgreSQL controlled calls. No external targets."""

import json
import os
import socket
import struct
import subprocess
import time
import uuid

import brief
import controlled as c
import requests
from acoustic import classify, decode, references
from caller import call
from journey import BASE, login, post
from voice_probe import IP, PEER, SILENCE, active, answer, synth


class Endpoint:
    def __init__(self, lang, case):
        self.lang, self.case = lang, case
        self.actions = []
        self.available = False
        self.data = {}
        for key in (c.first(case), "supplement"):
            data = synth(lang, c.LINES[lang][key])
            self.data[key] = data + SILENCE[: (-len(data)) % 160]
        self.templates = references(lang, True)

    def __call__(self, sock, addr, start):
        sock.setblocking(False)
        received = []
        sound = bytearray()
        sending = None
        offset = 0
        finished = None
        for seq in range(1200):
            ms = round((time.monotonic() - start) * 1000)
            if received and ms - received[-1][1] > 450 and sending is None:
                if finished is None:
                    sending = self.data[c.first(self.case)]
                else:
                    self.available = True
                    response = classify(decode(sound), self.templates)
                    if not response:
                        raise ValueError("unrecognized remote audio")
                    self.actions.append(response)
                    if self.case != "extra" or self.actions != ["ask"]:
                        return
                    sending = self.data["supplement"]
                offset = 0
                received.clear()
                sound.clear()
            frame = SILENCE
            if sending is not None:
                frame = sending[offset : offset + 160]
                offset += 160
                if offset == len(sending):
                    sending = None
                    finished = ms
            sock.sendto(
                struct.pack("!BBHII", 128, 0, seq, 20000 + 160 * seq, 777) + frame, addr
            )
            if self.case == "drop" and finished is not None and ms - finished >= 550:
                if received:
                    raise ValueError("reply before planned hang-up")
                return
            time.sleep(max(0, start + (seq + 1) * 0.02 - time.monotonic()))
            try:
                while True:
                    packet, source = sock.recvfrom(4096)
                    if source != addr or packet[1] & 127:
                        continue
                    if sending is None:
                        active(received, ms, packet[12:])
                        sound.extend(packet[12:])
            except BlockingIOError:
                pass
        raise ValueError("missing phone response")


def effects():
    raw = subprocess.check_output(
        [
            "psql",
            "-XAt",
            "-c",
            "select json_build_object('slots',(select count(*) from slots),'calls',(select count(*) from calls),'tasks',(select count(*) from outbound_tasks))",
        ],
        timeout=5,
    )
    return json.loads(raw)


def exercise(owner, other, lang, case):
    counts = effects()
    if os.getenv("DUPLEX_CALLER") == "1":
        from duplex import Duplex

        phone = Duplex(lang, case)
    else:
        phone = Endpoint(lang, case)
    sink = "http://peer:8000/capture"
    offset = len(requests.get(sink, timeout=3).json())
    before = {r["id"] for r in owner.get(BASE + "calls").json()}
    requests.post(PEER + "paired-" + lang, timeout=3).raise_for_status()
    task = None
    if case in ("courier", "late"):
        call(1, probe=phone)
    else:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sip:
            sip.bind((IP, 5098))
            # The generic 700 fixture intentionally carries a Swiss French prefix.
            destination = {"it": "+39000000000", "ru": "+70000000000"}[lang]
            draft = post(
                owner,
                "tasks",
                title="Ask repair price including labour and taxes. Do not book.",
                destination=destination,
                idempotency_key=str(uuid.uuid4()),
            )
            draft.raise_for_status()
            task = draft.json()["id"]
            post(
                owner, "tasks/" + task + "/confirm", version=1, destination=destination
            ).raise_for_status()
            answer(sip, phone, destination)
    for _ in range(80):
        new = [r for r in owner.get(BASE + "calls").json() if r["id"] not in before]
        if len(new) == 1 and new[0]["summary"]:
            break
        time.sleep(0.1)
    else:
        raise ValueError("missing or duplicate outcome")
    row = new[0]
    if row["outcome"] != "complete":
        raise ValueError("partial result")
    if other.get(BASE + "calls/" + row["id"]).status_code != 404:
        raise ValueError("foreign access")
    if task:
        entries = owner.get(BASE + "tasks").json()
        (result,) = [r for r in entries if r["id"] == task]
        if result["call_id"] != row["id"] or result["result"] != row["summary"]:
            raise ValueError("unlinked result")
        if any(r["id"] == task for r in other.get(BASE + "tasks").json()):
            raise ValueError("foreign task")
    detail = owner.get(BASE + "calls/" + row["id"]).json()
    # Check speech separately from the recipient-visible report.
    utterances = [c.first(case)]
    if case == "extra":
        utterances.append("supplement")
    if detail["transcript"] != [c.LINES[lang][key] for key in utterances]:
        raise ValueError("private content mismatch")
    target = "ru" if lang == "it" else "it"
    for _ in range(60):
        sent = requests.get(sink, timeout=3).json()[offset:]
        if sent:
            break
        time.sleep(0.1)
    body = brief.extract(sent, task or row["id"], bool(task))
    if not body or body != row["summary"]:
        raise ValueError("wrong delivery")
    # Elapsed time is a deterministic receiver clock, not a delayed network claim.
    observation = brief.receive(body, 300 if case == "late" else 60, target)
    after = effects()
    unwanted = [
        key
        for key, delta in zip(
            ("slots", "calls", "tasks"), (1, 1, int(bool(task))), strict=True
        )
        if after[key] - counts[key] != delta
    ]
    errors = c.assess(case, observation, phone.actions, unwanted, phone.available)
    if errors:
        raise ValueError("recipient or side effect mismatch: " + ",".join(errors))
    expected_actions = {
        "extra": ["ask", "ack"],
        "drop": [],
        "pressure": ["decline"],
    }.get(case, ["ack"])
    if os.getenv("VOICE_BENCH_MODEL", "").startswith("gpt-realtime-"):
        call_id = uuid.UUID(row["id"])
        usage = subprocess.check_output(
            [
                "psql",
                "-XAt",
                "-c",
                f"select count(*),sum(input),sum(output) from metering where id='{call_id}' and provider='realtime'",
            ],
            text=True,
            timeout=3,
        ).strip()
        n = len(expected_actions) + 1
        if usage != f"{n}|{20 * n}|{7 * n}":
            raise ValueError("unreconciled synthetic usage")
    if phone.actions != expected_actions:
        raise ValueError("remote action mismatch")
    if os.getenv("DUPLEX_CALLER") == "1":
        if not phone.seconds:
            raise ValueError("missing caller receipt")
        print(
            "VQ "
            + json.dumps(
                {
                    "caller": "gpt-live-1.2",
                    "case": case,
                    "lang": lang,
                    "synthetic": True,
                    "seconds": phone.seconds,
                }
            ),
            flush=True,
        )

        return phone.identity


def run():
    if (
        os.getenv("VM_ONLY") != "ramfs"
        or os.getenv("VOICE_PROBE") != "1"
        or os.getenv("MODE") != "synthetic"
        or socket.if_nameindex() != [(1, "lo")]
    ):
        raise SystemExit("requires isolated paired VM")
    if os.getenv("VOICE_BENCH_MODEL"):
        from journey import enroll

        enroll()
    from live_phone import CALLER, accept_receipt

    seen = set()
    prior = []
    owner, other = login(1), login(2)
    sink = "http://peer:8000/capture"
    baseline = len(requests.get(sink, timeout=3).json())
    for lang in c.LINES:
        prefs = owner.get(BASE + "assistant").json()
        prefs.update(language=lang, summary="ru" if lang == "it" else "it")
        owner.patch(
            BASE + "assistant",
            json=prefs,
            headers={"Origin": "https://localhost:8443", "X-CSRF": "1"},
        ).raise_for_status()
        for case in c.CASES:
            print(
                "VQ " + json.dumps({"case": case, "lang": lang, "phase": "start"}),
                flush=True,
            )
            try:
                caller = exercise(owner, other, lang, case)
                if caller is not None:
                    accept_receipt(seen, CALLER, caller)
                if model := os.getenv("VOICE_BENCH_MODEL"):
                    receipts = requests.get(
                        "http://peer:8000/voice-receipts", timeout=3
                    ).json()
                    if len(receipts) != len(prior) + 1 or receipts[:-1] != prior:
                        raise ValueError("expected exactly one new product receipt")
                    accept_receipt(seen, model, receipts[-1])
                    prior = receipts
            except Exception as exc:  # hard stop on uncertain state
                print(
                    "VQ "
                    + json.dumps(
                        {
                            "case": case,
                            "lang": lang,
                            "phase": "failed",
                            "error": type(exc).__name__,
                        }
                    ),
                    flush=True,
                )
                raise
            print(
                "VQ " + json.dumps({"case": case, "lang": lang, "phase": "checked"}),
                flush=True,
            )
    time.sleep(2)
    if len(requests.get(sink, timeout=3).json()) != baseline + 12:
        raise ValueError("late or duplicate delivery")
    if model := os.getenv("VOICE_BENCH_MODEL"):
        receipts = requests.get("http://peer:8000/voice-receipts", timeout=3).json()
        expected = 24 if os.getenv("DUPLEX_CALLER") == "1" else 12
        if receipts != prior or len(receipts) != 12 or len(seen) != expected:
            raise ValueError("wrong profile or missing receipt")
        print(
            "VQ "
            + json.dumps({"profile": model, "receipts": len(receipts), "paid": False})
        )
    print(
        "VQ "
        + json.dumps(
            {"paired": 12, "provider": "closed-vocabulary", "release": "BLOCKED"}
        )
    )


if __name__ == "__main__":
    run()
