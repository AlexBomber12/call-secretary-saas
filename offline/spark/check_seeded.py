"""Two fresh isolated containers must emit identical synthetic audio."""

import json

import run


def check():
    run.run("check")
    for lang in ("it", "ru"):
        data = json.dumps({"lang": lang, "text": run.LINES[lang]}).encode()
        first = run.invoke("tts", "seeded", data=data)
        second = run.invoke("tts", "seeded", data=data)
        if not first.startswith(b"RIFF") or len(first) <= 44 or first != second:
            raise ValueError("unstable synthetic waveform")


if __name__ == "__main__":
    check()
