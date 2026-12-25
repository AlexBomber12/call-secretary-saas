"""Upgrade the existing operator in place. Never start, stop or configure a carrier."""
import getpass
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import subprocess as sp
import sys
import tarfile
import time
import urllib.parse
import urllib.request

# Keep the pinned release and its rollback tied to their original host.
HOST = "calls.alexbomber.com"
PATHS = ("/admin", "/pilot", "/api/v1/admin", "/api/v1/operator")
PIN = "fc418b04ed7928ba82ebf864d29aaec9321e56c3"
DIGEST = "c6cd73b08d65a3797fa3acf047831947833877eb523ecdd25631fa1b0091bc53"
PREVIOUS = "db910a0efe4ec341acc83cd06a865d0e841b68bc"
ROOT = Path("/opt/cs-operator")
KEYS = ROOT / "keys"
DIR = ROOT / "site-v1"
TREE = DIR / ("call-secretary-saas-" + PIN)
RT = TREE / "deploy/server/runtime"
ENV = dict(PATH="/usr/sbin:/usr/bin:/sbin:/bin", HOME="/root",
           PILOT_KEYS=str(KEYS), PILOT_ORIGIN="https://" + HOST)
DOCKER = ["docker", "--context", "default"]
BASE = DOCKER + ["compose", "--env-file", "/dev/null", "-p", "cs-operator"]
OLD = BASE + ["-f", ROOT / ("call-secretary-saas-" + PREVIOUS) / "deploy/server/runtime/compose.yaml",
              "-f", ROOT / "carrier.json"]
NEW = BASE + ["-f", RT / "compose.yaml", "-f", ROOT / "carrier.json",
              "-f", RT / "site.yaml", "-f", DIR / "bridge.json"]
UPDATE = ["up", "-d", "--no-deps", "--no-build", "--pull", "never", "api", "web"]
IMAGE = "cloudflare/cloudflared@sha256:1984c699f48667554b8249e4f4953bf3d217ec20a9f6974a3770fb79712087e4"
NAME = "call-secretary-site"


def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def run(args, capture=False, old=False):
    env = ENV | ({"PILOT_ORIGIN": "https://localhost:18443"} if old else {})
    r = sp.run(args, env=env, text=True, check=True, capture_output=capture)
    return r.stdout.strip() if capture else None


def sql(query):
    return run(OLD + ["exec", "-T", "-u", "postgres", "postgres", "psql", "-XqAt",
                      "-v", "ON_ERROR_STOP=1", "-d", "family", "-c", query], True, True)


def offline(state):
    need(re.fullmatch(r"\d+\|f\|off", state), "Line is not confirmed off. No carrier operations permitted.")


def identity():
    return sql("select revision,enabled,status from pilot_route where applied=revision "
               "and observed>clock_timestamp()-interval '10 seconds' "
               "and heartbeat>clock_timestamp()-interval '8 seconds'")


def preflight():
    for path in [ROOT, KEYS, DIR]:
        need(path.is_dir() and not path.is_symlink() and path.stat().st_uid == 0
             and path.stat().st_mode & 0o077 == 0, "Insecure or absent operator directory")
    need((ROOT / "prepared").is_file() and Path(OLD[-3]).is_file(), "Expected operator release not found")
    need(json.loads((ROOT / "carrier.json").read_text()) == {"networks": {"carrier": {"internal": False}}},
         "Unexpected network overlay")
    subject = (ROOT / "operator").read_text().strip()
    need(re.fullmatch("[a-z0-9][a-z0-9_.-]{2,62}", subject), "Invalid local operator")
    for role in ["web", "api", "postgres", "witness", "voice", "asterisk"]:
        cid = run(OLD + ["ps", "-q", role], True, True)
        need(re.fullmatch("[a-f0-9]{12,64}", cid), "Missing operator service: " + role)
        name = run(DOCKER + ["inspect", "-f", "{{.Name}}", cid], True)
        need(name == "/cs-operator-" + role + "-1", "Unexpected service identity")
    need(sql("select count(*) from accounts where admin and not disabled and issuer='local:operator' and sub='" +
             subject + "'") == "1", "Local owner not initialized")
    state = identity()
    offline(state)
    return state


