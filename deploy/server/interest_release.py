"""One web cutover on SERVER. No telephony changes, user imports or messages."""

import http.client
import json
import os
from pathlib import Path
import signal
import socket
import ssl
import sys
import time

HERE = Path(__file__).resolve().parent
TREE = HERE.parents[1]
sys.path.insert(0, str(HERE))
import discovery_proxy
import upgrade_login as login
import web_release as previous

NODE = "node:24-alpine@sha256:deb5d6677935319519001805859a80efb24b45a7e9e291f574809f3b938eba6f"
NEW = "cs-operator-discovery-web:v1"
BASE = login.ROOT / "interest-v1"


def mailbox(directory):
    return {
        "services": {
            "interest": {
                "image": NODE,
                "user": "10001:101",
                "network_mode": "none",
                "read_only": True,
                "cap_drop": ["ALL"],
                "pids_limit": 40,
                "security_opt": ["no-new-privileges:true"],
                "mem_limit": "128m",
                "restart": "unless-stopped",
                "volumes": [
                    str(directory / "data") + ":/data",
                    str(directory / "ipc") + ":/ipc",
                    str(HERE / "interest.mjs") + ":/interest.mjs:ro",
                ],
                "entrypoint": ["node", "--no-warnings", "/interest.mjs"],
                "command": ["serve"],
            }
        }
    }


def check_old(tag):
    if tag not in (previous.OLD, previous.NEW):
        raise RuntimeError("Expected hello or lean web image. Nothing changed.")


def swap(run, verify, old, new, old_tag, new_tag):
    try:
        run(new + previous.FLAGS)
        verify(new_tag)
    except BaseException:
        print("Restoring prior web image and mount", flush=True)
        run(old + previous.FLAGS)
        verify(old_tag)
        raise


def probe(p):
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
    for path, code, marker in [
        ("/", 200, b"data-invite"),
        ("/en/", 200, b"data-invite"),
        ("/it/", 200, b"data-invite"),
        ("/robots.txt", 200, b"Sitemap:"),
        ("/sitemap.xml", 200, b"<urlset"),
        ("/interest", 405, b""),
        ("/missing-discovery-route", 404, b""),
    ]:
        with (
            socket.create_connection((ip, 443), timeout=6) as tcp,
            ctx.wrap_socket(tcp, server_hostname=p.HOST) as tls,
        ):
            tls.sendall(
                f"GET {path} HTTP/1.1\r\nHost: {p.HOST}\r\nConnection: close\r\n\r\n".encode()
            )
            result = http.client.HTTPResponse(tls)
            result.begin()
            p.need(
                result.status == code and marker in result.read(800000),
                "Unexpected origin: " + path,
            )
    # An empty JSON object must reach the isolated worker and never create a record.
    with (
        socket.create_connection((ip, 443), timeout=6) as tcp,
        ctx.wrap_socket(tcp, server_hostname=p.HOST) as tls,
    ):
        tls.sendall(
            b"POST /interest HTTP/1.1\r\nHost: hellofor.me\r\nOrigin: https://hellofor.me\r\nContent-Type: application/json\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}"
        )
        response = http.client.HTTPResponse(tls)
        response.begin()
        p.need(response.status == 400, "Request validation unavailable")


