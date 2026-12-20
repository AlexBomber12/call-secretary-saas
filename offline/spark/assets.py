"""Public preparation is separate from the networkless synthesis process."""

import hashlib
import json
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATALOG = json.loads((HERE / "voices.json").read_text())
VOICES = CATALOG["voices"]
ROOT = HERE / ".run" / "models"


def files(root, lang):
    item = VOICES[lang]
    for suffix, key in [("", "sha256"), (".json", "config")]:
        yield root / (lang + ".onnx" + suffix), item[key], item["path"] + suffix


def check(path, digest):
    if path.is_symlink():
        raise ValueError("untrusted asset")
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise ValueError("wrong asset digest")


def verify(root, lang):
    for path, digest, _ in files(root, lang):
        check(path, digest)


def prepare(lang):
    if lang == "asr":
        from asr import FILES, REV

        root = HERE / ".run" / "large-v3"
        base = f"https://huggingface.co/Systran/faster-whisper-large-v3/resolve/{REV}/"
        entries = ((root / name, digest, name) for name, digest in FILES.items())
    else:
        root = ROOT
        base = f"https://huggingface.co/rhasspy/piper-voices/resolve/{CATALOG['revision']}/"
        entries = files(root, lang)
    root.mkdir(parents=True, exist_ok=True)
    for path, digest, remote in entries:
        if not path.exists():
            url = base + remote
            with tempfile.TemporaryDirectory(dir=root) as temp:
                part = Path(temp) / "part"
                with (
                    urllib.request.urlopen(url, timeout=180) as src,
                    part.open("xb") as dest,
                ):
                    for _ in range(3000 if remote == "model.bin" else 100):
                        data = src.read(1024 * 1024)
                        if not data:
                            break
                        dest.write(data)
                    else:
                        raise ValueError("oversized download")
                check(part, digest)
                os.replace(part, path)
        check(path, digest)


if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor

    languages = sys.argv[1:] or list(VOICES)
    if not set(languages) <= VOICES.keys() | {"asr"}:
        raise SystemExit("unknown language")
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(prepare, dict.fromkeys(languages)))
