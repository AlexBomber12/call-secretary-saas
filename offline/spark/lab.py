"""Synthesize a single synthetic turn. Only WAV bytes go to stdout."""

import io
import json
import re
import sys
import wave
from pathlib import Path

from assets import VOICES, verify

LINES = {
    "en": "I can wait five minutes. My van is blue.",
    "it": "Posso aspettare cinque minuti. Il mio furgone è blu.",
    "ru": "Я могу подождать пять минут. У меня синий фургон.",
    "es": "Puedo esperar cinco minutos. Mi furgoneta es azul.",
    "fr": "Je peux attendre cinq minutes. Ma camionnette est bleue.",
    "de": "Ich kann fünf Minuten warten. Mein Lieferwagen ist blau.",
}


def request(data):
    if len(data) > 2048:
        raise ValueError("input too large")
    obj = json.loads(data.decode("utf8"))
    if not isinstance(obj, dict) or obj.keys() != {"lang", "text"}:
        raise ValueError("expected language and text")
    lang, text = obj["lang"], obj["text"]
    if not isinstance(lang, str) or lang not in VOICES:
        raise ValueError("unknown voice")
    if (
        not isinstance(text, str)
        or not 1 <= len(text) <= 240
        or not any(c.isalpha() for c in text)
        or any(not c.isalnum() and c not in " .,?!'’-¡¿" for c in text)
        or re.search(r"\d{4}", text)
    ):
        raise ValueError("invalid turn")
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


def render(lang, text):
    from piper_tts import PiperVoice

    root = Path("/voices")
    verify(root, lang)
    voice = PiperVoice.load(root / f"{lang}.onnx", use_cuda=False)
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
        if sys.argv[1:] == ["smoke"]:
            for lang, text in LINES.items():
                audio = render(lang, text)
                print(lang, len(audio), flush=True)
        elif sys.argv[1:] == ["speak"]:
            sys.stdout.buffer.write(render(*request(sys.stdin.buffer.read(2049))))
        else:
            raise ValueError("invalid mode")
    except Exception as exc:  # noqa: BLE001 - never echo text or audio errors
        sys.exit("synthesis failed: " + type(exc).__name__)
