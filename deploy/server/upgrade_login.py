"""Upgrade the existing site only. Run as root using python3 -IB."""
import base64
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import socket
import ssl
import subprocess
import sys
import tarfile
import tempfile

REV = "1fe5e64bf3dbb980e39519ea650deb7c8412cb97"
DIGEST = "7f070e91f5c033fed43ed601925cf99c3296bcc92b525a67dd86a43f6ee80886"
BASE = "160d10d8622f23bd75a440c3f35453ee5da257fc14fc566898a3631dad132315"
ROOT = Path("/opt/cs-operator")


def previous():
    path = ROOT / "publish.py"
    if hashlib.sha256(path.read_bytes()).hexdigest() != BASE:
        raise RuntimeError("Unexpected site installer")
    spec = importlib.util.spec_from_file_location("publish", path)
    p = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(p)
    return p


def fetch(p, dest):
    archive = dest / "release.tgz"
    p.run(["curl", "-q", "-fsSL", "--retry", "3", "--max-time", "180", "--proto", "=https",
           "https://codeload.github.com/AlexBomber12/call-secretary-saas/tar.gz/" + REV,
           "-o", archive])
    p.need(hashlib.sha256(archive.read_bytes()).hexdigest() == DIGEST, "Release hash mismatch")
    with tarfile.open(archive) as file:
        file.extractall(dest, filter="data")


def address(p, prompt):
    value = input(prompt).strip().lower()
    p.need(re.fullmatch(r"[a-z0-9_+-][a-z0-9._+-]{0,63}@[a-z0-9-]+(?:\.[a-z0-9-]+)+", value)
           and ".." not in value and ".@" not in value and len(value) <= 254, "Invalid address")
    return value


def configure(p):
    owner = address(p, "Existing owner's email (same as Google account): ")
    p.need(owner == address(p, "Repeat owner email: "), "Email mismatch")
    sender = address(p, "Proton SMTP sender: ")
    values = {"smtp-A": p.private_input("Dedicated Proton SMTP token: "),
              "google-client": p.private_input("Google web client ID: "),
              "google-A": p.private_input("Google web client secret: ")}
    for key, pattern in [("smtp-A", r"[!-~]{16,512}"),
                         ("google-client", r"[a-zA-Z0-9.-]+\.apps\.googleusercontent\.com"),
                         ("google-A", r"[a-zA-Z0-9._:=-]{16,512}")]:
        p.need(re.fullmatch(pattern, values[key]), "Invalid input for " + key)
        path = p.KEYS / key
        p.need(not path.is_symlink() and (not path.exists() or path.read_text() == values[key]),
               "Existing credential differs. Refusing overwrite.")
    for key, value in values.items():
        path = p.KEYS / key
        if not path.exists():
            with path.open("x") as f:
                f.write(value)
            path.chmod(0o444)
    return owner, sender


def manifest(p, tree):
    rt = tree / "deploy/server/runtime"
    cfg = (p.DIR / "site.cfg").read_text()
    p.need(cfg.count("proxy_read_timeout 6s;") == 1 and "limit_except GET" in cfg, "Unexpected proxy")
    proxy = tree / "origin.cfg"
    proxy.write_text(cfg.replace("proxy_read_timeout 6s;", "proxy_read_timeout 25s;"))
    proxy.chmod(0o444)
    overlay = tree / "login.json"
    overlay.write_text(json.dumps({"services": {
        "api": {"image": "cs-operator-login-api:" + REV},
        "web": {"image": "cs-operator-login-web:" + REV,
                "volumes": [str(proxy) + ":/etc/nginx/nginx.conf:ro"]}}}))
    return p.BASE + ["-f", rt / "compose.yaml", "-f", p.ROOT / "carrier.json", "-f", rt / "site.yaml",
                     "-f", p.DIR / "bridge.json", "-f", rt / "login.yaml", "-f", overlay]


def prepare(p, cmd):
    cfg = json.loads(p.run(cmd + ["config", "--format", "json"], True))
    for role, nets in [("api", {"identity", "edge"}), ("web", {"edge", "site_origin"}),
                       ("identity-relay", {"identity", "identity_out"})]:
        service = cfg["services"][role]
        p.need(not service.get("ports") and not service.get("privileged")
               and set(service["networks"]) == nets, "Unexpected network configuration")
    for name in ("edge", "identity", "site_origin"):
        p.need(cfg["networks"][name]["internal"], "External application network")
    p.run(cmd + ["build", "api", "web"])
    p.run(cmd + ["pull", "identity-relay"])
    p.run(cmd + ["up", "-d", "--no-deps", "--pull", "never", "identity-relay"])
    p.run(cmd + ["exec", "-T", "identity-relay", "nginx", "-t"])


