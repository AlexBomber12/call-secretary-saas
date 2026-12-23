"""Private binary pipe for the Windows archive_quality example. Never print to a terminal."""

from pathlib import Path
import json
import sys
import wave

sys.path.insert(0, str(Path(__file__).resolve().parent))
from report_replay import BASE, SOURCES, request, require, result


def read(path):
    return json.loads(path.read_bytes()) if path.is_file() else None


def main():
    require(not sys.stdout.isatty())
    for name, rev in SOURCES.items():
        root = BASE / name
        require((root / "revision").read_text() == rev)
        for i in range(12):
            p = root / str(i)
            data = read(p / "summary.input.json")
            with wave.open(str(p / "partial.wav")) as audio:
                require(
                    audio.getparams()[:3] == (2, 2, 24000)
                    and audio.getnframes() % 480 == 0
                )
                meta = dict(
                    frames=audio.getnframes() // 480,
                    context=data,
                    request=request(data) if data else None,
                    before=read(p / "summary.response.json"),
                    after=result(BASE / "report-replay-v1", f"{name}-{i}", request(data)) if data else None,
                )
                sys.stdout.buffer.write(json.dumps(meta).encode() + b"\n")
                sys.stdout.buffer.write(audio.readframes(audio.getnframes()))


if __name__ == "__main__":
    main()