def application(email, host=HOST):
    return {"name": host + " administration", "type": "self_hosted",
            "domain": host + "/admin", "session_duration": "8h", "app_launcher_visible": False,
            "destinations": [{"type": "public", "uri": host + p} for p in PATHS],
            "policies": [{"name": host + " owner", "precedence": 1, "decision": "allow",
                          "include": [{"email": {"email": email}}]}]}


def verify_access(app, policies, owner):
    need(app["type"] == "self_hosted" and len(app["destinations"]) == len(PATHS)
         and all(x.get("type") == "public" for x in app["destinations"])
         and {x["uri"] for x in app["destinations"]} ==
         {HOST + p for p in PATHS} and not any(x.get("overrides") for x in app["destinations"]),
         "Wrong Access paths")
    need(len(policies) == 1 and policies[0]["decision"] == "allow" and
         policies[0]["include"] == [{"email": {"email": owner}}], "Owner policy not verified")


def tunnel_config(host=HOST):
    return {"ingress": [{"hostname": host, "service": "https://site-origin:443",
                         "originRequest": {"httpHostHeader": host, "originServerName": host,
                                           "caPool": "/etc/site.crt"}},
                        {"service": "http_status:404"}]}


def preview():
    """Offline only. Does not read the previous tunnel, certificates or account."""
    host = "hellofor.me"
    return {"zone": host, "callback": "https://" + host + "/api/v1/auth/callback",
            "access": application("owner@example.invalid",host),
            "tunnel": tunnel_config(host)}


def bridge():
    connector = {
        "image": IMAGE, "restart": "unless-stopped", "read_only": True, "cap_drop": ["ALL"],
        "security_opt": ["no-new-privileges:true"], "networks": ["outside", "site_origin"],
        "command": ["tunnel", "--no-autoupdate", "run", "--token-file", "/run/secrets/connector"],
        "secrets": ["connector", {"source": "cert", "target": "/etc/site.crt"}],
    }
    return {
        "services": {
            "api": {"image": "cs-operator-site-api:" + PIN},
            "web": {"image": "cs-operator-site-web:" + PIN,
                    "volumes": [str(DIR / "site.cfg") + ":/etc/nginx/nginx.conf:ro"],
                    "networks": {"site_origin": {"aliases": ["site-origin"]}}},
            "site-tunnel": connector,
        },
        "networks": {"site_origin": {"internal": True}, "outside": {"internal": False}},
        "secrets": {k: {"file": str(DIR / k)} for k in ["tls", "cert", "connector"]},
    }


def prepare(archive):
    need(hashlib.sha256(archive.read_bytes()).hexdigest() == DIGEST, "Archive mismatch")
    if not TREE.exists():
        with tarfile.open(archive) as f:
            f.extractall(DIR, filter="data")
    for name in ("vault-root", "site-proof"):
        path = KEYS / name
        if not path.exists():
            path.write_bytes(secrets.token_bytes(32) if name == "vault-root" else secrets.token_hex(32).encode())
            path.chmod(0o444)
    if not (DIR / "cert").exists():
        run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
             "-nodes", "-days", "365", "-subj", "/CN=" + HOST, "-addext", "subjectAltName=DNS:" + HOST,
             "-keyout", DIR / "tls", "-out", DIR / "cert"])
        for k in ["cert", "tls"]:
            (DIR / k).chmod(0o444)
    cfg = (RT / "site.cfg").read_text()
    marker = "        location /api/v1/ {"
    need(cfg.count(marker) == 1, "Unexpected proxy")
    # Reject alternate spellings before forwarding. Only status is exposed for the pilot.
    (DIR / "site.cfg").unlink(missing_ok=True)
    (DIR / "site.cfg").write_text(cfg.replace(marker, r"""        if ($request_uri ~ "^[^?]*(%|//|/\.)") { return 400; }
        location = /api/v1/admin/pilot {
            limit_except GET { deny all; }
            set $backend api;
            proxy_pass http://$backend:8080;
            proxy_set_header Host $http_host;
        }
""" + marker))
    (DIR / "site.cfg").chmod(0o444)
    (DIR / "bridge.json").write_text(json.dumps(bridge()))
    spec = json.loads(run(NEW + ["config", "--format", "json"], True))
    for k, nets in {"web": {"edge", "site_origin"}, "api": {"edge"},
                    "site-tunnel": {"outside", "site_origin"}}.items():
        s = spec["services"][k]
        need(not s.get("ports") and not s.get("privileged") and set(s["networks"]) == nets, "Unexpected exposure")
    run(NEW + ["build", "api", "web"])
    run(DOCKER + ["pull", IMAGE])


