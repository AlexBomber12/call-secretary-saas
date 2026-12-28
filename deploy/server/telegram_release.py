"""One owner-driven Telegram release on an idle SERVER at backend-028."""

import getpass
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import time
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parents[1]
FOLDER = TREE.parent
ROOT = Path("/opt/cs-operator")
PAIR = ["api", "web"]
UNCHANGED = [
    "postgres",
    "witness",
    "asterisk",
    "voice",
    "identity-relay",
    "site-tunnel",
]
PRIOR = {
    "api": "cs-operator-api:b028-new-2da0c6a",
    "web": "cs-operator-discovery-web:2da0c6a",
}
UP = ["up", "-d", "--no-deps", "--force-recreate", "--no-build", "--pull", "never"]
KEYS = ["telegram-id", "telegram-A", "telegram-B"]
SAFE = """select count(*)=1 and bool_and(revision=0 and not enabled and status='off' and applied=revision
    and heartbeat>clock_timestamp()-interval '8 seconds'
    and observed>clock_timestamp()-interval '10 seconds')
    and not exists(select from calls)
    and not exists(select from outbound_tasks where state='calling')
    and not has_table_privilege('cs_voice','approved_outbound','select')
    and not exists(select from bindings where revoked is null and (confirmed or expires>now()))
    and not exists(select from link_index where expires>now())
    and not exists(select from provider_profiles where target='telegram')
    and to_regclass('pilot_reports') is null
    from pilot_route"""
READY = "select exists(select from vault_slots where target='telegram' and slot='A' and state='ready' and generation=1)"


def need(ok, message):
    if not ok:
        raise RuntimeError(message)


def identity(bot_id, details, webhook):
    name = details.get("username", "")
    need(
        details.get("is_bot") is True
        and details.get("id") == bot_id
        and re.fullmatch(r"[a-zA-Z0-9_]{5,32}", name),
        "Unexpected Telegram bot",
    )
    need(webhook.get("url") == "", "Existing webhook. Use a separate bot.")
    return name


def metadata(token, method):
    # No proxy, redirects, environment credentials, updates or outgoing messages.
    c = http.client.HTTPSConnection("api.telegram.org", timeout=10)
    try:
        c.request("POST", "/bot" + token + "/" + method, body=b"")
        r = c.getresponse()
        data = json.loads(r.read(65536))
        need(r.status == 200 and data.get("ok") is True, "Bot authentication failed")
        return data["result"]
    except (OSError, ValueError, KeyError, http.client.HTTPException):
        raise RuntimeError(
            "Telegram metadata unavailable. Verify token and connectivity."
        ) from None
    finally:
        c.close()


def release_overlay(version):
    config = {
        "services": {r: {"image": f"cs-operator-{r}:tg1-{version}"} for r in PAIR}
    }
    # The invitation overlay pins its own source. Never build this website
    # from that tree. Restore uses the saved image IDs with --no-build.
    config["services"]["web"]["build"] = {
        "context": str(TREE),
        "dockerfile": "deploy/server/Dockerfile",
        "target": "siteweb",
    }
    if version == "new":
        config["services"]["bot"] = {
            "image": "cs-operator-bot:tg1-new",
            "build": {
                "context": str(TREE),
                "dockerfile": "deploy/server/Dockerfile",
                "target": "telegramrelay",
            },
            "network_mode": "bridge",
            "read_only": True,
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "mem_limit": "256m",
            "pids_limit": 32,
            "restart": "unless-stopped",
            "volumes": ["telegram_ipc:/bot"],
        }
        config["secrets"] = {k: {"file": str(FOLDER / k)} for k in KEYS}
    return config


# Pass the key only through stdin. Use the actual relay socket, no sendMessage.
RELAY_CHECK = """
import asyncio,logging,sys,aiohttp
logging.disable(logging.CRITICAL)
async def probe():
    async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(path='/bot/bot.sock')) as client:
        async with client.post('http://localhost/getMe',json={},headers={'X-Bot':sys.stdin.read()},allow_redirects=False) as response:
            if response.status!=200:raise ValueError()
            print((await response.json())['result']['username'])
try:asyncio.run(probe())
except Exception:sys.exit(1)
"""


