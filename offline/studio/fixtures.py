"""One-time trusted preparation on Spark, before the studio is available."""

import json
import sys
from pathlib import Path

sys.path.insert(0, "/opt/cs-lab")
import control

for language, lines in {
    "ru": (
        "Я курьер. Подожду три минуты, потом отвезу в пункт выдачи.",
        "Здравствуйте. Я голосовой помощник. Я перевожу речь в текст. Что передать?",
    ),
    "it": (
        "Sono il corriere. Aspetto tre minuti, poi vado al punto di ritiro.",
        "Buongiorno, sono un assistente virtuale. Trascrivo la chiamata. Che messaggio posso lasciare?",
    ),
}.items():
    for side, line in enumerate(lines):
        audio = control.media(
            b"seeded",
            json.dumps({"lang": language, "text": line}, ensure_ascii=False).encode(),
        )
        stem = Path(f"{language}-{side}")
        stem.with_suffix(".wav").write_bytes(audio)
        stem.with_suffix(".txt").write_text(line)
