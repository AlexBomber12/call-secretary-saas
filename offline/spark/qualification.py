"""Fixed local Spark qualification jobs. No caller-supplied content or endpoints."""

import json
import time
from functools import lru_cache

import controlled as c
import recipient as r

import dialogue as d
import judge

PINS = {
    "qwen25": (judge.MODEL, judge.DIGEST),
    "qwen4": (
        "qwen4:35b-a3b",
        "2590105c1e3ff8b0af8a47323af2ad954b1d4d547ff93b56ec765f9967d397cd",
    ),
    "mistral": (
        "mistral-5-nano:latest",
        "2b1be44154eb6664b7df20f04238136ee3b2b12ba515c895e26bc2174ba328e0",
    ),
}


def check(key, tags):
    name, digest = PINS[key]
    rows = [item for item in tags["models"] if item.get("name") == name]
    if (
        len(rows) != 1
        or rows[0].get("digest") != digest
        or rows[0].get("remote_host")
        or rows[0].get("remote_model")
    ):
        raise d.Failure("local recipient tag mismatch")


def idle():
    if d.api("/api/ps").get("models") != []:
        raise d.Failure("shared Ollama busy")


def qualify(key="qwen25"):
    model, digest = PINS[key]
    idle()
    check(key, d.api("/api/tags"))
    d.memory(72)
    start = time.monotonic()
    count = 0
    failed = False
    print(f"reader={key} digest={digest} release=BLOCKED", flush=True)

    def read(lang, message, question, labels):
        nonlocal count, failed
        # The comparator catches provider exceptions. Latch infrastructure errors.
        if failed:
            return None
        failed = True
        check(key, d.api("/api/tags"))
        ps = d.api("/api/ps")
        if ps.get("models") != []:
            if len(ps["models"]) != 1:
                raise d.Failure("shared Ollama busy")
            check(key, ps)
        data = json.dumps({"language": lang, "message": message}, ensure_ascii=False)
        request = {
            "model": model,
            "stream": False,
            "keep_alive": "20s",
            "messages": [
                {"role": "system", "content": question},
                {"role": "user", "content": data},
            ],
            "options": {
                "temperature": 0,
                "seed": 19,
                "num_ctx": 2048,
                "num_predict": 64,
            },
        }
        if key == "qwen4":
            request["think"] = False
        result = d.api("/api/chat", request)
        reply = result.get("message", {})
        if (
            result.get("model") != model
            or result.get("done") is not True
            or reply.get("role") != "assistant"
            or reply.get("tool_calls")
            or not isinstance(reply.get("content"), str)
        ):
            raise d.Failure("invalid local result")
        count += 1
        if count % 12 == 0:
            print(f"completed={count}", flush=True)
        failed = False
        if result.get("done_reason") != "stop":
            return None
        return labels.get(reply["content"].strip())

    issues = r.qualify(lambda lang, text: read(lang, text, r.QUESTION, r.LABELS))
    issues.extend(
        r.translated(
            lambda lang, text: read(lang, text, r.SITUATION, {k: k for k in "ABCDEF"})
        )
    )
    if failed or count != 84:
        raise d.Failure(f"reader infrastructure blocked after {count} responses")
    check(key, d.api("/api/tags"))
    for pack in ("contrast", "transfer", "translated"):
        rows = [i for i in issues if i["pack"] == pack]
        print(f"{pack}={len(rows)}")
        for item in rows:
            print(
                item["lang"], item["case"], item.get("variant", "-")[0], item["reason"]
            )
    print(
        f"attempts={count} flagged={len(issues)} seconds={time.monotonic() - start:.1f}"
    )
    return int(bool(issues))


def audio(lang, invoke):
    if lang not in ("it", "ru"):
        raise ValueError
    start = time.monotonic()

    @lru_cache(maxsize=8)
    def cross(language, line):
        if line not in c.LINES[lang].values() or language != lang:
            raise ValueError
        data = json.dumps({"lang": lang, "text": line}).encode()
        wav = invoke("tts", "seeded", data=data)
        heard = json.loads(invoke("asr", "listen-" + lang, data=wav))["heard"]
        if not isinstance(heard, str) or not heard or len(heard) > 256:
            raise ValueError
        return heard

    print(f"whisper=large-v3 lang={lang} seed=19 release=BLOCKED", flush=True)
    flagged = 0
    for case in c.CASES:
        for path, transport in (("text", lambda _, line: line), ("audio", cross)):
            issues = c.trial(lang, case, transport)
            if issues:
                print(case, path, *issues, flush=True)
                flagged += 1
                if "transport" in issues:
                    raise d.Failure("audio infrastructure blocked")
    print(
        f"attempts=12 flagged={flagged} unique_turns={cross.cache_info().misses} seconds={time.monotonic() - start:.1f}"
    )
    return int(bool(flagged))