def verify_relay(p):
    with (FOLDER / "telegram-A").open("rb") as f:
        result = subprocess.run(
            p.DOCKER
            + ["exec", "-i", "cs-operator-bot-1", "python3", "-IB", "-c", RELAY_CHECK],
            check=False,
            stdin=f,
            capture_output=True,
            timeout=18,
            env=p.ENV,
        )
    need(
        result.returncode == 0
        and result.stdout.decode().strip() == (FOLDER / "username").read_text(),
        "Bot relay identity check failed",
    )
    print("Verified getMe through isolated relay", flush=True)


def apply(run):
    run("guard")
    try:
        for step in ["migrate", "start", "check"]:
            run(step)
    except BaseException:
        run("restore")
        run("verify-old")
        print("RESTORED previous site and API. Additive fields retained.", flush=True)
        raise


def prepare(p):
    need(sys.stdin.isatty(), "Interactive SSH terminal required")
    need(p.sql(SAFE) == "t", "Expected idle baseline")
    need(
        p.sql(
            "select count(*) from vault_slots where target='telegram' and generation=0 and state in ('empty','failed')"
        )
        == "2",
        "Telegram already provisioned",
    )
    need(not (FOLDER / "recovery.json").exists(), "Inspect previous deployment")
    # Same release, no cutover yet. Allow re-entry after a failed build or dropped SSH.
    for k in KEYS:
        path = FOLDER / k
        if path.exists():
            need(
                path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1,
                "Unexpected bootstrap file",
            )
            path.unlink()
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        token = getpass.getpass("Telegram BotFather token (hidden): ").strip()
    need(
        re.fullmatch(r"[1-9][0-9]{4,15}:[A-Za-z0-9_-]{20,128}", token),
        "Invalid token format",
    )
    number = token.split(":")[0]
    name = identity(
        int(number), metadata(token, "getMe"), metadata(token, "getWebhookInfo")
    )
    print("Verified @" + name + " · no webhook", flush=True)
    (FOLDER / "username").write_text(name)
    for k, value in zip(KEYS, [number, token, ""], strict=True):
        with (FOLDER / k).open("x") as f:
            f.write(value)
            f.flush()
            os.fsync(f.fileno())
            os.fchown(f.fileno(), 65534, 65534)
            os.fchmod(f.fileno(), 0o400)


def compose(p):
    rt = HERE / "runtime"
    p.DIR = ROOT / "hello-v1"
    p.HOST = "hellofor.me"
    p.ENV["PILOT_ORIGIN"] = "https://hellofor.me"
    p.NEW = p.BASE.copy()
    for f in (
        rt / "compose.yaml",
        ROOT / "carrier.json",
        rt / "site.yaml",
        p.DIR / "bridge.json",
        rt / "login.yaml",
        ROOT / "hello-discovery-v1/candidate.json",
        ROOT / "invite-2da0c6a/update.json",
        ROOT / "backend-028/new.json",
    ):
        need(f.is_file() and not f.is_symlink(), "Missing deployed baseline overlay")
        p.NEW.extend(["-f", f])
    return {
        "old": p.NEW + ["-f", FOLDER / "old.json"],
        "new": p.NEW + ["-f", rt / "telegram.yaml", "-f", FOLDER / "new.json"],
    }


