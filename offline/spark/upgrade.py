"""One-time owner upgrade of the fixed f63204f installation, with atomic rollback."""

import ctypes
import fcntl
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = "f63204f694982d709162fc87dbdc509e29da7aee"
SOURCE = Path(__file__).resolve().parent
CHECKS = (
    "controlled.py",
    "brief.py",
    "recipient.py",
    "date_controls.py",
    "date_reader.py",
    "date_reports.json",
)


def exchange(first, second):
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    if rename(-100, os.fsencode(first), -100, os.fsencode(second), 2):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def prepare(active, stage):
    for name in ("models", "large-v3"):
        shutil.copytree(active / name, stage / name, copy_function=os.link)
    (stage / "empty").mkdir()
    for name in ("tts.id", "asr.id"):
        shutil.copyfile(active / name, stage / name)
    for name in (
        "control.py",
        "qualification.py",
        "gpu_idle.py",
        "scenes.py",
        "scenarios.py",
        "trials.py",
        "judge.py",
        "dialogue.py",
        "run.py",
        "asr.py",
        "lab.py",
        "assets.py",
        "voices.json",
    ):
        shutil.copyfile(SOURCE / name, stage / name)
    for name in CHECKS:
        shutil.copyfile(SOURCE.parents[1] / "checks" / name, stage / name)
    stage.chmod(0o755)
    validate(stage)


def validate(stage):
    # All imports and file checks run as the unprivileged service account.
    probe = """
import sys
from pathlib import Path
root=Path(sys.argv[1])
sys.path.insert(0,str(root))
import control, qualification, scenes, assets, asr, date_controls
if date_controls.run() or len(qualification.PINS)!=3:
    raise ValueError("fixture checks failed")
for lang in control.LANGS:
    assets.verify(root/"models",lang)
for name,digest in asr.FILES.items():
    assets.check(root/"large-v3"/name,digest)
"""
    subprocess.run(
        ["/usr/bin/python3", "-I", "-B", "-c", probe, str(stage)],
        check=True,
        cwd=stage,
        user="cs-lab",
        group="cs-lab",
        extra_groups=[],
        timeout=180,
    )
    for name, ref in [
        (
            "tts",
            "sha256:24550e5d0d24ef32e90651388c5a05adb9128aaddef3f09e02a7c51967a9a9e7",
        ),
        (
            "asr",
            "learnedmachine/whisperx-asr-service:0.4.4-spark@sha256:cc2e70ab903c53ffa36c6c341ce951ba4bc54be989a9b4511ecc91248dbf2606",
        ),
    ]:
        image = subprocess.check_output(
            [
                "/usr/bin/docker",
                "--config",
                str(stage / "empty"),
                "--host",
                "unix:///var/run/docker.sock",
                "image",
                "inspect",
                "--format",
                "{{.Id}}",
                ref,
            ],
            timeout=15,
            text=True,
        ).strip()
        if (
            not re.fullmatch("sha256:[a-f0-9]{64}", image)
            or image != (stage / (name + ".id")).read_text().strip()
        ):
            raise ValueError("unexpected lab image")


def switch(root, revision, rollback):
    active = root / "cs-lab"
    previous = root / "cs-lab.previous"
    if (
        active.is_symlink()
        or previous.is_symlink()
        or not re.fullmatch("[0-9a-f]{40}", revision)
        or revision == BASE
    ):
        raise ValueError("invalid installation")
    current = (active / "revision").read_text().strip()
    if rollback:
        if current != revision or (previous / "revision").read_text().strip() != BASE:
            raise ValueError("unexpected rollback pair")
        exchange(active, previous)
        return
    if current != BASE or previous.exists():
        raise ValueError("expected original controller and no previous directory")
    stage = Path(tempfile.mkdtemp(dir=root, prefix=".cs-lab-upgrade-"))
    try:
        (stage / "revision").write_text(revision + "\n")
        prepare(active, stage)
        stage.rename(previous)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    exchange(active, previous)


if __name__ == "__main__":
    if (
        os.getuid() != 0
        or len(sys.argv) != 3
        or sys.argv[1] not in ("apply", "rollback")
    ):
        sys.exit("owner only: apply or rollback and full lab revision required")
    os.umask(0o022)
    with Path("/run/cs-lab/lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        switch(Path("/opt"), sys.argv[2], sys.argv[1] == "rollback")
    print("active revision=" + Path("/opt/cs-lab/revision").read_text().strip())
