"""Synthetic only. Run as root inside a disposable Ubuntu mount namespace."""

import os
import pty
import select
import subprocess
import time
from pathlib import Path

if (
    os.geteuid()
    or os.path.samefile("/proc/self/ns/mnt", "/proc/1/ns/mnt")
    or not __debug__
):
    raise SystemExit("use unshare --mount --propagation private")
for directory in ("/var/lib/systemd", "/etc/credstore.encrypted"):
    if (
        subprocess.check_output(
            ["findmnt", "-no", "PROPAGATION", "-T", directory],
            text=True,
        ).strip()
        != "private"
    ):
        raise SystemExit("private mounts only")
    subprocess.run(
        ["mount", "-t", "tmpfs", "-o", "mode=0700", "tmpfs", directory], check=True
    )

target = Path("/etc/credstore.encrypted/cs-lab-openai")
script = Path("checks/spark_key.sh")
if not script.exists():
    raise SystemExit("missing tool")


def run(value):
    pid, fd = pty.fork()
    if not pid:
        os.execv("/bin/bash", ["bash", str(script)])
    output = b""
    sent = False
    try:
        until = time.monotonic() + 8
        while select.select([fd], [], [], max(0, until - time.monotonic()))[0]:
            try:
                chunk = os.read(fd, 4096)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
            if b"OpenAI lab key" in output and not sent:
                time.sleep(0.1)
                os.write(fd, value + b"\n")
                sent = True
    finally:
        os.close(fd)
    status = os.waitpid(pid, 0)[1]
    assert value not in output
    return status, b"KEY_STORED_OFFLINE" in output


fake = b"sk-proj-synthetic-only-for-local-testing-012345"
assert run(b"not-a-valid-key")[0] and not target.exists()
assert run(fake) == (0, True)
sealed = target.read_bytes()
assert fake not in sealed and target.stat().st_mode & 0o777 == 0o600
assert subprocess.check_output(["systemd-creds", "decrypt", str(target), "-"]) == fake
assert run(fake + b"2")[0] and target.read_bytes() == sealed
print("PASS isolated synthetic credentials")
