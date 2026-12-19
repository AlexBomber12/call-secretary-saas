"""Run only selected pinned Python modules with no checkout mounts or network."""

import io, subprocess, sys, tarfile
from pathlib import Path

pin = "bdc88c7ce877efe0338f5172b04ca7ec548becf2"
assert len(sys.argv) == 2
repo = str(Path(sys.argv[1]).resolve())
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w") as archive:
    for name in "audio sip_audio storage config budget routing calls voice".split():
        path = f"call_secretary/{name}.py"
        data = subprocess.check_output(
            [
                "git",
                "-c",
                "safe.directory=" + repo,
                "-C",
                repo,
                "show",
                pin + ":src/" + path,
            ]
        )
        entry = tarfile.TarInfo(path)
        entry.size = len(data)
        archive.addfile(entry, io.BytesIO(data))
    for file in (
        "checks/paired.py",
        "checks/caller.py",
        "gateway/modules.conf",
        "gateway/pjsip.conf",
    ):
        archive.add(file, arcname=Path(file).name)
print("Pinned", pin, flush=True)
subprocess.run(
    [
        "docker",
        "--context",
        "default",
        "run",
        "-i",
        "--rm",
        "--hostname",
        "pbx.invalid",
        "--add-host",
        "pbx.invalid:192.0.2.10",
        "--network",
        "none",
        "--memory",
        "512m",
        "--pull",
        "never",
        "family-reference:offline",
        "sh",
        "-ec",
        "cd /tmp && tar xf - && cp *.conf /etc/asterisk && exec python3 -B paired.py",
    ],
    input=buf.getvalue(),
    check=True,
)
