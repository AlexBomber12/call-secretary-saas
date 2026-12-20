"""Synthesize a single synthetic turn. Only WAV bytes go to stdout."""

import io
import json
import re
import sys
import time
import wave
from pathlib import Path

from asr import elapsed, metrics
from assets import VOICES, verify

LINES = {
    "en": "I can wait five minutes. My van is blue.",
    "it": "Posso aspettare cinque minuti. Il mio furgone è blu.",
    "ru": "Я могу подождать пять минут. У меня синий фургон.",
    "es": "Puedo esperar cinco minutos. Mi furgoneta es azul.",
    "fr": "Je peux attendre cinq minutes. Ma camionnette est bleue.",
    "de": "Ich kann fünf Minuten warten. Mein Lieferwagen ist blau.",
}


class InvalidTurn(ValueError):
    """Fixed rejection codes only. Do not include speech in errors."""


def request(data):
    if len(data) > 2048:
        raise ValueError("input too large")
    obj = json.loads(data.decode("utf8"))
    if not isinstance(obj, dict) or obj.keys() != {"lang", "text"}:
        raise ValueError("expected language and text")
    lang, text = obj["lang"], obj["text"]
    if not isinstance(lang, str) or lang not in VOICES:
        raise ValueError("unknown voice")
    if not isinstance(text, str) or not text:
        raise InvalidTurn("empty")
    if len(text) > 240:
        raise InvalidTurn("length")
    if re.search(r"\d{4}", text):
        raise InvalidTurn("digits")
    if not text.isprintable():
        raise InvalidTurn("control")
    if not any(c.isalpha() for c in text):
        raise InvalidTurn("no_letters")
    if any(not c.isalnum() and c not in " .,?!'’-¡¿" for c in text):
        raise InvalidTurn("character")
    return lang, text


def telephone(pcm, rate):
    import numpy as np

    if rate != 22050 or not rate // 5 <= len(pcm) <= 32 * rate:
        raise ValueError("invalid voice format or length")
    # Low-pass before conversion to the 8 kHz phone clock.
    src = np.frombuffer(pcm, dtype="<i2")
    kernel = np.sinc(np.arange(-48, 49) * 6800 / rate) * np.hamming(97)
    filtered = np.convolve(src, kernel / kernel.sum(), mode="same")
    times = np.arange(len(src) * 8000 // rate) * rate / 8000
    audio = np.interp(times, np.arange(len(src)), filtered)
    if np.max(np.abs(audio)) < 300:
        raise ValueError("silent audio")
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        w.writeframes(audio.clip(-32768, 32767).astype("<i2").tobytes())
    return out.getvalue()


def load_voice(lang):
    from piper_tts import PiperVoice

    root = Path("/voices")
    verify(root, lang)
    return PiperVoice.load(root / f"{lang}.onnx", use_cuda=False)


def render(lang, text):
    return synthesize(load_voice(lang), text)


def synthesize(voice, text):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        voice.synthesize_wav(text, w)
    buf.seek(0)
    with wave.open(buf, "rb") as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError("expected mono PCM16")
        return telephone(w.readframes(w.getnframes()), w.getframerate())


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["bench"]:
            print(time.time_ns(), flush=True)
            from piper_tts import PiperVoice

            for lang, text in LINES.items():
                started = time.perf_counter()
                verify(Path("/voices"), lang)
                loading = time.perf_counter()
                voice = PiperVoice.load(
                    Path("/voices") / f"{lang}.onnx", use_cuda=False
                )
                load_ms = elapsed(loading)
                samples = []
                for _ in range(6):
                    start = time.perf_counter()
                    data = synthesize(voice, text)
                    ms = elapsed(start)
                    with wave.open(io.BytesIO(data), "rb") as wav:
                        samples.append((ms, wav.getnframes() / 8000))
                del voice
                print(
                    json.dumps(
                        dict(
                            engine="piper",
                            lang=lang,
                            setup_ms=round(1000 * (loading - started), 2),
                            load_ms=round(load_ms, 2),
                            **metrics(samples),
                        )
                    ),
                    flush=True,
                )
        elif sys.argv[1:] == ["smoke"]:
            for lang, text in LINES.items():
                audio = render(lang, text)
                print(lang, len(audio), flush=True)
        elif sys.argv[1:] in (["speak"], ["seeded"]):
            if sys.argv[1:] == ["seeded"]:
                import onnxruntime

                onnxruntime.set_seed(19)
            sys.stdout.buffer.write(render(*request(sys.stdin.buffer.read(2049))))
        else:
            raise ValueError("invalid mode")
    except Exception as exc:  # noqa: BLE001 - never echo text or audio errors
        sys.exit("synthesis failed: " + type(exc).__name__)
