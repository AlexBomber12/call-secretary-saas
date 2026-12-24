"""Single-host, registration-only installation. No provider actions at install."""

import getpass
import hashlib
import io
import ipaddress
import json
import os
import re
import secrets
import socket
import subprocess as sp
import sys
import tarfile
import time
from pathlib import Path

BASE = Path("/opt/cs-operator")
REVISION = "db910a0efe4ec341acc83cd06a865d0e841b68bc"
TREE = BASE / ("call-secretary-saas-" + REVISION)
KEYS = BASE / "keys"
MAN = TREE / "deploy/server/runtime/compose.yaml"
HOST = "sip.vivavox.it"
EXPECTED = "ed5b7ba83501a7ba1a1935004f20b761582df032e5d8ebd91959321adf15fbba"
PROJECT = "cs-operator"
ENV = {
    "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    "HOME": "/root",
    "PILOT_ORIGIN": "https://localhost:18443",
    "PILOT_KEYS": str(KEYS),
}
DOCKER = ["docker", "--context", "default"]
CMD = DOCKER + [
    "compose",
    "--env-file",
    "/dev/null",
    "-p",
    PROJECT,
    "-f",
    str(MAN),
    "-f",
    str(BASE / "carrier.json"),
]


def need(cond, msg):
    if not cond:
        raise SystemExit(msg)


def output(*args):
    return sp.check_output(args, env=ENV, text=True, timeout=60).strip()


def write(name, value):
    p = KEYS / name
    with p.open("x") as f:
        f.write(value)
    p.chmod(0o444)


def certificate():
    sp.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:3072",
            "-nodes",
            "-days",
            "90",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=DNS:localhost",
            "-addext",
            "basicConstraints=critical,CA:FALSE",
            "-keyout",
            KEYS / "tls",
            "-out",
            KEYS / "cert",
        ],
        env=ENV,
        stderr=sp.DEVNULL,
        check=True,
    )
    for k in ("cert", "tls"):
        (KEYS / k).chmod(0o444)


def verify():
    spec = json.loads(output(*CMD, "config", "--format", "json"))
    services = spec["services"]
    need(
        spec["name"] == PROJECT
        and set(services) == {"api", "voice", "postgres", "witness", "asterisk", "web"},
        "Unexpected project",
    )
    need(set(spec["networks"]) == {"edge", "media", "carrier"}, "Unexpected network")
    for kind in ("networks", "volumes"):
        for name, obj in spec[kind].items():
            need(
                obj["name"] == PROJECT + "_" + name and not obj.get("external"),
                "Shared resource refused",
            )
            if kind == "networks":
                need(
                    bool(obj.get("internal")) == (name != "carrier"),
                    "Wrong egress policy",
                )
    layout = {
        "api": {"edge"},
        "voice": {"media"},
        "web": {"edge"},
        "asterisk": {"media", "carrier"},
    }
    for name, s in services.items():
        need(
            not any(
                s.get(k)
                for k in ("ports", "privileged", "cap_add", "devices", "pid", "ipc")
            ),
            "Unsafe service",
        )
        need(set(s.get("networks", {})) == layout.get(name, set()), "Wrong network")
        need(
            s.get("network_mode") == ("none" if name not in layout else None),
            "Unexpected mode",
        )
        need(
            all(m["type"] == "volume" for m in s.get("volumes", [])), "Unexpected bind"
        )
    need(
        KEYS.stat().st_mode & 0o077 == 0 and KEYS.stat().st_uid == 0,
        "Unsafe key directory",
    )


def provision(action, subject):
    sp.run(
        [sys.executable, "-IB", MAN.with_name("provision.py"), action, subject],
        env=ENV,
        check=True,
    )


def ready():
    for _ in range(35):
        state = output(
            *CMD,
            "exec",
            "-T",
            "-u",
            "postgres",
            "postgres",
            "psql",
            "-XqAt",
            "-d",
            "family",
            "-c",
            "select revision,enabled,status,coalesce(observed>now()-interval '10 seconds',false),coalesce(heartbeat>now()-interval '8 seconds',false) from pilot_route",
        )
        if state.endswith("|t|t"):
            print("revision|requested|local state|gateway fresh|voice fresh:", state)
            return state
        time.sleep(1)
    raise SystemExit("No fresh service observations. Do not start registration.")


def addresses():
    matches = {
        ipaddress.ip_address(i[4][0])
        for i in socket.getaddrinfo(HOST, 5060, socket.AF_INET, socket.SOCK_DGRAM)
    }
    need(matches and all(i.is_global for i in matches), "Registrar DNS check failed")
    return sorted(map(str, matches))