def release(mode):
    p = login.previous()
    p.DIR = p.ROOT / "hello-v1"
    p.HOST = "hellofor.me"
    p.ENV["PILOT_ORIGIN"] = "https://hellofor.me"
    rt = HERE / "runtime"
    p.NEW = p.BASE + [
        "-f",
        rt / "compose.yaml",
        "-f",
        p.ROOT / "carrier.json",
        "-f",
        rt / "site.yaml",
        "-f",
        p.DIR / "bridge.json",
        "-f",
        rt / "login.yaml",
    ]
    web = "cs-operator-web-1"
    old = p.NEW + ["-f", TREE / "previous.json"]
    new = p.NEW + ["-f", TREE / "candidate.json"]
    worker = p.DOCKER + [
        "compose",
        "--env-file",
        "/dev/null",
        "-p",
        "cs-interest",
        "-f",
        TREE / "interest.json",
    ]
    receipt = TREE / "recovery.json"

    def image(tag):
        return p.run(p.DOCKER + ["image", "inspect", "-f", "{{.Id}}", tag], True)

    def running():
        return p.run(p.DOCKER + ["inspect", "-f", "{{.Image}}", web], True)

    if mode in ("count", "contacts", "forget"):
        os.execvpe(
            "docker",
            worker
            + ["exec"]
            + ([] if mode == "contacts" else ["-T"])
            + ["interest", "node", "--no-warnings", "/interest.mjs", mode],
            p.ENV,
        )
    before = p.preflight()
    deps = previous.dependencies(p)

    def verify(tag):
        p.need(running() == image(tag), "Wrong running web image")
        login.verify(p)
        p.need(
            p.preflight() == before and previous.dependencies(p) == deps,
            "Pilot dependencies changed",
        )
        if tag == NEW:
            probe(p)

    if mode == "rollback":
        saved = json.loads(receipt.read_text())
        tag = saved["tag"]
        check_old(tag)
        p.need(
            before == saved["line"]
            and deps == saved["dependencies"]
            and image(tag) == saved["old"]
            and image(NEW) == saved["new"],
            "Rollback state changed",
        )
        cid = p.run(p.NEW + ["ps", "--all", "-q", "web"], True)
        if cid:
            p.need(running() in [saved["old"], saved["new"]], "Unexpected web release")
        p.run(old + previous.FLAGS)
        verify(tag)
        print("Prior website restored. Isolated retention worker preserved.")
        return

    tag = p.run(p.DOCKER + ["inspect", "-f", "{{.Config.Image}}", web], True)
    check_old(tag)
    verify(tag)
    original = image(tag)
    source = p.DIR / "site.cfg"
    mounts = json.loads(
        p.run(p.DOCKER + ["inspect", "-f", "{{json .Mounts}}", web], True)
    )
    p.need(
        any(
            m["Destination"] == "/etc/nginx/nginx.conf"
            and m["Source"] == str(source)
            and not m["RW"]
            for m in mounts
        ),
        "Unknown web proxy mount",
    )
    p.need(
        not receipt.exists() and not BASE.exists(),
        "Existing release state. Inspect before repeating.",
    )
    proxy = TREE / "discovery.cfg"
    proxy.write_text(discovery_proxy.candidate(source.read_text()))
    proxy.chmod(0o444)
    (TREE / "previous.json").write_text(
        json.dumps({"services": {"web": {"image": tag}}})
    )
    (TREE / "candidate.json").write_text(
        json.dumps(
            {
                "services": {
                    "web": {
                        "image": NEW,
                        "volumes": [
                            str(proxy) + ":/etc/nginx/nginx.conf:ro",
                            str(BASE / "ipc") + ":/ipc:ro",
                        ],
                    }
                }
            }
        )
    )
    (TREE / "interest.json").write_text(json.dumps(mailbox(BASE)))
    cfg = json.loads(p.run(new + ["config", "--format", "json"], True))["services"]
    settings = cfg["web"]
    p.need(
        settings["image"] == NEW
        and settings["build"]["target"] == "siteweb"
        and not settings.get("ports")
        and set(settings["networks"]) == {"site_origin", "edge"}
        and cfg["api"]["image"] == "cs-operator-hello-api:v1"
        and {
            v["target"]: v["source"] for v in settings["volumes"] if v.get("read_only")
        }
        == {"/etc/nginx/nginx.conf": str(proxy), "/ipc": str(BASE / "ipc")},
        "Unexpected overlay",
    )
    p.need(not p.run(worker + ["ps", "-aq"], True), "Interest project exists")
    p.run(new + ["build", "web"])
    built = image(NEW)
    p.need(built != original, "Candidate image missing")
    p.run(p.DOCKER + ["pull", NODE])
    verify(tag)
    BASE.mkdir(mode=0o700)
    for name in ("data", "ipc"):
        folder = BASE / name
        folder.mkdir(mode=0o700)
        os.chown(folder, 10001, 101)
        if name == "ipc":
            folder.chmod(0o750)
    p.run(worker + ["up", "-d", "--no-build", "--pull", "never", "interest"])
    for _ in range(30):
        if (BASE / "ipc/interest.sock").is_socket():
            break
        time.sleep(1)
    else:
        raise RuntimeError("Worker unavailable. Original site still running.")
    p.need(
        p.preflight() == before
        and previous.dependencies(p) == deps
        and running() == original,
        "State changed",
    )
    receipt.write_text(
        json.dumps(
            {
                "tag": tag,
                "old": original,
                "new": built,
                "line": before,
                "dependencies": deps,
            }
        )
    )
    swap(p.run, verify, old, new, tag, NEW)
    print("READY hellofor.me | waitlist | sitemap | Access | calls off")


if __name__ == "__main__":
    import fcntl

    if (
        os.getuid() != 0
        or socket.gethostname().split(".")[0].lower() != "server"
        or TREE.parent != login.ROOT
        or len(sys.argv) != 2
        or sys.argv[1] not in ("install", "rollback", "count", "contacts", "forget")
    ):
        raise SystemExit("Use the root-owned SERVER release and a supported mode.")
    os.umask(0o077)

    def interrupted(*args):
        raise SystemExit("Interrupted")

    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, interrupted)
    with (
        (login.ROOT / "site.lock").open("a") as first,
        (login.ROOT / "login.lock").open("a") as second,
    ):
        for lock in (first, second):
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        release(sys.argv[1])
