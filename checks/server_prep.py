"""Disposable Linux-only packaging rehearsal. Never target a remote daemon."""

import json, os, secrets, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "cscheck" + secrets.token_hex(8)
ENV = {
    "PATH": os.environ["PATH"],
    "HOME": os.environ["HOME"],
    "PREP_PRIMARY": secrets.token_hex(32),
    "PREP_RECEIPT": secrets.token_hex(32),
}
BASE = [
    "docker",
    "--context",
    "default",
    "compose",
    "--env-file",
    "/dev/null",
    "-p",
    PROJECT,
    "-f",
    "deploy/server/compose.yaml",
    "--profile",
    "probe",
]
LAYOUT = {
    "api": ("runtime", {"edge", "data", "checkpoint"}),
    "voice": ("runtime", {"media", "data"}),
    "web": ("web", {"edge"}),
    "asterisk": ("gateway", {"media"}),
    "postgres": ("records", {"data"}),
    "witness": ("receipts", {"checkpoint"}),
}
MOUNTS = {
    "api": ("ledger", "/ledger"),
    "postgres": ("records", "/var/lib/postgresql/data"),
    "witness": ("receipts", "/var/lib/postgresql/data"),
}
DB = {"postgres": ("family", "primary"), "witness": ("receipts", "receipt")}


def compose(*args, check=True):
    return subprocess.run(
        [*BASE, *args],
        cwd=ROOT,
        env=ENV,
        stdin=subprocess.DEVNULL,
        text=True,
        capture_output=True,
        check=check,
        timeout=900 if args[0] == "build" else 120,
    )


def resolved():
    return json.loads(compose("config", "--format", "json").stdout)


def require(ok, where):
    if not ok:
        raise ValueError("rehearsal refused: " + where)


def validate(spec):
    require(
        spec["name"] == PROJECT and set(spec["services"]) == set(LAYOUT),
        "project or services",
    )
    for section, expected in [
        ("volumes", {"records", "ledger", "receipts"}),
        ("networks", {"edge", "media", "data", "checkpoint"}),
        ("secrets", {"primary", "receipt"}),
    ]:
        require(set(spec[section]) == expected, section)
        for key, obj in spec[section].items():
            require(
                obj.get("name") == PROJECT + "_" + key and not obj.get("external"),
                section,
            )
            if section == "networks":
                require(
                    obj.get("internal") is True
                    and not obj.get("driver_opts")
                    and obj.get("driver", "bridge") == "bridge",
                    key,
                )
            if section == "volumes":
                require(
                    not obj.get("driver_opts")
                    and obj.get("driver", "local") == "local",
                    key,
                )
            if section == "secrets":
                require(
                    obj.get("environment") == "PREP_" + key.upper()
                    and not obj.get("file"),
                    key,
                )
    for service, (target, nets) in LAYOUT.items():
        s = spec["services"][service]
        require(
            not any(
                s.get(k)
                for k in "privileged ports network_mode devices cap_add pid ipc uts image entrypoint volumes_from configs extra_hosts user".split()
            ),
            service,
        )
        require(
            s["build"]
            == dict(
                context=str(ROOT), dockerfile="deploy/server/Dockerfile", target=target
            ),
            service,
        )
        require(
            set(s["networks"]) == nets
            and s.get("restart") == "no"
            and s["security_opt"] == ["no-new-privileges:true"],
            service,
        )
        expected = [(v["type"], v["source"], v["target"]) for v in s.get("volumes", [])]
        require(
            expected == ([("volume", *MOUNTS[service])] if service in MOUNTS else []),
            service,
        )
        require(
            s.get("command")
            == (["/bin/" + service] if service in ("api", "voice") else None),
            service,
        )
        if service in DB:
            db, key = DB[service]
            path = "/run/secrets/" + key
            require(
                s["environment"] == {"POSTGRES_DB": db, "POSTGRES_PASSWORD_FILE": path}
                and s["secrets"] == [dict(source=key, target=path)],
                service,
            )
        else:
            require(
                s.get("read_only")
                and s.get("cap_drop") == ["ALL"]
                and not s.get("environment")
                and not s.get("secrets"),
                service,
            )


def inside(name, *args):
    return compose("exec", "-T", name, *args).stdout.strip()


def verify_db(name, query):
    db = DB[name][0]
    value = inside(
        name,
        "psql",
        "-XAtq",
        "-U",
        "postgres",
        "-d",
        db,
        "-v",
        "ON_ERROR_STOP=1",
        "-c",
        query,
    )
    require(value == "t", name + " empty schema and disabled logins")


def probe():
    verify_db(
        "postgres",
        """select not exists(select from accounts) and not exists(select from lines)
      and not exists(select from invites) and not exists(select from calls)
      and (select count(*)=3 from pg_roles where rolname in ('cs_api','cs_voice','cs_claim')
           and not rolcanlogin and not rolbypassrls and not rolsuper)
      and (select relrowsecurity and relforcerowsecurity from pg_class where oid='public.calls'::regclass)""",
    )
    verify_db(
        "witness",
        """select not exists(select from checkpoints) and exists(select from pg_roles
        where rolname='cs_checkpoint' and not rolcanlogin and not rolsuper)
        and not has_table_privilege('cs_checkpoint','checkpoints','UPDATE,DELETE,TRUNCATE')""",
    )
    print(
        "PASS clean clusters, forced RLS, disabled roles and append-only receipts",
        flush=True,
    )
    for name in ("api", "voice"):
        result = compose("run", "--rm", "--no-deps", "-T", name, check=False)
        require(
            result.returncode != 0
            and "release locked" in result.stderr + result.stdout,
            name + " lock",
        )
    print("PASS both release binaries refused startup", flush=True)
    html = inside("web", "wget", "-qO-", "http://127.0.0.1:8080/")
    require("_app/" in html, "site")
    for path in ("/api/v1/me", "/api/v1/auth/start", "/oidc/auth"):
        blocked = compose(
            "exec",
            "-T",
            "web",
            "wget",
            "-SO-",
            "http://127.0.0.1:8080" + path,
            check=False,
        )
        require(blocked.returncode and "503" in blocked.stderr, "closed ingress")
    print("PASS static website available, API and OIDC closed", flush=True)
    for _ in range(25):
        r = compose(
            "exec",
            "-T",
            "asterisk",
            "asterisk",
            "-rx",
            "pjsip show registrations",
            check=False,
        )
        if "No objects found" in r.stdout:
            break
        time.sleep(1)
    else:
        raise ValueError("unconfirmed registration state")
    require(
        "No objects found"
        in inside("asterisk", "asterisk", "-rx", "pjsip show endpoints"),
        "endpoints",
    )
    require(
        "0 active calls"
        in inside("asterisk", "asterisk", "-rx", "core show channels count"),
        "calls",
    )
    print("PASS Asterisk has no endpoints, registrations or calls", flush=True)


def main():
    require(sys.argv[1:] in (["check"], ["test"]), "choose check or test")
    validate(resolved())
    print("PASS isolated Compose policy", flush=True)
    if sys.argv[1] == "check":
        return
    compose("build")
    try:
        compose(
            "up",
            "--pull",
            "never",
            "--no-build",
            "--wait",
            "web",
            "postgres",
            "witness",
            "asterisk",
        )
        probe()
    finally:
        compose("down", "--volumes", "--rmi", "local", "--timeout", "3")
    print("PASS disposable project removed")


if __name__ == "__main__":
    main()