def setup(archive):
    need(
        not BASE.exists() and not BASE.is_symlink(),
        "Existing installation. Use status or resume.",
    )
    need(sys.version_info >= (3, 12), "Python 3.12+ required")
    need(hashlib.sha256(archive).hexdigest() == EXPECTED, "Source archive mismatch")
    for resource in ("container", "network", "volume"):
        need(
            not output(
                *DOCKER,
                resource,
                "ls",
                *(["-a"] if resource == "container" else []),
                "-q",
                "--filter",
                "label=com.docker.compose.project=" + PROJECT,
            ),
            "Existing project refused",
        )
    for resource in ("volume", "network"):
        need(
            not any(
                n.startswith(PROJECT + "_")
                for n in output(
                    *DOCKER, resource, "ls", "--format", "{{.Name}}"
                ).splitlines()
            ),
            "Resource name collision",
        )
    need(
        not output(*DOCKER, "ps", "-aq", "--filter", "name=^/cs-operator-"),
        "Existing container refused",
    )
    print(
        "Dedicated unused Ehiweb account only. No forwarding. No changes to any other PBX."
    )
    need(
        input(
            "Confirm exclusive use and SIP server sip.vivavox.it UDP 5060 per your account [YES]: "
        )
        == "YES",
        "Cancelled",
    )
    user = getpass.getpass("Ehiweb SIP username (hidden): ")
    pw = getpass.getpass("Ehiweb SIP password (hidden): ")
    need(pw == getpass.getpass("Repeat SIP password: "), "Passwords differ")
    need(
        re.fullmatch(r"[a-zA-Z0-9_.+-]{1,63}", user)
        and re.fullmatch(r"[a-zA-Z0-9_!@.+/-]{12,128}", pw),
        "Unsupported SIP credentials. Do not truncate or edit. No installation made.",
    )
    subject = input("Local admin ID [operator]: ").strip() or "operator"
    need(re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,62}", subject), "Invalid operator id")
    ips = addresses()
    BASE.mkdir(mode=0o700)
    KEYS.mkdir(mode=0o700)
    with tarfile.open(fileobj=io.BytesIO(archive)) as f:
        f.extractall(BASE, filter="data")
    (BASE / "manage.py").write_bytes(Path(__file__).read_bytes())
    (BASE / "operator").write_text(subject)
    for k in [
        "primary",
        "receipt",
        "cs_api",
        "cs_voice",
        "cs_gateway",
        "cs_checkpoint",
        "control",
    ]:
        write(k, secrets.token_hex(32))
    for k, v in {
        "username": user,
        "password": pw,
        "port": "5060",
        "registrar": HOST,
    }.items():
        write(k, v)
    certificate()
    # Dedicated bridge. No host publications and no access to the carrier network from API or web.
    (BASE / "carrier.json").write_text(
        json.dumps({"networks": {"carrier": {"internal": False}}})
    )
    verify()
    (BASE / "prepared").touch()
    print("Preflight complete. Registrar public IPv4 answers:", len(ips))


def install():
    need(
        (BASE / "prepared").exists() and not (BASE / "installed").exists(),
        "Not a prepared installation",
    )
    verify()
    sp.run([*CMD, "build"], env=ENV, check=True)
    sp.run(
        [
            *CMD,
            "up",
            "--no-build",
            "--pull",
            "never",
            "--wait",
            "--wait-timeout",
            "120",
        ],
        env=ENV,
        check=True,
    )
    need(ready() == "0|f|off|t|t", "Unexpected line state")
    console()
    print("Private login ticket (3 min). Do not share:")
    provision("bootstrap", (BASE / "operator").read_text())
    (BASE / "installed").touch()


def console():
    web = output(*CMD, "ps", "-q", "web")
    need(re.fullmatch("[0-9a-f]{12,64}", web), "Web service unavailable")
    ip = ipaddress.IPv4Address(
        output(
            *DOCKER,
            "inspect",
            "--format",
            '{{(index .NetworkSettings.Networks "cs-operator_edge").IPAddress}}',
            web,
        )
    )
    need(ip.is_private and not ip.is_loopback, "Unexpected web address")
    import ssl

    ctx = ssl.create_default_context(cafile=str(KEYS / "cert"))
    import http.client

    with (
        socket.create_connection((str(ip), 8443), timeout=7) as sock,
        ctx.wrap_socket(sock, server_hostname="localhost") as tls,
    ):
        tls.sendall(
            b"GET /api/v1/admin/pilot HTTP/1.1\r\nHost: localhost:18443\r\nConnection: close\r\n\r\n"
        )
        res = http.client.HTTPResponse(tls)
        res.begin()
        need(res.status == 401, "Expected unauthenticated API refusal")
    print(
        output(
            "openssl", "x509", "-in", KEYS / "cert", "-noout", "-sha256", "-fingerprint"
        )
    )
    print(f"SSH target for local forwarding: {ip}:8443")
    print("https://localhost:18443/pilot")


def main():
    os.umask(0o077)
    need(
        os.geteuid() == 0 and socket.gethostname().split(".")[0].lower() == "server",
        "SERVER root only",
    )
    need(sys.stdin.isatty() and sys.stdout.isatty(), "Private terminal required")
    mode = sys.argv[1] if len(sys.argv) > 1 else "status"
    if mode == "install":
        need(len(sys.argv) == 3, "Supply a pinned source archive")
        setup(Path(sys.argv[2]).read_bytes())
        install()
        return
    verify()
    if mode == "resume":
        install()
    elif mode == "status":
        print(output(*CMD, "ps", "--format", "{{.Service}} {{.State}}"))
        ready()
        console()
    elif mode in ("ticket", "bootstrap"):
        console()
        provision(mode, (BASE / "operator").read_text())
    elif mode == "stop":
        sp.run([*CMD, "stop", "asterisk"], env=ENV, check=True)
        print("Local controller stopped. Verify carrier expiry independently.")
    else:
        raise SystemExit("Unknown operation")


if __name__ == "__main__":
    main()
