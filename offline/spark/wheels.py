"""Download the hash-locked Linux runtime wheels without installing host packages."""

import json
import platform
import tempfile
import urllib.request
from pathlib import Path

from assets import HERE, check


def select(release, allowed, arch):
    matches = []
    for entry in release["urls"]:
        name = entry["filename"]
        digest = entry["digests"]["sha256"]
        if (
            digest in allowed
            and name.endswith(("-any.whl", f"_{arch}.whl"))
            and Path(name).name == name
            and entry["url"].startswith("https://files.pythonhosted.org/")
        ):
            matches.append((name, digest, entry["url"]))
    if len(matches) != 1:
        raise ValueError("expected exactly one locked wheel")
    return matches[0]


def fetch(arch):
    if arch not in ("aarch64", "x86_64"):
        raise ValueError("unsupported platform")
    root = HERE / ".run" / "wheels"
    root.mkdir(exist_ok=True, parents=True)
    for line in (HERE / "requirements.txt").read_text().splitlines():
        package, *tokens = line.split()
        name, version = package.split("==")
        allowed = {token.removeprefix("--hash=sha256:") for token in tokens}
        with urllib.request.urlopen(
            f"https://pypi.org/pypi/{name}/{version}/json", timeout=60
        ) as response:
            filename, digest, url = select(json.load(response), allowed, arch)
        path = root / filename
        if not path.exists():
            with tempfile.TemporaryDirectory(dir=root) as temp:
                part = Path(temp) / "part"
                with urllib.request.urlopen(url, timeout=120) as src:
                    payload = src.read(50 * 1024 * 1024)
                part.write_bytes(payload)
                check(part, digest)
                part.rename(path)
        check(path, digest)


if __name__ == "__main__":
    fetch(platform.machine())