def validate(cfg, version):
    want = release_overlay(version)["services"]
    services = cfg["services"]
    need(set(services) == set(UNCHANGED) | set(want), "Unknown project composition")
    for role, model in want.items():
        s = services[role]
        label = f"{version} {role}"
        need(s["image"] == model["image"], label + " image mismatch")
        need(
            s["read_only"] and not s.get("privileged") and not s.get("ports"),
            label + " write access, privileges or published ports",
        )
        build = s["build"]
        need(Path(build["context"]) == TREE, label + " source mismatch")
        need(
            build.get("dockerfile") == "deploy/server/Dockerfile",
            label + " Dockerfile mismatch",
        )
        need(
            build.get("target")
            == {"api": "runtime", "web": "siteweb", "bot": "telegramrelay"}[role],
            label + " build target mismatch",
        )
        if role == "bot":
            need(
                s["network_mode"] == "bridge"
                and not s.get("secrets")
                and [v["target"] for v in s["volumes"]] == ["/bot"],
                "Invalid relay boundary",
            )
            continue
        nets = {"edge", "identity"} if role == "api" else {"edge", "site_origin"}
        need(
            set(s["networks"]) == nets
            and all(cfg["networks"][n]["internal"] for n in nets),
            "Application egress",
        )
    api = services["api"]
    need(
        api["environment"] == {"MODE": "site", "ORIGIN": "https://hellofor.me"}
        and api["command"] == ["/bin/api"],
        "Unexpected origin",
    )
    names = {k["source"] for k in api["secrets"]}
    expected = {
        "cs_api",
        "cs_checkpoint",
        "google-client",
        "site-proof",
        "vault-root",
        "google-A",
        "smtp-A",
    }
    if version == "new":
        expected.update(KEYS)
        need(
            all(cfg["secrets"][k]["file"] == str(FOLDER / k) for k in KEYS),
            "Bot secret path mismatch",
        )
        need(
            any(
                v["target"] == "/bot"
                and v["read_only"]
                and v["source"] == "telegram_ipc"
                for v in api["volumes"]
            ),
            "Missing bot socket",
        )
    need(
        names == expected and "inbound" not in cfg.get("secrets", {}),
        "Unexpected API secrets",
    )
    need(
        not any(v["target"] == "/models" for v in api["volumes"]), "Model mount refused"
    )
    mounts = {v["target"]: v for v in services["web"]["volumes"]}
    need(
        set(mounts) == {"/ipc", "/etc/nginx/nginx.conf"}
        and all(v["read_only"] for v in mounts.values()),
        "Public proxy mounts changed",
    )


def check_model(p, commands, version):
    cfg = p.run(commands[version] + ["config", "--format", "json"], True)
    validate(json.loads(cfg), version)


def prepare_models(p, commands):
    need(not (FOLDER / "recovery.json").exists(), "Inspect previous deployment")
    for v in commands:
        (FOLDER / (v + ".json")).write_text(json.dumps(release_overlay(v)))
        check_model(p, commands, v)


def upgrade_sql():
    # Apply all API prerequisites before the first login on backend 028.
    base = (HERE / "runtime/telegram.sql").read_text().rstrip()
    need(base.endswith("commit;"), "Unexpected Telegram migration")
    order = (TREE / "migrations/029_arrival.sql").read_text()
    usage = (TREE / "migrations/030_supplier_usage.sql").read_text()
    return base.removesuffix("commit;") + order + "\n" + usage + "\ncommit;\n"


