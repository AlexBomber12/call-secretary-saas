"""Stage immutable credentials outside PostgreSQL. Only the public catalog goes to API."""

import json
import os
import re
import sys
import tempfile
import fcntl
from pathlib import Path


def check(ok):
    if not ok:
        raise ValueError("invalid or conflicting inventory")


def handle(value):
    check(
        isinstance(value, str)
        and value != "default"
        and re.fullmatch("[a-z][a-z0-9-]{0,47}", value)
    )


def consumer(path):
    reader = Path("/run/provider")
    return reader / "current" if reader.is_dir() else path


def read(path):
    if not path.exists():
        return {}
    check(path.is_file() and not path.is_symlink())
    return json.loads(path.read_text())


def validate_sip(entry, ingress):
    check(set(entry) == {"ingress", "registrar", "port", "username", "password"})
    check(entry["ingress"] == ingress)
    host = entry["registrar"]
    check(
        isinstance(host, str)
        and len(host) <= 253
        and all(
            re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9-]{0,62}", s) for s in host.split(".")
        )
    )
    check(type(entry["port"]) is int and 1 <= entry["port"] <= 65535)
    check(
        re.fullmatch(r"[a-zA-Z0-9_.+-]{1,63}", entry["username"])
        and re.fullmatch(r"[a-zA-Z0-9_!@.+/-]{12,128}", entry["password"])
    )


def validate_ai(entry):
    check(
        set(entry) == {"key", "roles"}
        and isinstance(entry["roles"], list)
        and entry["roles"]
    )
    check(
        set(entry["roles"]) <= {"live", "report"}
        and len(set(entry["roles"])) == len(entry["roles"])
    )
    check(re.fullmatch(r"sk-[A-Za-z0-9_-]{16,512}", entry["key"]))


def select_sip(path, name, ingress):
    handle(name)
    entry = read(consumer(path)).get(name)
    check(entry)
    validate_sip(entry, ingress)
    return entry


def select_ai(path, name, role):
    handle(name)
    entry = read(consumer(path)).get(name)
    check(entry)
    validate_ai(entry)
    check(role in entry["roles"])
    return entry["key"]


def publish(path, data, mode=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as out:
        try:
            json.dump(data, out, sort_keys=True)
            out.flush()
            if path.exists():
                st = path.stat()
                os.fchown(out.fileno(), st.st_uid, st.st_gid)
                os.fchmod(out.fileno(), st.st_mode & 0o644)
            if mode is not None:
                os.fchmod(out.fileno(), mode)
            os.fsync(out.fileno())
            os.replace(out.name, path)
        finally:
            Path(out.name).unlink(missing_ok=True)


def distribute(root, name, values):
    reader = root / "readers" / name
    if not reader.exists():
        return
    check(
        reader.is_dir() and not reader.is_symlink() and not reader.parent.is_symlink()
    )
    publish(reader / "current", values, 0o400 if name == "openai" else 0o444)
    fd = os.open(reader, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def prepare(src, root, ingresses):
    check(
        set(src) == {"sip", "openai"} and all(isinstance(v, list) for v in src.values())
    )
    check(all(re.fullmatch("[a-z0-9_-]{1,48}", i) for i in ingresses))
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        catalog = read(root / "catalog") or {"sip": {}, "live": [], "report": []}
        identities = {}

        def own(ingress, entry):
            identity = (entry["registrar"].lower(), entry["port"], entry["username"])
            check(identities.setdefault(identity, ingress) == ingress)

        # Compare with previous generations, including accounts not in this import.
        for path in root.glob("*.sip"):
            for item in read(path).values():
                validate_sip(item, path.stem)
                own(path.stem, item)
        for path in root.glob("*.registrar"):
            own(
                path.stem,
                {
                    "registrar": path.read_text().strip(),
                    "port": int(path.with_suffix(".port").read_text()),
                    "username": path.with_suffix(".username").read_text().strip(),
                },
            )
        changes = {}
        for kind, entries in src.items():
            seen = set()
            for item in entries:
                entry = dict(item)
                name = entry.pop("id", None)
                handle(name)
                check(name not in seen)
                seen.add(name)
                if kind == "sip":
                    ingress = entry.get("ingress")
                    check(ingress in ingresses)
                    validate_sip(entry, ingress)
                    own(ingress, entry)
                    target = ingress + ".sip"
                    public = {k: entry[k] for k in ("ingress", "registrar", "port")}
                    check(catalog["sip"].setdefault(name, public) == public)
                else:
                    validate_ai(entry)
                    target = "openai"
                    for role in entry["roles"]:
                        if name not in catalog[role]:
                            catalog[role].append(name)
                if target not in changes:
                    changes[target] = read(root / target)
                check(changes[target].setdefault(name, entry) == entry)
        for target, values in changes.items():
            publish(root / target, values)
            distribute(root, target, values)
        publish(root / "catalog", catalog)
        distribute(root, "catalog", catalog)
        fd = os.open(root, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


if __name__ == "__main__":
    try:
        os.umask(0o077)
        folder = Path(sys.argv[1])
        check(
            folder.is_dir()
            and not folder.is_symlink()
            and folder.stat().st_mode & 0o077 == 0
        )
        prepare(json.load(sys.stdin), folder, set(sys.argv[2:]))
    except Exception:
        sys.exit("Inventory rejected. Check permissions, generation IDs and fields.")
