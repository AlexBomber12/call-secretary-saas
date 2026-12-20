"""One-shot GPU probe. No web server or remote model resolution."""

import hashlib
import io
import json
import re
import statistics
import sys
import time
import wave
from importlib import import_module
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


def metrics(samples):
    if len(samples) != 6 or any(ms <= 0 or duration <= 0 for ms, duration in samples):
        raise ValueError("invalid measurements")
    warm = samples[1:]
    return {
        "first_ms": round(samples[0][0], 2),
        "warm_n": len(warm),
        "warm_audio_s": round(statistics.median(d for _, d in warm), 3),
        "warm_median_ms": round(statistics.median(ms for ms, _ in warm), 2),
        "warm_max_ms": round(max(ms for ms, _ in warm), 2),
        "warm_median_rtf": round(statistics.median(ms / 1000 / d for ms, d in warm), 4),
    }


def elapsed(start):
    return (time.perf_counter() - start) * 1000


def listen(model, audio, language="en"):
    segments, _ = model.transcribe(audio, language=language, temperature=0, beam_size=3)
    text = " ".join(s.text.strip() for s in segments)
    if not 1 <= len(text) <= 256 or not text.isprintable():
        raise ValueError("unusable speech")
    return text


def recognize(model, audio):
    try:
        check(listen(model, audio))
    except ValueError:
        return False
    return True


def loader_hint(exc):
    # Only import failures before handling any speech may emit a dependency name.
    library = re.search(r"\blib[\w.+-]{1,60}\.so(?:\.\d+)*\b", str(exc), re.ASCII)
    if library:
        return library.group()
    name = getattr(exc, "name", None)
    if isinstance(name, str) and re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.]{0,80}", name):
        return name
    return "unknown"


def backend():
    # The Spark wheel links to CUDA libraries bundled with the PyTorch runtime.
    # Load that runtime before the native CTranslate2 extension.
    for name in ("torch", "ctranslate2", "faster_whisper"):
        try:
            module = import_module(name)
        except (ImportError, OSError) as exc:
            print(
                f"ASR import={name} dependency={loader_hint(exc)}",
                file=sys.stderr,
                flush=True,
            )
            raise
    return module.WhisperModel


def probe(data, bench=False, dialogue=False, language="en"):
    started = time.perf_counter()
    WhisperModel = backend()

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
    loading = time.perf_counter()
    model = WhisperModel(
        str(root), device="cuda", compute_type="float16", local_files_only=True
    )
    load_ms = elapsed(loading)
    if dialogue:
        if sys.stdout.isatty():
            raise ValueError("expected private pipe")
        print(json.dumps({"heard": listen(model, audio, language)}))
        return
    if bench:
        samples = []
        correct = 0
        for _ in range(6):
            start = time.perf_counter()
            correct += recognize(model, audio)
            samples.append((elapsed(start), len(audio) / 16000))
        print(
            json.dumps(
                dict(
                    engine="large-v3",
                    lang="en",
                    setup_ms=round(1000 * (loading - started), 2),
                    load_ms=round(load_ms, 2),
                    facts_correct=correct,
                    **metrics(samples),
                )
            ),
            flush=True,
        )
        if correct != 6:
            raise ValueError("unexpected transcript")
        return
    if not recognize(model, audio):
        raise ValueError("unexpected transcript")
    print("verified synthetic courier facts")


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["bench"]:
            print(time.time_ns(), flush=True)
        probe(
            sys.stdin.buffer.read(256045),
            sys.argv[1:] == ["bench"],
            sys.argv[1:] == ["listen"]
            or sys.argv[1:]
            in [[f"listen-{lang}"] for lang in ("it", "ru", "es", "fr", "de")],
            sys.argv[1][7:]
            if len(sys.argv) == 2 and sys.argv[1].startswith("listen-")
            else "en",
        )
    except Exception as exc:  # noqa: BLE001 - never echo text or audio errors
        sys.exit("recognition failed: " + type(exc).__name__)
