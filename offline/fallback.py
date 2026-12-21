"""Rebuild fixed synthetic failure notices with eSpeak NG 1.52.0, no call data."""

import io
import subprocess
import wave
from pathlib import Path

PHRASES = {
    "ask-en": "Are you still there?",
    "ask-it": "È ancora in linea?",
    "ask-ru": "Вы ещё на линии?",
    "bye-en": "Thank you. Goodbye.",
    "bye-it": "Grazie. Arrivederci.",
    "bye-ru": "Спасибо. До свидания.",
    "en": "Service unavailable. Please try again later.",
    "it": "Servizio non disponibile. Riprova più tardi.",
    "ru": "Сервис недоступен. Перезвоните позже.",
}


def convert(wav, language):
    with wave.open(io.BytesIO(wav)) as source:
        assert source.getnchannels() == 1 and source.getsampwidth() == 2
        rate = source.getframerate()
        samples = source.readframes(source.getnframes())
        pcm = b"".join(
            samples[j : j + 2]
            for j in (
                2 * (i * rate // 8000) for i in range(len(samples) * 4000 // rate)
            )
        )
    assert 16000 < len(pcm) < 64000 and any(pcm)
    path = Path("src/fallback") / (language + ".sln")
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(pcm)


if __name__ == "__main__":
    for language, text in PHRASES.items():
        convert(
            subprocess.check_output(
                ["espeak-ng", "-v", language.split("-")[-1], "-s", "160" if language.startswith("ask-") else "180", "--stdout", text]
            ),
            language,
        )
