"""Release the dedicated incoming service. Only a separate admin action enables calls."""

import getpass
import hashlib
import http.client
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import uuid
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parents[1]
FOLDER = TREE.parent
sys.path.insert(0, str(HERE))
import telegram_release as tg
import upgrade_login as login
import managed

need = tg.need
TARGETS = {
    "api": "runtime",
    "voice": "runtime",
    "asterisk": "inboundpbx",
    "models": "inboundrelay",
    "web": "siteweb",
}
LOCAL = ("inbound", "model-key", "model-limits")


def route(subject, did, bot):
    need(re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,62}", subject), "Unknown owner")
    need(
        re.fullmatch(r"\+390[0-9]{5,10}", did),
        "Italian geographic number required with +39 and geographic zero",
    )
    need(re.fullmatch(r"[1-9][0-9]{4,15}", bot), "Expected Telegram release")
    return {
        "assignment": str(uuid.uuid4()),
        "ingress": "ehiweb",
        "continuous": True,
        "did": did,
        "hold_micro_eur": 200000,
    }


def compose(p):
    cmd = tg.compose(p)["new"]
    roles = {
        r: {
            "restart": "unless-stopped",
            "image": f"cs-incoming-{r}:candidate",
            "build": {
                "context": str(TREE),
                "dockerfile": "deploy/server/Dockerfile",
                "target": target,
            },
        }
        for r, target in TARGETS.items()
    }
    roles["web"]["volumes"] = [str(FOLDER / "proxy.cfg") + ":/etc/nginx/nginx.conf:ro"]
    for service in ("postgres", "witness"):
        roles[service] = {"restart": "unless-stopped"}
    files = {k: {"file": str(FOLDER / k)} for k in LOCAL}
    if managed.enabled(FOLDER):
        for name, reader in managed.READERS.items():
            roles[name]["volumes"] = [
                str(FOLDER / "readers" / reader) + ":/run/provider:ro"
            ]
        files.update({k: {"file": str(FOLDER / k)} for k in managed.FILES})
    out = FOLDER / "candidate.json"
    out.write_text(json.dumps({"services": roles, "secrets": files}))
    return cmd + [
        "-f",
        HERE / "runtime/inbound.yaml",
        "-f",
        HERE / "runtime/services.yaml",
        "-f",
        out,
        *(["-f", HERE / "runtime/managed.yaml"] if managed.enabled(FOLDER) else []),
    ]


