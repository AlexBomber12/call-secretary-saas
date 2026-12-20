"""Only fixed synthetic phrases through the isolated lab TTS and pinned local Whisper."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from controlled import LINES

SPARK = Path(__file__).resolve().parents[1] / "offline" / "spark"
REVISION = "536b0662742c02347bc0e980a01041f333bce120"
HASHES = {
    "config.json": "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828",
    "model.bin": "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
    "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
    "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
}


def local():
    root = Path(os.environ["VQ_WHISPER"])
    if {p.name for p in root.iterdir()} != set(HASHES):
        raise ValueError("unexpected files")
    for name, digest in HASHES.items():
        with (root / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError("weights")
    sys.path.insert(0, str(SPARK))
    import asr
    from faster_whisper import WhisperModel

    model = WhisperModel(
        str(root),
        device="cpu",
        compute_type="int8",
        cpu_threads=4,
        local_files_only=True,
    )
    if not model.model.is_multilingual:
        raise ValueError("multilingual recognition required")
    command = ["python3", "run.py", "seeded"]
    if sys.platform == "win32":
        command = [
            "wsl",
            "-d",
            "CSFamilyLab",
            "--exec",
            "env",
            "DOCKER_HOST=unix:///tmp/spark-test-daemon/docker.sock",
            *command,
        ]

    def voice(lang, line):
        if line not in LINES[lang].values():
            raise ValueError("unknown phrase")
        data = json.dumps({"lang": lang, "text": line}).encode()
        wav = subprocess.run(
            command,
            cwd=SPARK,
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=200,
            check=True,
        ).stdout
        return asr.listen(model, asr.decode(wav), lang)

    return voice
