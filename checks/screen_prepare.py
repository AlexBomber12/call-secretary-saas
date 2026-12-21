"""Generate fixed, non-user-supplied stimuli before any credential is loaded."""

import io
import json
import sys
import wave
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import spark_screen as s


def prepare(root, media):
    for lang in ("it", "ru"):
        for key in s.LINES:
            msg = json.dumps(
                {"lang": lang, "text": s.line({"case": key, "lang": lang})},
                ensure_ascii=False,
            ).encode()
            data = media(b"seeded", msg)
            with wave.open(io.BytesIO(data)) as w:
                s.require(w.getparams()[:3] == (1, 2, 8000))
                pcm = w.readframes(w.getnframes())
                s.require(len(pcm) == w.getnframes() * 2 and max(pcm) > 0)
                s.channel(pcm, {"channel": "clean"})
            with (root / f"{lang}-{key}.wav").open("xb") as out:
                out.write(data)
            (root / f"{lang}-{key}.wav").chmod(0o644)


if __name__ == "__main__":
    sys.path.insert(0, "/opt/cs-lab")
    import control

    prepare(Path(__file__).resolve().parent, control.media)