def local_check():
    web = run(NEW + ["ps", "-q", "web"], True)
    ip = run(DOCKER + ["inspect", "-f", '{{(index .NetworkSettings.Networks "cs-operator_site_origin").IPAddress}}', web], True)
    ctx = ssl.create_default_context(cafile=str(DIR / "cert"))
    for path, method, status in [("/", "GET", 200), ("/admin", "GET", 200),
                                 ("/api/v1/admin/pilot", "GET", 401), ("/api/v1/admin/pilot", "POST", 403),
                                 ("/api/v1/me", "GET", 401), ("/api/v1/admin/members", "GET", 401)]:
        for i in range(25):
            try:
                with socket.create_connection((ip, 443), timeout=4) as tcp, ctx.wrap_socket(tcp, server_hostname=HOST) as tls:
                    tls.sendall(f"{method} {path} HTTP/1.1\r\nHost: {HOST}\r\nConnection: close\r\nContent-Length: 0\r\n\r\n".encode())
                    result = http.client.HTTPResponse(tls)
                    result.begin()
                    if result.status == status:
                        break
            except OSError:
                pass
            time.sleep(1)
        else:
            raise RuntimeError("Origin check failed: " + path)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def api_client(token):
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def request(path, method="GET", body=None):
        req = urllib.request.Request("https://api.cloudflare.com/client/v4" + path,
            data=json.dumps(body).encode() if body is not None else None, method=method,
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        try:
            with client.open(req, timeout=25) as response:
                data = json.load(response)
        except urllib.error.HTTPError as error:
            raise RuntimeError(f"Cloudflare {method} {path.split('?')[0]} HTTP {error.code}") from None
        need(data.get("success"), "Cloudflare refused operation")
        return data["result"]
    return request


def persist(data):
    tmp = DIR / "pending"
    tmp.write_text(json.dumps(data))
    tmp.replace(DIR / "cloud.json")


def private_input(prompt):
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt).strip()


def access(cf, prefix, state, email):
    apps = prefix + "/access/apps"
    for page in range(1, 101):
        batch = cf(apps + f"?per_page=50&page={page}")
        for item in batch:
            if item["id"] == state.get("app"):
                continue
            domains = [item.get("domain", "")] + [d.get("uri", "") for d in item.get("destinations", [])]
            need(not any(d.split("/")[0].lower() == HOST for d in domains if d), "Existing Access route refused")
        if len(batch) < 50:
            break
    else:
        raise RuntimeError("Incomplete Access inventory")
    if not state.get("app"):
        app = cf(apps, "POST", application(email))
        state["app"] = app["id"]
        persist(state)
    app = apps + "/" + state["app"]
    verify_access(cf(app), cf(app + "/policies"), email)


def connect(cf, prefix, state):
    tunnels = prefix + "/cfd_tunnel"
    if not state.get("tunnel"):
        need(not cf(tunnels + "?is_deleted=false&name=" + NAME), "Existing tunnel refused")
        site = cf(tunnels, "POST", {"name": NAME, "config_src": "cloudflare"})
        state["tunnel"] = site["id"]
        persist(state)
    tunnel = tunnels + "/" + state["tunnel"]
    need(cf(tunnel)["name"] == NAME, "Wrong tunnel")
    cf(tunnel + "/configurations", "PUT", {"config": tunnel_config()})
    config = cf(tunnel + "/configurations")["config"]["ingress"]
    need(len(config) == 2 and config[0]["hostname"] == HOST and
         config[0]["service"] == "https://site-origin:443" and config[1]["service"] == "http_status:404" and
         not config[0]["originRequest"].get("noTLSVerify") and
         config[0]["originRequest"]["caPool"] == "/etc/site.crt", "Tunnel configuration mismatch")
    secret = cf(tunnel + "/token")
    need(isinstance(secret, str) and secret.startswith("eyJ"), "Tunnel token unavailable")
    tmp = DIR / "connector.new"
    tmp.write_text(secret)
    tmp.chmod(0o444)
    tmp.replace(DIR / "connector")
    run(NEW + ["up", "-d", "--no-deps", "--force-recreate", "--pull", "never", "site-tunnel"])
    for _ in range(24):
        if cf(tunnel)["status"] == "healthy":
            return
        time.sleep(3)
    raise RuntimeError("Tunnel did not become healthy")


