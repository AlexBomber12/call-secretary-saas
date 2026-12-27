"""Build the closed first-call candidate on SERVER. Never start, register or arm."""

import hashlib
import json
import os
import re
import socket
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parents[1]
FOLDER = TREE.parent
sys.path.insert(0, str(HERE))
import telegram_release as tg
import upgrade_login as login

need = tg.need
TARGETS = {
    "api": "runtime",
    "voice": "runtime",
    "asterisk": "inboundpbx",
    "models": "inboundrelay",
}
LOCAL = ("inbound", "model-key", "model-limits")


def route(subject, did, caller, bot):
    need(re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,62}", subject), "Unknown owner")
    need(
        re.fullmatch(r"\+390[0-9]{5,10}", did),
        "Italian geographic number required with +39 and geographic zero",
    )
    need(
        re.fullmatch(r"\+[1-9][0-9]{6,14}", caller) and caller != did,
        "Expected a distinct calling number in international format",
    )
    need(re.fullmatch(r"[1-9][0-9]{4,15}", bot), "Expected Telegram release")
    return {
        "assignment": str(uuid.uuid4()),
        "ingress": "ehiweb-first",
        "did": did,
        "hold_micro_eur": 200000,
    }


def compose(p):
    cmd = tg.compose(p)["new"]
    roles = {
        r: {
            "image": f"cs-first-{r}:candidate",
            "build": {
                "context": str(TREE),
                "dockerfile": "deploy/server/Dockerfile",
                "target": target,
            },
        }
        for r, target in TARGETS.items()
    }
    files = {k: {"file": str(FOLDER / k)} for k in LOCAL}
    out = FOLDER / "candidate.json"
    out.write_text(json.dumps({"services": roles, "secrets": files}))
    return cmd + [
        "--profile",
        "telegram",
        "-f",
        HERE / "runtime/inbound.yaml",
        "-f",
        HERE / "runtime/services.yaml",
        "-f",
        out,
    ]


def validate(cfg):
    services = cfg["services"]
    need(
        set(services) == set(tg.UNCHANGED) | {"web", "api", "bot", "models"},
        "Unexpected project",
    )
    nets = {
        "voice": {"media"},
        "api": {"edge", "identity"},
        "asterisk": {"media", "carrier"},
    }
    secrets = {
        "voice": {"cs_voice", "control", "inbound"},
        "api": {
            "cs_api",
            "cs_checkpoint",
            "google-client",
            "site-proof",
            "vault-root",
            "google-A",
            "smtp-A",
            "inbound",
            *tg.KEYS,
        },
        "asterisk": {
            "cs_gateway",
            "registrar",
            "port",
            "username",
            "password",
            "inbound",
            "control",
        },
        "models": {"model-key", "model-limits"},
    }
    for r, target in TARGETS.items():
        s = services[r]
        need(
            s["image"] == f"cs-first-{r}:candidate"
            and s["build"]
            == {
                "context": str(TREE),
                "dockerfile": "deploy/server/Dockerfile",
                "target": target,
            },
            r + " build mismatch",
        )
        need(
            s["read_only"]
            and not s.get("privileged")
            and not s.get("ports")
            and "ALL" in s["cap_drop"],
            r + " boundary",
        )
        need({v["source"] for v in s["secrets"]} == secrets[r], r + " secrets")
        if r == "models":
            need(
                s.get("network_mode") == "bridge" and s["command"] == ["service"],
                "Model boundary",
            )
            need(
                {(v["source"], v["target"]) for v in s["volumes"]}
                == {
                    ("live_ipc", "/live"),
                    ("report_ipc", "/report"),
                    ("model_usage", "/state"),
                },
                "Unexpected model mounts",
            )
        else:
            need(
                not s.get("network_mode") and set(s["networks"]) == nets[r],
                r + " network",
            )
    for r, volume in (("api", "report_ipc"), ("voice", "live_ipc")):
        need(
            any(
                v["target"] == "/models" and v["source"] == volume and v["read_only"]
                for v in services[r]["volumes"]
            ),
            "Wrong model socket",
        )
    for r, s in services.items():
        if r != "models":
            need(
                not any(k["source"].startswith("model-") for k in s.get("secrets", [])),
                "Unexpected model access",
            )
    need(
        all(cfg["networks"][n]["internal"] for n in ("media", "identity", "edge")),
        "Private network changed",
    )
    need(
        all(cfg["secrets"][k]["file"] == str(FOLDER / k) for k in LOCAL),
        "Incorrect secret paths",
    )


