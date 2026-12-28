"""Compile pre-provisioned, dedicated routes. No file or provider access in plan()."""

import hashlib
import json
import re
from uuid import UUID


def plan(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("empty route plan")
    distinct = {k: set() for k in ("assignment", "workspace", "ingress", "did")}
    result = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            *distinct,
            "carrier",
            "hold_micro_eur",
        }:
            raise ValueError("unexpected route fields")
        rate = row["hold_micro_eur"]
        if not (
            all(isinstance(row[k], str) for k in (*distinct, "carrier"))
            and type(rate) is int
            and 1 <= rate <= 200000
            and re.fullmatch(r"[a-z0-9_-]{1,48}", row["ingress"])
            and re.fullmatch(r"[a-z][a-z0-9-]{0,47}", row["carrier"])
            and re.fullmatch(r"\+390[0-9]{5,10}", row["did"])
        ):
            raise ValueError("invalid provisioned route")
        for field in ("assignment", "workspace"):
            value = UUID(row[field])
            if not value.int or str(value) != row[field]:
                raise ValueError("invalid pin")
        for field, used in distinct.items():
            if row[field] in used:
                raise ValueError("ambiguous " + field)
            used.add(row[field])
        result.append(
            dict({k: v for k, v in row.items() if k != "workspace"}, continuous=True)
        )
    return result


def review(rows):
    """Private preview. Keep the workspace mapping out of service manifests."""
    plan(rows)
    snapshot = json.dumps(rows, sort_keys=True, separators=(",", ":"))
    return snapshot, hashlib.sha256(snapshot.encode()).hexdigest()


def expand(base, rows, keys, managed=False):
    """Expand a validated, closed inbound Compose model. No network or file I/O."""
    from copy import deepcopy

    pins = plan(rows)
    spec = deepcopy(base)
    services = spec["services"]
    gateway, voice = (services.pop(k) for k in ("asterisk", "voice"))
    if not spec["networks"]["carrier"].get("internal") or not spec["networks"][
        "media"
    ].get("internal"):
        raise ValueError("isolated networks required")
    project = spec["name"]
    pg = services["postgres"]["secrets"]
    secrets = spec["secrets"]

    def mount(key, target):
        secrets[key] = {"name": project + "_" + key, "file": str(keys / key)}
        return {"source": key, "target": "/run/secrets/" + target}

    services["api"]["secrets"].append(mount("verification", "verification"))

    def reader(service, name):
        service.setdefault("volumes", []).append(
            {
                "type": "bind",
                "source": str(keys / "readers" / name),
                "target": "/run/provider",
                "read_only": True,
                "bind": {"create_host_path": False},
            }
        )

    if managed:
        reader(services["api"], "catalog")
        services["api"]["secrets"].append(mount("catalog", "catalog"))
        if "models" in services:
            reader(services["models"], "openai")
            services["models"]["secrets"].append(mount("openai", "openai"))
    for index, pin in enumerate(pins):
        suffix = "" if not index else str(index + 1)
        net = "media" + suffix
        sip = "carrier" + suffix
        vol = "ownership" + suffix
        if suffix:
            for name in (net, sip):
                spec["networks"][name] = {
                    "internal": True,
                    "name": project + "_" + name,
                }
            spec["volumes"][vol] = {"name": project + "_" + vol}
        gate, engine = deepcopy(gateway), deepcopy(voice)
        gate["networks"] = {net: None, sip: None}
        engine["networks"] = {net: {"aliases": ["voice"]}}
        for item in gate["volumes"]:
            if item["source"] == "ownership":
                item["source"] = vol
        login = "gate_" + UUID(pin["assignment"]).hex
        pg.append(mount(login, login))
        for service in (gate, engine):
            for item in service["secrets"]:
                name = item["source"]
                if name != "cs_voice":
                    key = login if name == "cs_gateway" else pin["ingress"] + "." + name
                    item.update(mount(key, name))
        engine["secrets"].append(mount("verification", "verification"))
        if managed:
            reader(gate, pin["ingress"] + ".sip")
            gate["secrets"].append(mount(pin["ingress"] + ".sip", "sip"))
        services["asterisk" + suffix] = gate
        services["voice" + suffix] = engine
    return spec
