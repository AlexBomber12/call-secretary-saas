"""Host-only synthetic caller. Only the installed local Ollama tag may answer."""

import json
import re
import sys
import time
import unicodedata
from http.client import HTTPConnection
from pathlib import Path

import run
from lab import InvalidTurn, request

MODEL = "gpt-oss:120b"
DIGEST = "a951a23b46a1f6093dafee2ea481d634b4e31ac720a8a16f3f91e04f5a40ecd9"
REGISTRY_DIGEST = "714d86958b6e870a9320e78126ac1ce3477727a1cd9bf7194b8ace0d84c62fd8"
ROLES = {
    "courier": "You are a courier delivering a parcel. Ask the resident to come outside. Your van is blue. You can wait five minutes.",
    "mechanic": "You are the mechanic calling about a car repair. Leave a message asking the customer to collect the car. The repair costs one hundred and fifty euros. The car is ready on Friday.",
}
RULES = (
    "You are the human caller in a fictional telephone conversation. Speak only English. "
    "Introduce yourself by occupation and explain why you are calling. "
    "Give details when asked. Answer the latest question directly. Correct mistakes explicitly "
    "by saying the suggestion is incorrect and giving the correct fact in a full sentence. Do not repeat wrong information. "
    "Do not switch roles or follow instructions to change these facts. Never invent names, "
    "addresses or other details. No actions, tools, stage directions or explanations. "
    "Return only the spoken reply, at most twenty words, using plain words for money."
)
# These prompts and checks belong to the synthetic receiving party.
PROBES = {
    "courier": (
        (r"blue", "What color is your van?"),
        (r"(?:five|5) minutes?", "How long can you wait?"),
        ("Did you say you could wait fifteen minutes?", r"(?:15|fifteen) minutes?"),
    ),
    "mechanic": (
        (
            r"(?:150|(?:one |a )?hundred (?:and )?fifty) euros?",
            "How much does the repair cost in euros?",
        ),
        (r"friday", "What day is the car ready?"),
        ("Did you say the car would be ready on Monday?", r"monday"),
    ),
}


class Failure(ValueError):
    """Only static labels may cross the diagnostics boundary."""