def eligibility(subject, bot):
    identity = hashlib.sha256((subject + ":" + bot).encode()).hexdigest()
    return f"""select not exists(select from lines) and not exists(select from assignments)
        and not exists(select from calls) and not exists(select from slots)
        and not exists(select from outbound_tasks)
        and to_regclass('pilot_reports') is null and to_regclass('first_window') is null
        and not has_table_privilege('cs_voice','approved_outbound','select')
        and exists(select from accounts a join assistants s using(ws) join bindings b using(ws)
            where a.issuer='local:operator' and a.admin and not a.disabled and s.settings->>'enabled'='true'
            and encode(sha256(convert_to(a.sub||':'||b.pilot_bot::text,'UTF8')),'hex')='{identity}'
            and b.confirmed and b.revoked is null and b.tested_at is not null and b.full_text)
        and exists(select from pilot_route where not enabled and status='off' and revision=0)"""


def baseline(p):
    def docker(*args):
        return p.run(p.DOCKER + list(args), True)

    receipt = json.loads((tg.FOLDER / "recovery.json").read_text())
    need(p.preflight() == "0|f|off", "Not the initial closed operator")
    need(
        (tg.ROOT / "keys" / "registrar").read_text().strip().lower() == "sip.vivavox.it"
        and (tg.ROOT / "keys" / "port").read_text().strip() == "5060",
        "Wrong SIP profile",
    )
    # tested_at records an attempt only. The operator must confirm receipt separately.
    subject = (tg.ROOT / "operator").read_text().strip()
    bot = (tg.FOLDER / "telegram-id").read_text().strip()
    need(
        re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,62}", subject)
        and re.fullmatch(r"[1-9][0-9]{4,15}", bot),
        "Invalid owner or bot metadata",
    )
    need(
        p.sql(eligibility(subject, bot)) == "t",
        "Expected empty private pilot with the operator's confirmed Telegram binding and test attempt",
    )
    need(p.sql(tg.READY) == "t", "Missing Telegram credential")
    ids = {}
    for r in [*tg.UNCHANGED, "api", "web", "bot", "interest"]:
        name = (
            "cs-interest-interest-1" if r == "interest" else "cs-operator-" + r + "-1"
        )
        cid, image, running = docker(
            "inspect", "-f", "{{.Id}} {{.Image}} {{.State.Running}}", name
        ).split()
        need(running == "true", r + " offline")
        if r in ("api", "bot", "web"):
            need(image == receipt["new"][r], "Unexpected " + r + " release")
        else:
            need(cid == receipt["unchanged"][r], "Unexpected container " + r)
        ids[r] = cid
    procs = docker("top", "cs-operator-asterisk-1", "-eo", "pid,comm").splitlines()[1:]
    need([line.split()[-1] for line in procs] == ["python3"], "PBX must be off")
    return ids


def stage(p):
    """No compose up/run or writes to live database. Build while the site stays on."""
    cmd = compose(p)

    def model():
        validate(json.loads(p.run(cmd + ["config", "--format", "json"], True)))

    model()
    before = baseline(p)
    print("Verified idle Ehiweb gateway, Telegram and current site", flush=True)
    p.run(cmd + ["build", *TARGETS])
    model()
    need(before == baseline(p), "Services changed during build")
    result = {
        r: p.run(
            p.DOCKER + ["image", "inspect", "-f", "{{.Id}}", f"cs-first-{r}:candidate"],
            True,
        )
        for r in TARGETS
    }
    need(
        all(re.fullmatch(r"sha256:[0-9a-f]{64}", v) for v in result.values()),
        "Missing image",
    )
    with (FOLDER / "built.tmp").open("w") as f:
        json.dump({"images": result, "baseline": before}, f)
        f.flush()
        os.fsync(f.fileno())
    (FOLDER / "built.tmp").replace(FOLDER / "built.json")
    print(
        "STAGED first-call images. No migration, calls or registration. Website unchanged.",
        flush=True,
    )


def main():
    import fcntl

    need(
        sys.argv[1:] == ["stage"]
        and os.getuid() == 0
        and socket.gethostname().split(".")[0].lower() == "server",
        "Only stage on SERVER",
    )
    need(FOLDER == tg.ROOT / "first-v1" and TREE.name == "src", "Wrong directory")
    tg.FOLDER = tg.ROOT / "telegram-v1"
    os.umask(0o077)
    for d in (tg.ROOT, tg.FOLDER, FOLDER):
        need(
            not d.is_symlink()
            and d.stat().st_uid == 0
            and not d.stat().st_mode & 0o077,
            "Unsafe directory",
        )
    locks = [(tg.ROOT / n).open("a") for n in ("site.lock", "login.lock")]
    for lock in locks:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    need(not any((FOLDER / k).exists() for k in LOCAL), "Provisioned state exists")
    stage(login.previous())


if __name__ == "__main__":
    main()
