"""One-shot GPU probe. No web server or remote model resolution."""

import hashlib
import io
import re
import sys
import wave
from pathlib import Path

REV = "edaa852ec7e145841d8ffdb056a99866b5f0a478"
FILES = {
    "model.bin": "69f74147e3334731bc3a76048724833325d2ec74642fb52620eda87352e3d4f1",
    "config.json": "a9306624f5ec14270a014b647e5c316b6e03a662c369758d1b90697a7b0655b9",
    "preprocessor_config.json": "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711",
    "tokenizer.json": "6d8cbd7cd0d8d5815e478dac67b85a26bbe77c1f5e0c6d76d1ce2abc0e5f21ca",
    "vocabulary.json": "c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1",
}


def check(text):
    if not re.fullmatch(
        r"I can wait (?:5|five) minutes[.,]? my van is blue[.!]?",
        text.strip(),
        re.IGNORECASE,
    ):
        raise ValueError("unverified courier facts")


def decode(data):
    import numpy as np

    with wave.open(io.BytesIO(data), "rb") as wav:
        if (
            len(data) > 256044
            or wav.getparams()[:3] != (1, 2, 8000)
            or not 800 <= wav.getnframes() <= 128000
        ):
            raise ValueError("expected bounded phone audio")
        raw = wav.readframes(wav.getnframes())
        if len(raw) != wav.getnframes() * 2:
            raise ValueError("truncated WAV")
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
    return np.interp(
        np.arange(2 * len(samples)) / 2, np.arange(len(samples)), samples
    ).astype(np.float32)


def probe(data):
    from faster_whisper import WhisperModel

    audio = decode(data)
    root = Path("/asr")
    if {p.name for p in root.iterdir()} != set(FILES):
        raise ValueError("unexpected files")
    for name, digest in FILES.items():
        p = root / name
        if p.is_symlink():
            raise ValueError("untrusted file")
        h = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        if h.hexdigest() != digest:
            raise ValueError("corrupt weights")
    model = WhisperModel(
        str(root), device="cuda", compute_type="float16", local_files_only=True
    )
    segments, _ = model.transcribe(audio, language="en", temperature=0, beam_size=3)
    check(" ".join(s.text.strip() for s in segments))
    print("verified synthetic courier facts")


if __name__ == "__main__":
    try:
        probe(sys.stdin.buffer.read(256045))
    except Exception as exc:  # noqa: BLE001 - never echo text or audio errors
        sys.exit("recognition failed: " + type(exc).__name__)