def verify_public(private_only=False):
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    client.addheaders = [("User-Agent", "Call-Secretary-Deployment/1.0"), ("Accept", "text/html")]
    for path in ["/", "/admin", "/pilot", "/api/v1/admin/members", "/api/v1/admin/pilot", "/api/v1/operator/login"]:
        if private_only and path == "/":
            continue
        for _ in range(3 if private_only else 20):
            try:
                with client.open("https://" + HOST + path, timeout=6) as result:
                    need(path == "/", "Private route not challenged by Access")
                    if result.status == 200 and b"<html" in result.read(8192).lower():
                        break
            except urllib.error.HTTPError as e:
                location = urllib.parse.urlsplit(e.headers.get("location", ""))
                e.close()
                if path != "/" and e.code in (302, 303, 307) and location.scheme == "https" and (
                        location.hostname or "").endswith(".cloudflareaccess.com"):
                    break
                if private_only and e.code in (502,503,530):
                    raise RuntimeError("Missing Cloudflare Access challenge: " + path)
            except OSError:
                pass
            time.sleep(3)
        else:
            raise RuntimeError("Public verification failed: " + path)


def rollback():
    if (DIR / "connecting").exists():
        run(NEW + ["stop", "site-tunnel"])
        (DIR / "connecting").unlink()
    run(OLD + UPDATE, old=True)
    previous = DIR / "standalone"
    if previous.exists():
        cid = previous.read_text()
        need(re.fullmatch("[a-f0-9]{64}", cid), "Invalid standalone ID")
        run(DOCKER + ["start", cid])
        previous.unlink()
    print("Private operator restored. Cloudflare objects and volumes retained.")


def ticket():
    run([sys.executable, "-IB", RT / "provision.py", "ticket", (ROOT / "operator").read_text().strip()])


def publish(archive):
    state = json.loads((DIR / "cloud.json").read_text()) if (DIR / "cloud.json").exists() else {}
    before = preflight()
    prepare(archive)
    need(preflight() == before, "Operator changed during build")
    print("Enter your own Cloudflare login email for the Access allowlist.")
    owner = private_input("Owner email (hidden): ").lower()
    need(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", owner) and
         owner == private_input("Repeat owner email: ").lower(), "Emails do not match")
    cf = api_client(private_input("Temporary Cloudflare API token (hidden): "))
    zones = cf("/zones?name=alexbomber.com")
    need(len(zones) == 1 and zones[0]["name"] == "alexbomber.com" and zones[0]["status"] == "active",
         "Zone not available")
    zone = zones[0]
    prefix = "/accounts/" + zone["account"]["id"]
    dns = "/zones/" + zone["id"] + "/dns_records"
    records = cf(dns + "?name=" + HOST)
    need(not records or (len(records) == 1 and records[0]["id"] == state.get("dns") and
         records[0]["content"] == state["tunnel"] + ".cfargotunnel.com" and
         records[0]["type"] == "CNAME" and records[0]["proxied"]), "DNS name already in use")
    access(cf, prefix, state, owner)
    print("Verified owner-only Access policy and all four destinations.")
    need(preflight() == before, "Operator changed before upgrade")
    try:
        run(NEW + UPDATE)
        local_check()
        need(preflight() == before, "Unexpected line state")
        (DIR / "connecting").touch()
        connect(cf, prefix, state)
        access(cf, prefix, state, owner)
        if not records:
            need(not cf(dns + "?name=" + HOST), "DNS name now occupied")
            record = cf(dns, "POST", {"type": "CNAME", "name": HOST, "proxied": True, "ttl": 1,
                                      "content": state["tunnel"] + ".cfargotunnel.com"})
            state["dns"] = record["id"]
            persist(state)
        verify_public()
        need(preflight() == before, "Line state changed")
    except BaseException:
        print("Withdrawing connector and restoring private web and API.")
        rollback()
        raise
    print("Site ready. Revoke the temporary Cloudflare API token now.")
    print("Open https://" + HOST + "/admin and complete Cloudflare Access.")
    input("When the administrator code form appears, press Enter here: ")
    print("Private one-use code (3 minutes). Never share:")
    ticket()