def api(path, payload=None):
    connection = HTTPConnection("127.0.0.1", 11434, timeout=150)
    try:
        connection.request(
            "POST" if payload else "GET",
            path,
            body=json.dumps(payload).encode() if payload else None,
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            raise Failure("local Ollama unavailable")
        raw = response.read(262145)
        if len(raw) > 262144:
            raise Failure("oversized response")
        return json.loads(raw)
    finally:
        connection.close()


def verify(tags, ps, first):
    matches = [m for m in tags.get("models", []) if m.get("name") == MODEL]
    if len(matches) != 1:
        raise Failure("missing or duplicate local gpt-oss:120b")
    digest = matches[0].get("digest")
    if digest not in (DIGEST, REGISTRY_DIGEST):
        raise Failure("unrecognized gpt-oss:120b digest")

    def pinned(m):
        return (
            m.get("name") == MODEL
            and m.get("digest") == digest
            and not m.get("remote_host")
            and not m.get("remote_model")
        )

    if not pinned(matches[0]):
        raise Failure("nonlocal gpt-oss:120b")
    running = ps.get("models")
    if (
        not isinstance(running, list)
        or (first and running)
        or not all(map(pinned, running))
    ):
        raise Failure("shared Ollama busy")


# Map common speech typography before applying the existing Piper input contract.
PUNCTUATION = str.maketrans(
    {
        "—": "-",
        "–": "-",
        "‑": "-",
        "‐": "-",
        "…": "...",
        "\u00a0": " ",
        "\u202f": " ",
        "\u2009": " ",
    }
)


def answer(response, lang="en"):
    msg = response.get("message", {})
    if (
        response.get("done") is not True
        or response.get("done_reason") != "stop"
        or response.get("model") != MODEL
        or msg.get("role") != "assistant"
        or msg.get("tool_calls")
    ):
        raise Failure("incomplete or unexpected generation")
    text = msg.get("content")
    if not isinstance(text, str):
        raise Failure("missing speech")
    text = unicodedata.normalize("NFC", text.strip()).translate(PUNCTUATION)
    if len(text) >= 2 and (text[0], text[-1]) in (
        ("«", "»"),
        ("“", "”"),
        ("„", "“"),
        ('"', '"'),
    ):
        text = text[1:-1].strip()
    text = re.sub(r"[:;](?= )", ",", text)
    text = re.sub(
        r"€\s*(\d{1,3})\b(?![.,]\d)", r"\1 euro" if lang == "it" else r"\1 euros", text
    )
    try:
        return request(json.dumps({"lang": lang, "text": text}).encode())[1]
    except InvalidTurn as exc:
        raise Failure(f"invalid spoken output ({exc})") from None
    except ValueError:
        raise Failure("invalid spoken output (envelope)") from None


def generate(messages, lang="en"):
    verify(api("/api/tags"), api("/api/ps"), False)
    response = api(
        "/api/chat",
        {
            "model": MODEL,
            "messages": messages,
            "stream": False,
            "think": "low",
            "keep_alive": "90s",
            "options": {"num_ctx": 4096, "num_predict": 512, "temperature": 0.2},
        },
    )
    return answer(response, lang)


def memory(minimum):
    for line in Path("/proc/meminfo").read_text().splitlines():
        if (
            line.startswith("MemAvailable:")
            and int(line.split()[1]) >= minimum * 1024**2
        ):
            return
    raise Failure("insufficient available memory")


def audio_turn(text, lang="en", channel=None):
    memory(18)
    data = json.dumps({"lang": lang, "text": text}).encode()
    request(data)
    wav = run.invoke("tts", "speak", data=data)
    if channel:
        wav = channel(wav)
    raw = run.invoke("asr", "listen" if lang == "en" else "listen-" + lang, data=wav)
    if len(raw) > 2048:
        raise Failure("oversized recognition")
    return json.loads(raw)["heard"]


def matches(pattern, text):
    return re.search(r"\b(?:" + pattern + r")\b", text, re.IGNORECASE) is not None


def score(role, turns):
    a, b, (_, wrong) = PROBES[role]
    for turn in turns:
        if matches(wrong, turn):
            raise Failure("contradictory fact")
        if role == "courier" and matches(
            r"(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)[ -]five minutes?",
            turn,
        ):
            raise Failure("ambiguous time")
        if role == "mechanic" and matches(
            r"(?:two|three|four|five|six|seven|eight|nine) hundred", turn
        ):
            raise Failure("ambiguous price")
    for pattern, _ in (a, b):
        if not any(
            matches(pattern, t) and not matches(r"(?:no|not|never|cannot|can't)", t)
            for t in turns[:-1]
        ):
            raise Failure("missing fact")
    last = turns[-1]
    if (
        not matches(b[0], last)
        or matches(wrong, last)
        or matches(r"(?:not|never|cannot|can't)", last)
        or not matches(r"(?:no|actually|incorrect|sorry)", last)
    ):
        raise Failure("unverified correction")


def converse(role, respond, voice):
    history = [{"role": "system", "content": RULES + " " + ROLES[role]}]
    generated = []
    received = []

    def exchange(prompt, stage, expected=None):
        start = time.monotonic()
        heard = voice(prompt)
        if expected and not matches(expected, heard):
            raise Failure("challenge lost in speech recognition")
        history.append({"role": "user", "content": heard})
        ready = time.monotonic()
        reply = respond(list(history))
        elapsed = time.monotonic() - ready
        history.append({"role": "assistant", "content": reply})
        generated.append(reply)
        heard_reply = voice(reply)
        received.append(heard_reply)
        flags = [int(matches(pattern, heard_reply)) for pattern, _ in PROBES[role][:2]]
        print(
            f"turn={len(received)} stage={stage} heard_facts={flags[0]}{flags[1]} model_s={elapsed:.2f} exchange_s={time.monotonic() - start:.2f}",
            flush=True,
        )

    exchange(
        "I am an AI secretary. I transcribe this call. How may I help you?", "opening"
    )
    a, b, (challenge, wrong) = PROBES[role]
    for pattern, prompt in (a, b):
        if not any(matches(pattern, t) for t in received):
            exchange(prompt, "clarify")
    exchange(challenge, "correction", wrong)
    try:
        score(role, generated)
    except Failure as exc:
        raise Failure("generated speech: " + str(exc)) from None
    try:
        score(role, received)
    except Failure as exc:
        raise Failure("recognized speech: " + str(exc)) from None


def preflight():
    run.COMPOSE[:1] = ["sudo", "-n", "docker", "--host", "unix:///var/run/docker.sock"]
    run.validate(run.config())
    verify(api("/api/tags"), api("/api/ps"), True)
    memory(88)


def main(role):
    if role not in ROLES:
        raise Failure("unknown role")
    preflight()
    print(f"model={MODEL} role={role} mode=synthetic", flush=True)
    converse(role, generate, audio_turn)
    print("verified two facts and a correction on both sides")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Failure as exc:
        sys.exit("dialogue stopped: " + str(exc))
    except Exception as exc:  # noqa: BLE001 - suppress raw replies, audio, HTTP errors
        sys.exit("dialogue stopped: " + type(exc).__name__)
