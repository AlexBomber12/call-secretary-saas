"""Offline Linux Docker smoke test with real Nginx, synthetic mailbox and no egress."""

import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "deploy/server"))
import interest_release as release
import publish

rt = release.HERE / "runtime"
nginx = next(
    line.split()[1]
    for line in (release.HERE / "Dockerfile").read_text().splitlines()
    if line.startswith("FROM nginx:") and line.endswith(" AS web")
)
project = "requesttest" + uuid4().hex[:12]
(ROOT / ".run").mkdir(exist_ok=True)
with (
    tempfile.TemporaryDirectory() as tmp,
    tempfile.TemporaryDirectory(dir=ROOT / ".run") as pem,
):
    base = Path(tmp)
    sp.run(
        [
            os.environ.get("OPENSSL", "openssl"),
            "req",
            "-new",
            "-x509",
            "-nodes",
            "-days",
            "1",
            "-newkey",
            "rsa:2048",
            "-subj",
            "/CN=hellofor.me",
            "-keyout",
            "tls",
            "-out",
            "cert",
        ],
        cwd=pem,
        check=True,
        stderr=sp.DEVNULL,
    )
    for filename in ("cert", "tls"):
        (Path(pem) / filename).chmod(0o444)
    template = (rt / "site.cfg").read_text()
    legacy = (
        template[: template.index("http {")]
        + "http {\n"
        + template[
            template.index("    include /etc/nginx/mime.types;") : template.index(
                release.discovery_proxy.MARK
            )
        ]
    )
    legacy = legacy.replace(
        "        location /api/v1/",
        "        location = /api/v1/admin/pilot { limit_except GET { deny all; } }\n        location /api/v1/",
    )
    (base / "proxy").write_text(
        release.discovery_proxy.candidate(
            legacy + release.discovery_proxy.LEGACY + "    }\n}\n"
        )
    )
    (base / "proxy").chmod(0o444)
    for name in ("data", "ipc"):
        folder = base / name
        folder.mkdir(mode=0o750)
        os.chown(folder, 10001, 101)
    publish.DIR = base
    publish.HOST = "hellofor.me"
    bridge = publish.bridge()
    bridge["services"]["web"]["image"] = release.previous.NEW
    (base / "bridge.json").write_text(json.dumps(bridge))
    (base / "candidate.json").write_text(
        json.dumps(
            {
                "services": {
                    "web": {
                        "image": release.NEW,
                        "volumes": [
                            str(base / "proxy") + ":/etc/nginx/nginx.conf:ro",
                            str(base / "ipc") + ":/ipc:ro",
                        ],
                    }
                }
            }
        )
    )
    (base / "interest.json").write_text(json.dumps(release.mailbox(base)))
    os.environ.update(PILOT_KEYS=tmp, PILOT_ORIGIN="https://hellofor.me")
    cmd = ["docker", "compose", "-p", project]
    params = cmd.copy()
    for f in (
        rt / "compose.yaml",
        rt / "site.yaml",
        base / "bridge.json",
        rt / "login.yaml",
        base / "candidate.json",
    ):
        params += ["-f", str(f)]
    web = json.loads(sp.check_output(params + ["config", "--format", "json"]))[
        "services"
    ]["web"]
    assert {v["target"]: v["source"] for v in web["volumes"] if v.get("read_only")} == {
        "/ipc": str(base / "ipc"),
        "/etc/nginx/nginx.conf": str(base / "proxy"),
    }
    assert (
        set(web["networks"]) == {"edge", "site_origin"}
        and web["build"]["target"] == "siteweb"
    )
    worker = cmd + ["-f", str(base / "interest.json")]
    try:
        sp.run(worker + ["up", "-d", "--pull", "never", "--no-build"], check=True)
        for _ in range(50):
            if (base / "ipc/interest.sock").is_socket():
                break
            time.sleep(0.2)
        assert (base / "ipc/interest.sock").is_socket()
        sp.run(
            [
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "--pull",
                "never",
                "--cap-drop",
                "ALL",
                "--read-only",
                "--tmpfs",
                "/tmp",
                "--user",
                "nginx",
                "--sysctl",
                "net.ipv4.ip_unprivileged_port_start=443",
                "-v",
                str(base / "ipc") + ":/ipc:ro",
                "-v",
                pem + "/tls:/run/secrets/tls:ro",
                "-v",
                pem + "/cert:/run/secrets/cert:ro",
                "-v",
                str(base / "proxy") + ":/etc/nginx/nginx.conf:ro",
                "-v",
                str(ROOT / "web/build") + ":/srv/site:ro",
                "--entrypoint",
                "sh",
                nginx,
                "-ec",
                r"""
nginx -t
nginx
post() {
  curl -ksS -H 'Host: hellofor.me' -H 'Content-Type: application/json' -H "Origin: $1" -d "$2" -o /tmp/response.out -w '%{http_code}' https://127.0.0.1/interest
}
body='{"email":"nobody@example.invalid","consent":true,"need":"both","locale":"it"}'
test "$(post https://other.invalid "$body")" = 403
test "$(post https://hellofor.me '{}')" = 400
test "$(post https://hellofor.me "$body")" = 202
test "$(post https://hellofor.me "$body")" = 202
test -f /tmp/response.out
test ! -s /tmp/response.out
test "$(post https://hellofor.me "$body")" = 202
test "$(post https://hellofor.me "$body")" = 429
""",
            ],
            check=True,
        )
        count = worker + [
            "exec",
            "-T",
            "interest",
            "node",
            "--no-warnings",
            "/interest.mjs",
            "count",
        ]
        assert json.loads(sp.check_output(count))["total"] == 1
        sp.run(worker + ["restart", "-t", "1", "interest"], check=True)
        assert json.loads(sp.check_output(count))["total"] == 1
        sp.run(count[:-1] + ["forget"], input=b"nobody@example.invalid", check=True)
        assert json.loads(sp.check_output(count))["total"] == 0
        print("PASS isolated request path, duplicate, cap, restart, removal")
    finally:
        sp.run(worker + ["down", "-t", "1"], check=True)