def standalone():
    token = DIR / "connector"
    need(token.is_file() and not token.is_symlink() and token.stat().st_uid == 0
         and token.stat().st_size > 0, "Missing connector file")
    need(not run(DOCKER + ["ps", "-q", "--filter", "label=com.docker.compose.project=cs-operator",
                                      "--filter", "label=com.docker.compose.service=site-tunnel"], True),
         "A managed connector is already running")
    fmt = ('[{{json .Id}},{{json .Config.Image}},{{json .State.Running}},{{json .Mounts}},'
           '{{json .HostConfig.RestartPolicy.Name}},{{json .NetworkSettings.Networks}},'
           '{{json .Config.Cmd}}]')
    data = run(DOCKER + ["inspect", "--type", "container", "-f", fmt, "cs-site-cloudflared"], True)
    cid = check_connector(json.loads(data))
    pid = int(run(DOCKER + ["inspect", "-f", "{{.State.Pid}}", cid], True))
    need(pid > 0 and token.samefile(f"/proc/{pid}/root/run/secrets/connector"), "Connector file changed")
    return cid


def check_connector(data):
    cid, image, running, mounts, policy, networks, command = data
    need(re.fullmatch("[a-f0-9]{64}", cid) and image == IMAGE and running is True
         and policy == "unless-stopped" and list(networks) == ["cs-site-tunnel-egress"]
         and command == bridge()["services"]["site-tunnel"]["command"]
         and len(mounts) == 1 and mounts[0]["Source"] == str(DIR / "connector")
         and mounts[0]["Destination"] == "/run/secrets/connector" and not mounts[0]["RW"],
         "Wrong standalone connector")
    return cid


def manual(archive):
    need(not (DIR / "connecting").exists() and not (DIR / "standalone").exists(),
         "Existing cutover. Use ticket or rollback.")
    cid = standalone()
    verify_public(private_only=True)
    before = preflight()
    prepare(archive)
    verify_public(private_only=True)
    need(preflight() == before and standalone() == cid, "Site or line changed")
    try:
        (DIR / "standalone").write_text(cid)
        run(DOCKER + ["stop", cid])
        run(NEW + UPDATE)
        local_check()
        need(preflight() == before, "Line state changed")
        (DIR / "connecting").touch()
        run(NEW + ["up", "-d", "--no-deps", "--force-recreate", "--pull", "never", "site-tunnel"])
        verify_public()
        need(preflight() == before, "Line state changed")
    except BaseException:
        rollback()
        raise
    print("Site ready. Open https://" + HOST + "/admin and complete Cloudflare Access.")
    input("When the administrator code form appears, press Enter here: ")
    print("Private one-use code (3 minutes). Never share:")
    ticket()


def main():
    if sys.argv[1:] == ["preview"]:
        print(json.dumps(preview(), indent=2))
        return
    import fcntl
    import signal
    def disconnected(*_):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        raise SystemExit("SSH disconnected")
    signal.signal(signal.SIGHUP, disconnected)
    os.umask(0o077)
    need(os.geteuid() == 0 and socket.gethostname().split(".")[0].lower() == "server"
         and sys.stdin.isatty() and sys.stdout.isatty() and sys.version_info >= (3, 12),
         "Use an interactive root terminal on SERVER with Python 3.12+")
    need(ROOT.is_dir() and not ROOT.is_symlink() and ROOT.stat().st_uid == 0 and
         ROOT.stat().st_mode & 0o077 == 0, "Original operator installation required")
    DIR.mkdir(mode=0o700, exist_ok=True)
    need(not DIR.is_symlink() and DIR.stat().st_uid == 0 and DIR.stat().st_mode & 0o077 == 0,
         "Unsafe site directory")
    with (ROOT / "site.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if sys.argv[1:] == ["rollback"]:
            rollback()
        elif sys.argv[1:] == ["ticket"]:
            local_check()
            ticket()
        elif len(sys.argv) == 3 and sys.argv[1] == "manual":
            manual(Path(sys.argv[2]))
        elif len(sys.argv) == 3 and sys.argv[1] == "publish":
            publish(Path(sys.argv[2]))
        else:
            raise RuntimeError("Use manual ARCHIVE, publish ARCHIVE, ticket or rollback")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as err:
        sys.exit(str(err))
    except Exception as err:
        sys.exit("Stopped: " + type(err).__name__ + ". Review local service status.")
