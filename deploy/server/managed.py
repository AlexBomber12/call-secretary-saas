"""Opt-in first named installation on an empty, already authenticated operator site."""

import json
import os
import re
import secrets
from pathlib import Path
from uuid import UUID

from routes import review
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "runtime"))
from inventory import distribute

READERS = {"models": "openai", "asterisk": "ehiweb.sip", "api": "catalog"}

HERE = Path(__file__).resolve().parent
FILES = {
    "verification": "verification",
    "catalog": "catalog",
    "openai": "openai",
    "ehiweb.sip": "sip",
    "named-gate": "cs_gateway",
}
ACCESS = {
    "api": {"verification", "catalog"},
    "asterisk": {"named-gate", "ehiweb.sip"},
    "models": {"openai"},
    "voice": {"verification"},
}


def need(ok):
    if not ok:
        raise RuntimeError("Managed route guard failed")


def enabled(root):
    return (root / "managed").exists()


def prepare(root):
    need(json.loads((root / "inbound").read_text()).get("carrier") == "ehiweb")
    for name in FILES:
        path = root / name
        if not path.exists():
            if name in ("verification", "named-gate"):
                data = secrets.token_hex(32)
            elif name == "catalog":
                data = json.dumps({"sip": {}, "live": [], "report": []})
            else:
                data = "{}"
            with path.open("x") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
        need(
            not path.is_symlink()
            and path.is_file()
            and path.stat().st_uid == os.getuid()
        )
        if name in ("verification", "named-gate"):
            need(re.fullmatch("[a-f0-9]{64}", path.read_text()))
        else:
            need(isinstance(json.loads(path.read_text()), dict))
        # Compose file secrets retain host ownership. The enclosing folder is root-only.
        path.chmod(0o400 if name == "openai" else 0o444)
    parents = root / "readers"
    parents.mkdir(mode=0o700, exist_ok=True)
    need(not parents.is_symlink() and parents.stat().st_mode & 0o077 == 0)
    for name in READERS.values():
        folder = parents / name
        folder.mkdir(exist_ok=True)
        need(not folder.is_symlink())
        folder.chmod(0o700 if name == "openai" else 0o711)
        distribute(root, name, json.loads((root / name).read_text()))
    with (root / "managed").open("x") as f:
        f.write("1")
        f.flush()
        os.fsync(f.fileno())


def validate(root, cfg):
    protected = [(root / k).resolve() for k in FILES] + [(root / "readers").resolve()]

    def safe(source):
        path = Path(source).resolve()
        return all(
            not (path.is_relative_to(p) or p.is_relative_to(path)) for p in protected
        )

    for name, item in cfg["secrets"].items():
        if name not in FILES:
            need(safe(item["file"]))
    for service, data in cfg["services"].items():
        for item in data.get("volumes", []):
            if item["type"] == "bind" and item["target"] != "/run/provider":
                need(safe(item["source"]))
        mounts = [
            m
            for m in data.get("volumes", [])
            if m["target"] == "/run/provider"
            or m["source"].startswith(str(root / "readers"))
        ]
        if service in READERS:
            expected = root / "readers" / READERS[service]
            need(
                len(mounts) == 1
                and mounts[0]["type"] == "bind"
                and mounts[0].get("read_only")
                and mounts[0]["source"] == str(expected)
                and mounts[0]["target"] == "/run/provider"
            )
            need(
                not expected.is_symlink()
                and not expected.parent.is_symlink()
                and expected.stat().st_uid == os.getuid()
                and expected.stat().st_mode & 0o777
                == (0o700 if service == "models" else 0o711)
                and (expected / "current").is_file()
                and not (expected / "current").is_symlink()
                and (expected / "current").stat().st_uid == os.getuid()
                and (expected / "current").stat().st_mode & 0o777
                == (0o400 if service == "models" else 0o444)
            )
        else:
            need(not mounts)
    for name, target in FILES.items():
        path = root / name
        need(cfg["secrets"][name]["file"] == str(path))
        need(
            path.is_file()
            and not path.is_symlink()
            and path.stat().st_uid == os.getuid()
        )
        need(path.stat().st_mode & 0o777 == (0o400 if name == "openai" else 0o444))
        for service, data in cfg["services"].items():
            mounts = [v for v in data.get("secrets", []) if v["source"] == name]
            need(len(mounts) == int(name in ACCESS.get(service, set())))
            if mounts:
                need(mounts[0]["target"] in (target, "/run/secrets/" + target))


def migration(root, pin, operator, workspace):
    """Only for psql stdin. COPY avoids a password literal in SQL or arguments."""
    need(pin["carrier"] == "ehiweb" and pin["ingress"] == "ehiweb")
    password = (root / "named-gate").read_text()
    need(re.fullmatch("[a-f0-9]{64}", password))
    row = {k: v for k, v in pin.items() if k != "continuous"}
    row["workspace"] = str(UUID(workspace))
    snapshot, digest = review([row])
    return (
        f"""begin;
\\set managed_install 1
create temp table installation_gate(login text primary key, secret text);
copy installation_gate from stdin;
gate_{UUID(pin["assignment"]).hex}\t{password}
\\.
\\set operator_id {UUID(operator)}
\\set approved {digest}
\\set assignments '{snapshot}'
"""
        + (HERE / "runtime/assigned.sql").read_text()
        + (HERE / "runtime/fleet.sql").read_text()
        + """
revoke update(revision) on carrier_routes from cs_api;
commit;
"""
    )


def off(pin, fresh=False):
    extra = (
        "and observed>clock_timestamp()-interval '10 seconds' and heartbeat>clock_timestamp()-interval '8 seconds'"
        if fresh
        else ""
    )
    return f"""select count(*)=1 and bool_and(pin='{UUID(pin["assignment"])}' and carrier='ehiweb'
    and not enabled and status='off' and applied=revision {extra}) from carrier_routes"""


def unlock(pin):
    return f"""begin;
lock table carrier_routes in access exclusive mode;
do $$ begin
 if not exists(select from carrier_routes c join incoming_ready i on c.recipient=i.id
      where c.pin='{UUID(pin["assignment"])}' and c.recipient=c.pin and c.revision=0 and not c.enabled
       and c.status='off' and c.applied=0 and c.heartbeat>clock_timestamp()-interval '8 seconds'
       and c.observed>clock_timestamp()-interval '10 seconds')
 then raise exception 'unready initial route'; end if;
end $$;
grant update(revision) on carrier_routes to cs_api;
commit;"""