def deploy(p, commands, http, rollback):
    receipt = FOLDER / "recovery.json"
    baseline = json.loads((ROOT / "backend-028/recovery.json").read_text())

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
        return {r: inspect(r, "Id") for r in UNCHANGED + ["interest"]}

    def images(v):
        return {r: s["image"] for r, s in release_overlay(v)["services"].items()}

    def ids(v):
        return {
            r: docker("image", "inspect", "-f", "{{.Id}}", name)
            for r, name in images(v).items()
        }

    def guard():
        need(
            p.sql(SAFE) == "t", "Line, outbound permissions, bindings or calls changed"
        )
        procs = docker("top", "cs-operator-asterisk-1", "-eo", "pid,comm").splitlines()[
            1:
        ]
        need(
            [l.split()[-1] for l in procs] == ["python3"], "Unexpected gateway process"
        )
        need(
            inspect("voice", "Image") == baseline["new"]["voice"],
            "Voice release changed",
        )
        need(unchanged() == saved["unchanged"], "Unrelated containers changed")

    def check(v):
        guard()
        for r, i in saved[v].items():
            need(
                inspect(r, "Image") == i and inspect(r, "State.Status") == "running",
                "Image not running: " + r,
            )
        for attempt in range(5):
            try:
                http()
                if p.preflight() == "0|f|off" and (v == "old" or p.sql(READY) == "t"):
                    break
            except (OSError, RuntimeError, subprocess.CalledProcessError):
                if attempt == 4:
                    raise
            time.sleep(3)
        else:
            raise RuntimeError("Login, line or token import not ready")
        guard()

    def launch(v):
        check_model(p, commands, v)
        need(ids(v) == saved[v], "Saved images changed")
        if v == "new":
            p.run(commands[v] + UP + ["bot"])
            for _ in range(20):
                try:
                    docker("exec", "cs-operator-bot-1", "test", "-S", "/bot/bot.sock")
                    break
                except subprocess.CalledProcessError:
                    time.sleep(1)
            else:
                raise RuntimeError("Bot socket unavailable")
            verify_relay(p)
        p.run(commands[v] + UP + PAIR)

    def step(name):
        print(name, flush=True)
        if name == "guard":
            guard()
        elif name == "migrate":
            p.run(commands["old"] + ["stop", "api"])
            p.sql(upgrade_sql())
        elif name == "start":
            launch("new")
        elif name == "check":
            check("new")
        elif name == "restore":
            launch("old")
            p.run(commands["new"] + ["rm", "-s", "-f", "bot"])
        elif name == "verify-old":
            check("old")
        else:
            raise ValueError(name)

    if rollback:
        saved = json.loads(receipt.read_text())
        guard()
        for role in PAIR:
            if not p.run(commands["old"] + ["ps", "-aq", role], True):
                continue
            need(
                inspect(role, "Image") in [saved[v][role] for v in commands],
                "Unknown release",
            )
        step("restore")
        step("verify-old")
        return
    need(
        not receipt.exists() and (FOLDER / "telegram-A").stat().st_size > 0,
        "Existing deployment or missing token",
    )
    need(
        not docker("ps", "-aq", "--filter", "name=^/cs-operator-bot-1$"), "Relay exists"
    )
    saved = {"old": {r: inspect(r, "Image") for r in PAIR}, "unchanged": unchanged()}
    need(
        saved["old"]["api"] == baseline["new"]["api"]
        and all(inspect(r, "Config.Image") == PRIOR[r] for r in PAIR),
        "Expected backend-028 + invitation site",
    )
    prepare_models(p, commands)
    check("old")
    for r, tag in images("old").items():
        docker("tag", saved["old"][r], tag)
    print("Building while the current site remains online", flush=True)
    p.run(commands["new"] + ["build", *PAIR, "bot"])
    saved["new"] = ids("new")
    check("old")
    need(ids("old") == saved["old"], "Previous images changed")
    with receipt.open("x") as f:
        json.dump(saved, f)
        f.flush()
        os.fsync(f.fileno())
    apply(step)
    print("READY Telegram. Website and login checked. Calls off.", flush=True)


def main():
    import fcntl
    import signal

    need(
        os.getuid() == 0
        and socket.gethostname().split(".")[0].lower() == "server"
        and FOLDER == ROOT / "telegram-v1"
        and TREE.name == "src",
        "Wrong host or path",
    )
    need(
        sys.argv[1:] in (["prepare"], ["install"], ["rollback"]),
        "Choose prepare, install or rollback",
    )
    os.umask(0o077)
    for d in (ROOT, FOLDER):
        need(
            not d.is_symlink()
            and d.stat().st_uid == 0
            and not d.stat().st_mode & 0o077,
            "Unsafe directory",
        )
    locks = [(ROOT / n).open("a") for n in ("site.lock", "login.lock")]
    for lock in locks:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def stop(*args):
        raise SystemExit("Interrupted")

    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop)
    sys.path.insert(0, str(HERE))
    import interest_release as discovery
    import upgrade_login as login

    p = login.previous()
    commands = compose(p)
    if sys.argv[1] == "prepare":
        prepare_models(p, commands)
        print("Verified both release configurations", flush=True)
        prepare(p)
        return

    def http():
        login.verify(p)
        discovery.probe(p)

    try:
        deploy(p, commands, http, sys.argv[1] == "rollback")
    finally:
        if sys.argv[1] == "install" and (FOLDER / "telegram-A").is_file():
            with (FOLDER / "telegram-A").open("w") as f:
                os.fsync(f.fileno())


if __name__ == "__main__":
    main()
