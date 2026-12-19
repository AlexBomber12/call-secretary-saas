"""Connected preparation only. Verify each component before packing."""

import concurrent.futures, hashlib, urllib.request
from pathlib import Path
import os

D = Path(os.environ["LAB_CACHE"])
D.mkdir(exist_ok=True, parents=True)


def get(line):
    digest, path = line.split()
    f = D / ("kernel" if path.endswith("vmlinuz-virt") else "v24" + Path(path).name)
    if not f.exists():
        with urllib.request.urlopen(
            "https://dl-cdn.alpinelinux.org/alpine/" + path, timeout=60
        ) as r:
            data = r.read()
    else:
        data = f.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(path)
    f.write_bytes(data)


paths = Path("offline/vm/packages.lock").read_text().splitlines()
with concurrent.futures.ThreadPoolExecutor(6) as pool:
    list(pool.map(get, paths))
(D / "list24").write_text("\n".join(row.split()[1] for row in paths[1:]))
if "--browser" in __import__("sys").argv:
    paths = Path("offline/vm/browser.lock").read_text().splitlines()
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        list(pool.map(get, paths))
    (D / "listweb").write_text("\n".join(row.split()[1] for row in paths))
