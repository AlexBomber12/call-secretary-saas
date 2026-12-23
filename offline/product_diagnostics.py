"""Read-only, per-attempt synthetic evidence for the recovery viewer only."""

import os
import re
import stat
import subprocess
import tempfile
import tarfile

MAX_TEXT = 4 * 1024 * 1024
MAX_AUDIO = 120 * 96000 + 44
FILES = (
    "audio-review.json",
    "partial.wav",
    "phone.wav",
    "partial.jsonl",
    "events.jsonl",
    "summary.response.json",
    "owner.response.json",
    "peer.response.json",
    "native-closed.json",
    "floor_once.ack",
    *(f"native-{i}.{ext}" for i in range(1, 5) for ext in ("started", "json")),
    *(f"check-{i}.{ext}" for i in range(1, 7) for ext in ("decision", "json")),
    *(f"check_{gap}.ack" for gap in ("reply", "scope", "route", "use")),
)
SENSITIVE = re.compile(
    rb"(?i)authorization|bearer |\bsk-[a-z0-9_-]+|cookie|password|secret\b|api[_-]?key|credential|token[\x22\x27]?\s*[=:]|private key|://[^ /]+:[^ /]+@|[a-f0-9]{64}"
)


def scrub(data):
    return (
        b"\n".join(
            b"[redacted]" if SENSITIVE.search(line) else line
            for line in data.splitlines()
        )
        + b"\n"
    )


def write(view, name, data):
    with tempfile.NamedTemporaryFile(dir=view, delete=False) as out:
        out.write(data)
        os.fchown(out.fileno(), -1, view.stat().st_gid)
        os.fchmod(out.fileno(), 0o640)
    os.replace(out.name, view / name)


def export(root, view, i):
    fd = os.open(root / str(i), os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for name in FILES:
            limit = MAX_AUDIO if name.endswith(".wav") else MAX_TEXT
            try:
                raw = os.open(
                    name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd
                )
            except FileNotFoundError:
                continue
            except OSError:
                write(view, f"{i}-{name}.error", b"unreadable\n")
                continue
            with os.fdopen(raw, "rb") as f:
                meta = os.fstat(raw)
                if (
                    not stat.S_ISREG(meta.st_mode)
                    or meta.st_nlink != 1
                    or meta.st_size > limit
                ):
                    write(view, f"{i}-{name}.error", b"invalid type or size\n")
                    continue
                data = f.read(limit + 1)
                if len(data) <= limit:
                    write(
                        view,
                        f"{i}-{name}",
                        data if name.endswith(".wav") else scrub(data),
                    )
    finally:
        os.close(fd)


def capture(view, name, args, **opts):
    # Keep both the start (first error) and tail if the journal overflows.
    try:
        with tempfile.TemporaryFile() as output:
            result = subprocess.run(
                args,
                stdout=output,
                stderr=subprocess.STDOUT,
                timeout=12,
                check=False,
                **opts,
            )
            length = output.tell()
            output.seek(0)
            data = output.read(MAX_TEXT // 2)
            if length > MAX_TEXT:
                output.seek(-MAX_TEXT // 2, 2)
                data = data.rpartition(b"\n")[0] + b"\n[truncated]\n"
                output.readline(MAX_TEXT // 2)
            data += output.read(MAX_TEXT // 2)
            if result.returncode:
                data += f"\nlogger exit={result.returncode}\n".encode()
    except (OSError, subprocess.TimeoutExpired) as exc:
        data = type(exc).__name__.encode()
    write(view, name, scrub(data))


def journals(root, view, i):
    marker = root / f"{i}.started"
    if marker.is_file():
        stamp = marker.stat().st_mtime
        since = "@" + str(int(stamp))
        following = root / f"{i + 1}.started"
        end = (
            min(stamp + 900, following.stat().st_mtime)
            if following.exists()
            else stamp + 900
        )
        for unit, name in (
            ("cs-recovery-12", "controller"),
            (f"cs-product-v1-{i}", "worker"),
        ):
            capture(
                view,
                f"{i}-{name}.log",
                [
                    "journalctl",
                    "--no-pager",
                    "-o",
                    "short-iso-precise",
                    "--since",
                    since,
                    "--until",
                    "@" + str(int(end)),
                    "-u",
                    unit + ".service",
                    "-n",
                    "5000",
                ],
            )


def bundle(view):
    """Portable diagnostic report. Large WAVs remain available separately."""
    from product_access import REPORTS
    from product_broker import COUNT

    names = ["state", "setup.log"]
    types = (
        *REPORTS,
        *FILES,
        "compose.log",
        "controller.log",
        "worker.log",
        "acceptance.log",
    )
    names.extend(
        f"{i}-{key}" for i in range(COUNT) for key in types if not key.endswith(".wav")
    )
    with tempfile.NamedTemporaryFile(dir=view, delete=False) as out:
        with tarfile.open(fileobj=out, mode="w:gz", compresslevel=2) as archive:
            for name in names:
                path = view / name
                if (
                    path.is_file()
                    and not path.is_symlink()
                    and path.stat().st_size <= MAX_TEXT + 1024
                ):
                    archive.add(path, arcname=name, recursive=False)
        os.fchown(out.fileno(), -1, view.stat().st_gid)
        os.fchmod(out.fileno(), 0o640)
    os.replace(out.name, view / "diagnostics.tar.gz")
