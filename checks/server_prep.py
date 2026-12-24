"""Disposable Linux-only packaging rehearsal. Never target a remote daemon."""

import json, os, secrets, subprocess, sys, time, tempfile, atexit
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "cscheck" + secrets.token_hex(8)
# Do not inherit Docker contexts, registry helpers or proxy credentials.
home = tempfile.TemporaryDirectory(prefix="secretary-check-")
atexit.register(home.cleanup)
MANIFEST = (ROOT / "deploy/server/compose.yaml").read_text(encoding="utf-8")
ENV = {
    "PATH": os.environ["PATH"],
    "HOME": home.name,
    "DOCKER_CONFIG": home.name,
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
    "-",
    "--project-directory",
    "deploy/server",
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
        input=MANIFEST,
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
                    and obj.get("enable_ipv6", False) is False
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
            set(s)
            <= set(
                "profiles restart command entrypoint networks security_opt volumes build".split()
            )
            | ({"stop_grace_period"} if service=="voice" else set())
            | (
                {"environment", "secrets", "healthcheck"}
                if service in DB
                else {"read_only", "cap_drop", "tmpfs", "pids_limit"}
            )
            and (service!="voice" or s.get("stop_grace_period") in ("320s","5m20s"))
            and not s.get("entrypoint")
            and s.get("profiles", [])
            == (["probe"] if service in ("api", "voice") else []),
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
            require(
                s.get("healthcheck", {}).get("test")
                == [
                    "CMD-SHELL",
                    "pg_isready -h 127.0.0.1 -U postgres -d $$POSTGRES_DB",
                ],
                service,
            )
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


def check_ipv6(name, table):
    for row in table.splitlines():
        fields = row.split()
        require(len(fields) == 10, name + " IPv6 route format")
        try:
            length = int(fields[1], 16)
            flags = int(fields[8], 16)
        except ValueError:
            raise ValueError(name + " IPv6 route format") from None
        # Linux includes an unreachable ::/0 sentinel on lo (RTF_REJECT).
        require(0 <= length <= 128 and (length or (flags & 0x200 and fields[9] == "lo")),
                name + " IPv6 default route")


def probe():
    for name in ("web", "postgres", "witness", "asterisk"):
        routes = inside(name, "cat", "/proc/net/route").splitlines()
        require(
            routes and all(row.split()[1] != "00000000" for row in routes[1:]),
            name + " default route",
        )
        check_ipv6(name, inside(name, "cat", "/proc/net/ipv6_route"))
    print("PASS no usable IPv4 or IPv6 default route on running services", flush=True)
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
        "No objects found"
        in inside("asterisk", "asterisk", "-rx", "pjsip show transports"),
        "transports",
    )
    counts = inside(
        "asterisk", "asterisk", "-rx", "core show channels count"
    ).splitlines()
    require(
        {"0 active calls", "0 active channels"} <= {s.strip() for s in counts},
        "calls",
    )
    print("PASS Asterisk has no endpoints, registrations or calls", flush=True)


def main():
    require(sys.argv[1:] in (["check"], ["test"]), "choose check or test")
    validate(resolved())
    print("PASS isolated Compose policy", flush=True)
    if sys.argv[1] == "check":
        return
    try:
        compose("build")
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
    for resource in ("container", "volume", "network"):
        remaining = subprocess.check_output(
            [
                "docker",
                "--context",
                "default",
                resource,
                "ls",
                "-q",
                "--filter",
                "label=com.docker.compose.project=" + PROJECT,
            ],
            env=ENV,
        )
        require(not remaining.strip(), resource + " cleanup")
    print("PASS disposable project removed")


if __name__ == "__main__":
    main()