def migrate(p, tree, owner, sender):
    subject = (p.ROOT / "operator").read_text().strip()
    digest = base64.urlsafe_b64encode(hashlib.sha256(owner.encode()).digest()).decode().rstrip("=")
    sql = f"\\set subject {subject}\n\\set address {owner}\n\\set sender {sender}\n\\set digest {digest}\nbegin;\n"
    if p.sql("select to_regclass('public.login_identities') is null") == "t":
        sql += (tree / "migrations/027_signin.sql").read_text()
    sql += "\n" + (tree / "deploy/server/runtime/owner.sql").read_text() + "\ncommit;\n"
    result = subprocess.run(p.OLD + ["exec", "-T", "-u", "postgres", "postgres", "psql",
                            "-XqAt", "-v", "ON_ERROR_STOP=1", "-d", "family"],
                            env=p.ENV, input=sql, text=True, capture_output=True)
    p.need(result.returncode == 0, "Owner migration refused. Check existing identity and mail profile.")


def verify(p):
    p.local_check()
    web = p.run(p.NEW + ["ps", "-q", "web"], True)
    ip = p.run(p.DOCKER + ["inspect", "-f",
               '{{(index .NetworkSettings.Networks "cs-operator_site_origin").IPAddress}}', web], True)
    ctx = ssl.create_default_context(cafile=str(p.DIR / "cert"))
    for path in ["auth/options", "operator/login"]:
        with socket.create_connection((ip, 443), timeout=5) as tcp, ctx.wrap_socket(tcp, server_hostname=p.HOST) as tls:
            method = "GET" if path == "auth/options" else "POST"
            tls.sendall((f"{method} /api/v1/{path} HTTP/1.1\r\nHost: {p.HOST}\r\nOrigin: https://{p.HOST}\r\n"
                         "X-CSRF: 1\r\nConnection: close\r\nContent-Length: 0\r\n\r\n").encode())
            result = http.client.HTTPResponse(tls)
            result.begin()
            if method == "GET":
                p.need(result.status == 200 and json.load(result) == {"email": True, "google": True},
                       "Login methods not configured")
            else:
                p.need(result.status == 404, "Legacy ticket endpoint still present")
    p.verify_public()


def restore(p, cmd):
    p.run(cmd + ["stop", "api"])
    p.sql("begin; delete from sessions; delete from flows; delete from mail_codes; delete from pilot_ticket; commit;")
    p.run(p.NEW + p.UPDATE)
    p.local_check()
    p.run(cmd + ["stop", "identity-relay"])
    print("Previous site restored. Additive database changes retained.")


def switch(p, tree, cmd, before, owner, sender):
    p.need(p.preflight() == before, "Operator changed")
    try:
        p.run(cmd + ["stop", "api"])
        p.run(cmd + ["run", "--rm", "-T", "--no-deps", "api", "/bin/api", "owner-checkpoint"])
        migrate(p, tree, owner, sender)
        p.run(cmd + p.UPDATE)
        verify(p)
        p.need(p.preflight() == before, "Operator changed")
    except BaseException:
        restore(p, cmd)
        raise
    print("Site updated. Verify owner email and Google sign-in before removing Access.")


def main():
    import fcntl

    if os.getuid() or sys.argv[1:] not in (["install"], ["rollback"]):
        raise SystemExit("Run as root with install or rollback")
    os.umask(0o077)
    p = previous()
    with (ROOT / "login.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        release = ROOT / ("login-" + REV)
        tree = release / ("call-secretary-saas-" + REV)
        if sys.argv[1] == "rollback":
            p.offline(p.identity())
            p.verify_public(private_only=True)
            return restore(p, manifest(p, tree))
        before = p.preflight()
        p.verify_public()
        if not release.exists():
            with tempfile.TemporaryDirectory(dir=ROOT) as temp:
                fetch(p, Path(temp))
                Path(temp).rename(release)
        owner, sender = configure(p)
        cmd = manifest(p, tree)
        prepare(p, cmd)
        switch(p, tree, cmd, before, owner, sender)


if __name__ == "__main__":
    def interrupted(*_):
        raise SystemExit("Connection closed")
    signal.signal(signal.SIGHUP, interrupted)
    signal.signal(signal.SIGTERM, interrupted)
    main()
