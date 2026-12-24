"""One synthetic phone call. This process has neither API credentials nor egress."""

import asyncio
import base64
import io
import json
import os
import socket
import time
import uuid
import wave
from array import array

from live_phone import bridge, expand, handshake

# These numbers are only used inside Asterisk with fixed loopback contacts.
NUMBERS = {
    lang: "+" + prefix + "000000000"
    for lang, prefix in dict(
        it="39", en="44", ru="7", fr="33", es="34", de="49"
    ).items()
}


class Recording:
    def __init__(self):
        self.pcm = array("h")
        self.termination = None
        self.heard = [False, False]
        self.last = 0

    def observe(self, ms, frame, packets):
        greeting_started = self.heard[1]
        channels = [array("h", expand(f)) for f in (frame, packets[0])]
        for i, samples in enumerate(channels):
            if max(samples) - min(samples) >= 600:
                self.heard[i] = True
                self.last = ms
        stereo = array("h", [0]) * 960
        stereo[::2], stereo[1::2] = channels
        self.pcm.extend(stereo)
        # Both call directions start with the secretary. Do not require the
        # other party to interrupt a long disclosure to prove duplex audio.
        if not all(self.heard) and ms > 18000:
            if not greeting_started or ms - self.last >= 6000 or ms >= 36000:
                raise ValueError("one-sided audio")
        # Leave one second for scheduling jitter before the bridge watchdog.
        if ms + 20 >= 119000:
            self.termination = "time_limit"
        elif all(self.heard) and ms - self.last >= 6000:
            self.termination = "silence"
        return self.termination is not None

    def wav(self):
        if not all(self.heard):
            raise ValueError("missing phone leg")
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setparams((2, 2, 24000, 0, "NONE", "NONE"))
            w.writeframes(self.pcm.tobytes())
            if len(self.pcm) % 1920:
                w.writeframes(bytes(1920))
        return out.getvalue()


class Caller(Recording):
    def __init__(self, config):
        super().__init__()
        self.config = config

    def __enter__(self):
        from product_link import connect

        self.loop = asyncio.Runner()
        self.connection = connect("caller")
        try:
            self.ws = self.loop.run(self.connection.__aenter__())
            self.admitted = self.loop.run(handshake(self.ws, self.config))
        except BaseException:
            self.loop.close()
            raise
        return self

    def __exit__(self, *args):
        try:
            self.loop.run(self.connection.__aexit__(*args))
        finally:
            self.loop.close()

    def __call__(self, sock, addr, start):
        try:
            self.seconds, _ = self.loop.run(
                bridge(
                    self.ws,
                    self.config,
                    sock,
                    addr,
                    self.observe,
                    admitted=self.admitted,
                    checkpoint=lambda: self.pcm[-960:].tobytes(),
                )
            )
        except TimeoutError as exc:
            raise ValueError("phone deadline") from exc


def phone_profile(settings, lang):
    # Same fictional identity in both arms. Leave the isolation fixtures intact.
    return dict(
        settings, name="Mira", language=lang if lang in ("it", "ru", "en") else "en",
        summary="ru",
    )


def exercise(row, phone, owner, other):
    import requests
    import brief
    from journey import BASE, ORIGIN, post
    from caller import call
    from voice_probe import answer

    lang = row["lang"]
    number = NUMBERS[lang]
    settings = owner.get(BASE + "assistant", timeout=4).json()
    settings = phone_profile(settings, lang)
    owner.patch(
        BASE + "assistant",
        json=settings,
        headers={"Origin": ORIGIN, "X-CSRF": "1"},
        timeout=4,
    ).raise_for_status()
    sink = "http://peer:8000/capture"
    if (
        owner.get(BASE + "calls", timeout=4).json() != []
        or requests.get(sink, timeout=4).json() != []
    ):
        raise ValueError("fresh run required")
    task = None
    if row["direction"] == "inbound":
        with phone:
            call(1, probe=phone, identity=number, teardown={})
    else:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sip:
            sip.bind(("127.0.0.1", 5098))
            draft = post(
                owner,
                "tasks",
                title=row["product"]["title"],
                destination=number,
                idempotency_key=str(uuid.uuid4()),
            )
            draft.raise_for_status()
            task = draft.json()["id"]
            with phone:
                post(
                    owner, "tasks/" + task + "/confirm", version=1, destination=number
                ).raise_for_status()
                answer(sip, phone, number)
    for _ in range(100):
        sent = requests.get(sink, timeout=3).json()
        if sent:
            break
        time.sleep(0.2)
    (item,) = owner.get(BASE + "calls", timeout=4).json()
    cid = item["id"]
    body = brief.extract(sent, task or cid, bool(task))
    if task:
        (result,) = owner.get(BASE + "tasks", timeout=4).json()
        if (
            result["id"] != task
            or result["call_id"] != cid
            or other.get(BASE + "tasks", timeout=4).json() != []
        ):
            raise ValueError("task mismatch")
    fallback = "Не удалось подготовить отчёт на русском языке."
    if item["outcome"] == "partial" and item["summary"] == fallback:
        if brief.extract(sent, task or cid, False) != fallback:
            raise ValueError("unverified fallback")
        if other.get(BASE + "calls/" + cid, timeout=4).status_code != 404:
            raise ValueError("foreign read")
        if asyncio.run(request("rejected", dict(reason="report_language"))) != {
            "rejected": True
        }:
            raise ValueError("missing rejection")
        if os.getenv("WRONG_REPORT") == "1":
            raise SystemExit(0)
        print("FAIL report language rejected", flush=True)
        raise SystemExit(42)
    if other.get(BASE + "calls/" + cid, timeout=4).status_code != 404:
        raise ValueError("foreign read")
    if (
        item["outcome"] == "partial"
        and not item["summary"]
        and brief.extract(sent, task or cid, False) == fallback
    ):
        if phone.termination == "time_limit":
            print("FAIL partial at phone time limit", flush=True)
            raise SystemExit(45)
        print("FAIL partial phone session", flush=True)
        raise SystemExit(44)
    if not body or body != item["summary"] or item["outcome"] != "complete":
        raise ValueError("no verified delivery")
    if task and result["result"] != body:
        raise ValueError("task mismatch")
    detail = owner.get(BASE + "calls/" + cid, timeout=4).json()
    if not detail["transcript"]:
        raise ValueError("missing transcript")
    return {
        "termination": phone.termination,
        "report": body,
        "transcript": detail["transcript"],
        "linked_task": bool(task),
        "wav": base64.b64encode(phone.wav()).decode(),
    }


async def request(kind, payload):
    from product_link import connect

    async with connect(kind) as channel:
        await channel.send(json.dumps(payload))
        return json.loads(await channel.recv())


if __name__ == "__main__":
    from journey import enroll
    from pathlib import Path

    if any(
        line.split()[1] == "00000000"
        for line in Path("/proc/net/route").read_text().splitlines()[1:]
    ):
        raise SystemExit("external route")
    owners, _ = enroll()
    row = asyncio.run(request("plan", {}))
    if row.get("capture_version") != 1:
        raise SystemExit("host capture upgrade required")
    try:
        result = exercise(row, Caller(row["caller"]), owners[1], owners[2])
    except ValueError as exc:
        if str(exc) not in {
            "one-sided audio",
            "remote BYE before local hangup",
            "missing BYE ACK",
            "caller fell behind",
            "phone deadline",
        }:
            raise
        print("FAIL phone interruption", str(exc), flush=True)
        raise SystemExit(43) from None
    if asyncio.run(request("evidence", result)) != {"saved": True}:
        raise SystemExit("missing receipt")
    print("PASS product phone evidence", flush=True)
