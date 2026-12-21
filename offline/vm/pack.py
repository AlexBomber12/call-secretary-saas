from pathlib import Path
import tarfile, os, io, gzip, sys

D = Path(os.environ["LAB_CACHE"])
i = 0


def entry(n, mode=0o100755, data=b""):
    global i
    i += 1
    if isinstance(data, str):
        data = data.encode()
    name = n.encode() + b"\0"
    f.write(
        b"070701"
        + b"".join(
            b"%08X" % j
            for j in (i, mode, 0, 0, 1, 1, len(data), 0, 0, 0, 0, len(name), 0)
        )
        + name
    )
    f.write(b"\0" * (-f.tell() % 4) + data)
    f.write(b"\0" * (-f.tell() % 4))


if __name__ == "__main__":
    with (D / ("base24-" + sys.argv[1])).open("wb") as f:
        for n in "proc dev sys tmp run data var etc usr bin sbin lib root home".split():
            entry(n, 0o40755)
        for path in (
            (D / ("listweb" if sys.argv[1] in ("browser", "full") else "list24"))
            .read_text()
            .splitlines()
        ):
            with tarfile.open(
                fileobj=io.BytesIO(
                    gzip.decompress((D / ("v24" + Path(path).name)).read_bytes())
                ),
                ignore_zeros=True,
            ) as tar:
                for m in tar:
                    n = m.name.rstrip("/")
                    if n.startswith(".") or "/share/doc" in n or "/share/man" in n:
                        continue
                    if m.isdir():
                        entry(n, 0o40755)
                    elif m.issym():
                        entry(n, 0o120777, m.linkname)
                    elif m.isfile() or m.islnk():
                        entry(n, 0o100000 | m.mode, tar.extractfile(m).read())
        entry("bin/sh", 0o120777, "busybox")
        entry(
            "etc/passwd",
            data="root:x:0:0:root:/root:/bin/sh\npostgres:x:70:70:postgres:/data:/bin/sh\nasterisk:x:71:71:asterisk:/tmp:/bin/sh\nnobody:x:65534:65534:nobody:/tmp:/bin/sh\n",
        )
        entry(
            "etc/group",
            data="root:x:0:\npostgres:x:70:\nasterisk:x:71:\nnobody:x:65534:\n",
        )
        entry(
            "etc/hosts",
            data="127.0.0.1 localhost postgres api voice asterisk peer web\n",
        )
with (D / ("app-" + sys.argv[1])).open("wb") as f:
    entry(
        "init",
        data=Path("offline/vm/init")
        .read_bytes()
        .replace(b"@MODE@", sys.argv[1].encode())
        .replace(b"\r", b""),
    )
    for n in ["api", "voice"]:
        p = D / "target/x86_64-unknown-linux-musl/debug" / n
        if p.exists():
            entry("bin/" + n, data=p.read_bytes())
    for folder in ["migrations", "checks", "gateway", "offline"]:
        entry(folder, 0o40755)
        for p in Path(folder).glob("*"):
            if p.is_file():
                entry(p.as_posix(), data=p.read_bytes().replace(b"\r\n", b"\n"))
    if sys.argv[1] == "faults":
        for notice in Path("src/fallback").glob("*-*.sln"):
            entry("checks/" + notice.name, data=notice.read_bytes())
    if sys.argv[1] in ("browser", "full"):
        root = Path("web/build")
        assert (root / "index.html").exists()
        entry("www", 0o40755)
        for p in sorted(root.rglob("*")):
            n = "www/" + p.relative_to(root).as_posix()
            if p.is_dir():
                entry(n, 0o40755)
            elif p.is_file():
                entry(n, data=p.read_bytes())
    entry("TRAILER!!!", 0)
import shutil

with (D / ("ram-" + sys.argv[1])).open("wb") as f:
    for n in ("base24", "app"):
        with (D / (n + "-" + sys.argv[1])).open("rb") as src:
            shutil.copyfileobj(src, f)
