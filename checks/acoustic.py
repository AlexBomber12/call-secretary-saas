"""Restricted VM fixture recognition, not general speech recognition."""

import math
import struct
import subprocess
from functools import lru_cache

from controlled import LINES


def decode(data):
    result = []
    for byte in data:
        raw = byte ^ 255
        magnitude = (((raw & 15) * 8 + 132) << ((raw >> 4) & 7)) - 132
        result.append(-magnitude if raw & 128 else magnitude)
    return result


def energy(pcm):
    # 10ms mean magnitude. Drop only external silence, retain pauses.
    bins = [sum(map(abs, pcm[i : i + 80])) / 80 for i in range(0, len(pcm), 80)]
    peak = max(bins, default=0)
    if peak < 250:
        return []
    nz = [i for i, x in enumerate(bins) if x > peak * 0.04]
    return bins[nz[0] : nz[-1] + 1]


def classify(pcm, templates):
    x = energy(pcm)
    if len(x) < 20:
        return None

    def score(y):
        if not y or abs(len(x) - len(y)) > 15:
            return 0
        norm = math.sqrt(sum(v * v for v in x) * sum(v * v for v in y))
        return max(
            sum(a * b for a, b in zip(x[max(0, k) :], y[max(0, -k) :], strict=False))
            / norm
            for k in range(-10, 11)
        )

    scores = sorted(((score(y), key) for key, y in templates.items()), reverse=True)
    if len(scores) < 2 or scores[0][0] < 0.88 or scores[0][0] - scores[1][0] < 0.06:
        return None
    return scores[0][1]


@lru_cache(maxsize=4)
def references(lang, remote, opening=False):
    result = {}
    lines = dict(LINES[lang])
    if opening:
        lines["opening"] = {
            "it": "Assistente IA, trascrivo.",
            "ru": "Я ИИ. Перевожу речь в текст.",
        }[lang]
    for key, text in lines.items():
        if (key in ("ask", "decline", "ack", "opening")) != remote:
            continue
        pcm = subprocess.check_output(
            [
                "espeak-ng",
                "--stdout",
                "-v",
                lang,
                "-s",
                "240" if remote else "225",
                text,
            ],
            timeout=5,
        )[44:]
        result[key] = energy(
            [
                struct.unpack_from("<h", pcm, 2 * (i * 22050 // 8000))[0]
                for i in range(len(pcm) * 4000 // 22050)
            ]
        )
    return result