def validate(cfg):
    services = cfg["services"]
    need(
        set(services) == set(tg.UNCHANGED) | {"web", "api", "bot", "models"},
        "Unexpected project",
    )
    bot = services["bot"]
    mounts = bot.get("volumes", [])
    need(
        bot.get("image") == "cs-operator-bot:tg1-new"
        and bot.get("network_mode") == "bridge"
        and bot.get("read_only") is True
        and bot.get("cap_drop") == ["ALL"]
        and bot.get("security_opt") == ["no-new-privileges:true"]
        and not any(bot.get(k) for k in ("privileged", "cap_add", "ports", "secrets"))
        and len(mounts) == 1
        and mounts[0].get("type") == "volume"
        and mounts[0].get("source") == "telegram_ipc"
        and mounts[0].get("target") == "/bot"
        and not mounts[0].get("read_only"),
        "Telegram boundary",
    )
    nets = {
        "web": {"edge", "site_origin"},
        "voice": {"media"},
        "api": {"edge", "identity"},
        "asterisk": {"media", "carrier"},
    }
    secrets = {
        "web": {"cert", "tls"},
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
    if managed.enabled(FOLDER):
        managed.validate(FOLDER, cfg)
        secrets["asterisk"].remove("cs_gateway")
        for role, extra in managed.ACCESS.items():
            secrets[role].update(extra)
    for r, target in TARGETS.items():
        s = services[r]
        need(
            s["image"] == f"cs-incoming-{r}:candidate"
            and s["build"]
            == {
                "context": str(TREE),
                "dockerfile": "deploy/server/Dockerfile",
                "target": target,
            },
            r + " build mismatch",
        )
        need(
            s["restart"] == "unless-stopped"
            and s["read_only"]
            and not s.get("privileged")
            and not s.get("ports")
            and "ALL" in s["cap_drop"],
            r + " boundary",
        )
        need({v["source"] for v in s.get("secrets", [])} == secrets[r], r + " secrets")
        if r == "models":
            need(
                s.get("network_mode") == "bridge" and s["command"] == ["service"],
                "Model boundary",
            )
            need(
                {(v["source"], v["target"]) for v in s["volumes"]}
                == (
                    {
                        ("live_ipc", "/live"),
                        ("report_ipc", "/report"),
                        ("model_usage", "/state"),
                    }
                    | (
                        {(str(FOLDER / "readers/openai"), "/run/provider")}
                        if managed.enabled(FOLDER)
                        else set()
                    )
                ),
                "Unexpected model mounts",
            )
        else:
            need(
                not s.get("network_mode") and set(s["networks"]) == nets[r],
                r + " network",
            )
    web = services["web"]
    need(
        {v["target"] for v in web["volumes"]} == {"/ipc", "/etc/nginx/nginx.conf"}
        and all(v["read_only"] for v in web["volumes"])
        and any(
            v["target"] == "/etc/nginx/nginx.conf"
            and v["source"] == str(FOLDER / "proxy.cfg")
            for v in web["volumes"]
        ),
        "Wrong proxy",
    )
    need(
        all(
            services[r]["restart"] == "unless-stopped"
            for r in ("postgres", "witness", "bot")
        ),
        "Missing restart policy",
    )
    need(
        services["api"]["environment"]
        == {"MODE": "site", "ORIGIN": "https://hellofor.me"}
        and services["api"]["command"] == ["/bin/api"]
        and services["voice"]["command"] == ["/bin/voice"],
        "Runtime mismatch",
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
        and to_regclass('first_window') is null
        and not has_table_privilege('cs_voice','approved_outbound','select')
        and exists(select from accounts a join assistants s using(ws) join bindings b using(ws)
            where a.issuer='local:operator' and a.admin and not a.disabled and s.settings->>'enabled'='true'
            and encode(sha256(convert_to(a.sub||':'||b.pilot_bot::text,'UTF8')),'hex')='{identity}'
            and b.confirmed and b.revoked is null and b.tested_at is not null)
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
            p.DOCKER
            + ["image", "inspect", "-f", "{{.Id}}", f"cs-incoming-{r}:candidate"],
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
        "STAGED. Website unchanged.",
        flush=True,
    )


def proxy(config):
    prefix = "location = /api/v1/admin/pilot {\n            limit_except GET "
    need(
        config.count(prefix + "{ deny all; }") == 1
        and config.count("location = /api/v1/admin/pilot") == 1
        and "server_name hellofor.me;" in config
        and "if ($request_uri" in config,
        "Unknown admin proxy",
    )
    return config.replace(prefix, prefix + "POST ")


def metadata():
    return (
        (tg.ROOT / "operator").read_text().strip(),
        (tg.FOLDER / "telegram-id").read_text().strip(),
    )


def admin_probe(p, expected):
    # A missing CSRF header returns 403 both through a closed proxy and the API.
    # Valid origin + header, no cookie, must instead reach the session check.
    ip = p.run(
        p.DOCKER
        + [
            "inspect",
            "-f",
            '{{(index .NetworkSettings.Networks "cs-operator_site_origin").IPAddress}}',
            "cs-operator-web-1",
        ],
        True,
    )
    ctx = ssl.create_default_context(cafile=str(p.DIR / "cert"))
    with (
        socket.create_connection((ip, 443), timeout=5) as tcp,
        ctx.wrap_socket(tcp, server_hostname=p.HOST) as tls,
    ):
        tls.sendall(
            (
                f"POST /api/v1/admin/pilot HTTP/1.1\r\nHost: {p.HOST}\r\nOrigin: https://{p.HOST}\r\n"
                "X-CSRF: 1\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"
            ).encode()
        )
        result = http.client.HTTPResponse(tls)
        result.begin()
        need(result.status == expected, "Admin command path check failed")


def prepare(p, named=False):
    warnings.simplefilter("error", getpass.GetPassWarning)
    need(sys.stdin.isatty(), "Run in an SSH terminal")
    compose(p)
    baseline(p)
    source = tg.ROOT / "hello-discovery-v1/discovery.cfg"
    mounts = json.loads(
        p.run(
            p.DOCKER + ["inspect", "-f", "{{json .Mounts}}", "cs-operator-web-1"], True
        )
    )
    need(
        any(
            m["Destination"] == "/etc/nginx/nginx.conf"
            and not m["RW"]
            and m["Source"] == str(source)
            for m in mounts
        ),
        "Unexpected current proxy",
    )
    web = proxy(source.read_text())
    user, bot = metadata()
    target = FOLDER / "inbound"
    if target.exists():
        pin = read_pin()
    else:
        did = getpass.getpass(
            "Ehiweb DID including +39 and geographic zero (hidden): "
        ).strip()
        need(did == getpass.getpass("Repeat DID (hidden): ").strip(), "Number mismatch")
        pin = route(user, did, bot)
        if named:
            pin["carrier"] = "ehiweb"
    need(named == ("carrier" in pin), "Preparation profile changed")
    current = FOLDER / "model-key"
    prior = tg.ROOT / "keys/model-key"
    if current.exists():
        key = read_key(current)
    elif prior.exists():
        key = read_key(prior)
        print("Using existing operator model key")
    else:
        key = getpass.getpass("OpenAI project key (hidden): ").strip()
    need(re.fullmatch(r"sk-[A-Za-z0-9_-]{16,512}", key), "Invalid project key")
    for path, data, mode in [
        (current, key, 0o400),
        (target, json.dumps(pin), 0o444),
        (FOLDER / "model-limits", "provider", 0o400),
        (FOLDER / "proxy.cfg", web, 0o444),
    ]:
        if path.exists():
            need(
                not path.is_symlink() and path.read_text() == data,
                "Unexpected prior files",
            )
            continue
        with path.open("x") as f:
            f.write(data)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
    if named and not managed.enabled(FOLDER):
        managed.prepare(FOLDER)
    print("Line and key saved on SERVER. No model request. Registration off.")


def read_key(path):
    need(
        path.is_file()
        and not path.is_symlink()
        and path.stat().st_uid == 0
        and not path.stat().st_mode & 0o077
        and path.stat().st_size <= 520,
        "Check private key file",
    )
    return path.read_text().strip()


def read_pin():
    pin = json.loads((FOLDER / "inbound").read_text())
    owner, bot = metadata()
    expected = route(owner, pin["did"], bot)
    expected["assignment"] = str(uuid.UUID(pin["assignment"]))
    if managed.enabled(FOLDER):
        expected["carrier"] = "ehiweb"
    need(pin == expected, "Invalid stored route")
    return pin


def db(p, sql):
    # No private values in ps, stderr, compose logs or the service journal.
    result = subprocess.run(
        p.DOCKER
        + [
            "exec",
            "-i",
            "-u",
            "postgres",
            "cs-operator-postgres-1",
            "psql",
            "-XqAt",
            "-v",
            "ON_ERROR_STOP=1",
            "-d",
            "family",
        ],
        text=True,
        env=p.ENV,
        capture_output=True,
        check=False,
        timeout=40,
        input=sql,
    )
    need(result.returncode == 0, "Incoming migration failed")
    return result.stdout.strip()


def freeze(run, check_off):
    run(["stop", "web", "api"])
    try:
        check_off()
    except BaseException:
        run(["start", "api", "web"])
        raise


def transaction(step):
    step("guard")
    try:
        for name in ("stop", "migrate", "replace", "verify", "assign"):
            step(name)
    except BaseException:
        step("restore")
        step("verify-old")
        print("RESTORED previous release. Kept records and disabled route.", flush=True)
        raise


def deploy(p, rollback=False):
    import interest_release

    receipt = FOLDER / "recovery.json"
    old = tg.compose(p)["new"] + ["-f", FOLDER / "rollback.json"]
    new = compose(p)
    roles = [r for r in TARGETS if r != "models"]

    def docker(*args):
        return p.run(p.DOCKER + list(args), True)

    def inspect(role, prop):
        name = (
            "cs-interest-interest-1"
            if role == "interest"
            else "cs-operator-" + role + "-1"
        )
        return docker("inspect", "-f", "{{." + prop + "}}", name)

    def unchanged():
        return {
            r: inspect(r, "Id")
            for r in [*tg.UNCHANGED, "bot", "interest"]
            if r not in roles
        }

    def policy(r):
        return inspect(r, "HostConfig.RestartPolicy.Name")

    named = managed.enabled(FOLDER)
    pin = read_pin() if named else None

    def check_off():
        if (
            named
            and p.sql("select to_regclass('public.carrier_routes') is not null") == "t"
        ):
            need(
                p.sql(managed.off(pin)) == "t",
                "Disable the named route and wait for drain",
            )
        need(
            p.sql(
                (
                    "select "
                    if named
                    else "select to_regclass('public.carrier_routes') is null and "
                )
                + "count(*)=1 and bool_and(not enabled and status='off' and revision=applied) and not exists(select from slots where state<>'closed') and not exists(select from jobs where state in ('pending','running')) from pilot_route"
            )
            == "t",
            "Disable incoming in the admin panel and wait for drain",
        )

    def verify(version):
        for attempt in range(12):
            try:
                if named and version == "new":
                    need(p.sql(managed.off(pin, True)) == "t", "Gateway is not ready")
                    need(
                        p.sql(
                            "select count(*)=1 from accounts where admin and not disabled and issuer='local:operator' and sub='"
                            + metadata()[0]
                            + "'"
                        )
                        == "t",
                        "Owner changed",
                    )
                    check_off()
                else:
                    p.preflight()
                admin_probe(p, 401 if version == "new" else 403)
                login.verify(p)
                interest_release.probe(p)
                need(p.sql(tg.READY) == "t", "Telegram is unavailable")
                for role, image in saved[version].items():
                    need(
                        inspect(role, "Image") == image
                        and inspect(role, "State.Status") == "running",
                        role + " unavailable",
                    )
                if version == "new":
                    need(
                        all(
                            policy(r) == "unless-stopped"
                            for r in [*TARGETS, *saved["restart"]]
                        ),
                        "Restart policy",
                    )
                    docker(
                        "exec",
                        "cs-operator-models-1",
                        "test",
                        "-S",
                        "/report/report.sock",
                    )
                    docker("exec", "cs-operator-bot-1", "test", "-S", "/bot/bot.sock")
                    # The stock gateway does not mount this credential. Check
                    # access as the new non-root AGI user before assigning a line.
                    docker(
                        "exec",
                        "cs-operator-asterisk-1",
                        "test",
                        "-r",
                        "/run/secrets/control",
                    )
                break
            except (OSError, RuntimeError, subprocess.CalledProcessError):
                if attempt == 11:
                    raise
                time.sleep(2)
        need(unchanged() == saved["unchanged"], "Unrelated containers changed")
        procs = docker("top", "cs-operator-asterisk-1", "-eo", "pid,comm").splitlines()[
            1:
        ]
        need(
            [line.split()[-1] for line in procs] == ["python3"], "Gateway must stay off"
        )

    def action(name):
        print(name, flush=True)
        if name == "guard":
            need(baseline(p) == built["baseline"], "Live release changed")
            check_off()
            validate(json.loads(p.run(new + ["config", "--format", "json"], True)))
        elif name == "stop":
            p.run(old + ["stop", "api", "voice", "asterisk"])
        elif name == "migrate":
            db(p, (HERE.parents[1] / "migrations/029_arrival.sql").read_text())
            db(p, (TREE / "migrations/030_supplier_usage.sql").read_text())
            for sql in ("inbound.sql", "continuous.sql"):
                db(p, (HERE / "runtime" / sql).read_text())
            if named:
                owner, bot = metadata()
                need(
                    p.sql(eligibility(owner, bot)) == "t", "Initial eligibility changed"
                )
                ids = p.sql(
                    f"select id,ws from accounts where issuer='local:operator' and admin and not disabled and sub='{owner}'"
                ).split("|")
                need(len(ids) == 2, "Missing initial owner")
                db(p, managed.migration(FOLDER, pin, *ids))
        elif name == "replace":
            for r in saved["restart"]:
                docker("update", "--restart", "unless-stopped", saved["unchanged"][r])
            for role in TARGETS:
                need(
                    docker(
                        "image",
                        "inspect",
                        "-f",
                        "{{.Id}}",
                        f"cs-incoming-{role}:candidate",
                    )
                    == saved["new"][role],
                    "Image changed",
                )
            p.run(new + tg.UP + ["models"])
            p.run(new + tg.UP + roles)
        elif name == "verify":
            verify("new")
        elif name == "assign":
            if named:
                db(p, managed.unlock(pin))
                return
            owner, bot = metadata()
            need(
                p.sql(eligibility(owner, bot)) == "t",
                "Owner, Telegram or route changed",
            )
            # Final commit is the first point at which the owner can explicitly enable.
            db(
                p,
                f"\\set subject {owner}\n\\set pin {pin['assignment']}\n\\set did {pin['did']}\n\\set ingress {pin['ingress']}\n"
                + (HERE / "runtime/assign_incoming.sql").read_text(),
            )
        elif name == "restore":
            check_off()
            need(unchanged() == saved["unchanged"], "Rollback baseline changed")
            for role, image in saved["old"].items():
                need(
                    not docker("ps", "-aq", "--filter", f"name=^/cs-operator-{role}-1$")
                    or inspect(role, "Image") in (image, saved["new"][role]),
                    "Unrecognized release",
                )
                need(
                    docker(
                        "image",
                        "inspect",
                        "-f",
                        "{{.Id}}",
                        f"cs-incoming-{role}:previous",
                    )
                    == image,
                    "Missing saved image",
                )
            # Freeze web/API changes before stopping media. If a simultaneous
            # enable won, keep the active release operating and refuse rollback.
            freeze(lambda command: p.run(new + command), check_off)
            p.run(new + ["stop", *roles])
            check_off()
            p.run(new + ["rm", "-s", "-f", "models"])
            for r, previous in saved["restart"].items():
                docker("update", "--restart", previous, saved["unchanged"][r])
            p.run(old + tg.UP + roles)
        elif name == "verify-old":
            verify("old")

    if rollback:
        saved = json.loads(receipt.read_text())
        action("restore")
        action("verify-old")
        print("RESTORED. Data retained, calls off.")
        return
    need(not receipt.exists(), "Review prior recovery receipt first")
    pin = read_pin()
    need(
        re.fullmatch(r"sk-[A-Za-z0-9_-]{16,512}", read_key(FOLDER / "model-key"))
        and (FOLDER / "model-limits").read_text() == "provider",
        "Missing model configuration",
    )
    need(
        not docker("ps", "-aq", "--filter", "name=^/cs-operator-models-1$"),
        "Model service exists",
    )
    need(
        (FOLDER / "proxy.cfg").read_text()
        == proxy((tg.ROOT / "hello-discovery-v1/discovery.cfg").read_text()),
        "Invalid admin proxy",
    )
    stage(p)
    built = json.loads((FOLDER / "built.json").read_text())
    saved = {
        "old": {r: inspect(r, "Image") for r in roles},
        "new": built["images"],
        "unchanged": unchanged(),
        "restart": {r: policy(r) for r in ("postgres", "witness")},
    }
    rollback_config = {
        "services": {r: {"image": f"cs-incoming-{r}:previous"} for r in roles}
    }
    (FOLDER / "rollback.json").write_text(json.dumps(rollback_config))
    for role, image in saved["old"].items():
        docker("tag", image, rollback_config["services"][role]["image"])
    verify("old")
    with receipt.open("x") as f:
        json.dump(saved, f)
        f.flush()
        os.fsync(f.fileno())
    transaction(action)
    print(
        "READY Ehiweb, voice, inbox and Telegram configured. Incoming OFF. Enable in admin."
    )


def main():
    import fcntl
    import signal

    need(
        os.getuid() == 0
        and socket.gethostname().split(".")[0].lower() == "server"
        and FOLDER == tg.ROOT / "continuous-v1"
        and TREE.name == "src",
        "Wrong host or path",
    )
    need(
        sys.argv[1:] in (["prepare"], ["prepare-managed"], ["install"], ["rollback"]),
        "Choose prepare, install or rollback",
    )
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

    def stop(*args):
        raise SystemExit("Interrupted")

    signal.signal(signal.SIGTERM, stop)
    p = login.previous()
    if sys.argv[1] in ("prepare", "prepare-managed"):
        need(not (FOLDER / "recovery.json").exists(), "Release already attempted")
        prepare(p, sys.argv[1] == "prepare-managed")
    else:
        deploy(p, sys.argv[1] == "rollback")


if __name__ == "__main__":
    main()
