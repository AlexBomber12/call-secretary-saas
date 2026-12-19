import os, secrets, subprocess, sys, json
import http.client, ssl, threading, socketserver, socket, select, ipaddress
from contextlib import contextmanager
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1])
project = "family" + secrets.token_hex(6)
env = {
    k: os.environ[k]
    for k in (
        "SystemRoot",
        "PATH",
        "HOME",
        "USERPROFILE",
        "TEMP",
        "TMP",
        "APPDATA",
        "LOCALAPPDATA",
    )
    if k in os.environ
}
env.update(
    {
        k: secrets.token_hex(32)
        for k in [
            "PG_ADMIN",
            "CHECKPOINT_ADMIN",
            "CHECKPOINT_PASSWORD",
            "API_PASSWORD",
            "VOICE_PASSWORD",
            "CONTROL_KEY",
            "BOT_WEBHOOK",
        ]
    }
)


def run(*args, read=False):
    return subprocess.run(
        [
            "docker",
            "--context",
            "default",
            "compose",
            "--env-file",
            os.devnull,
            "-p",
            project,
            "-f",
            "compose.yaml",
            "--profile",
            "checks",
            *args,
        ],
        check=True,
        capture_output=read,
        env=env,
    ).stdout


@contextmanager
def local_site():
    # Linux Docker Engine can suppress port publication on internal bridges.
    # Route TLS bytes only to this project's web container. No network changes.
    cid = run("ps", "-q", "web", read=True).decode().strip()
    target = subprocess.check_output(
        [
            "docker",
            "--context",
            "default",
            "inspect",
            "--format",
            "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
            cid,
        ],
        env=env,
        text=True,
    ).strip()
    assert ipaddress.IPv4Address(target).is_private

    class Forward(socketserver.BaseRequestHandler):
        def handle(self):
            try:
                with socket.create_connection((target, 8443), timeout=10) as upstream:
                    self.request.settimeout(10)
                    peers = {self.request: upstream, upstream: self.request}
                    while ready := select.select(list(peers), [], [], 60)[0]:
                        for src in ready:
                            chunk = src.recv(65536)
                            if not chunk:
                                return
                            peers[src].sendall(chunk)
            except OSError:
                return

    cert = run("exec", "-T", "web", "cat", "/tmp/cert", read=True).decode()
    with socketserver.ThreadingTCPServer(("127.0.0.1", 8443), Forward) as server:
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            client = http.client.HTTPSConnection(
                "localhost",
                8443,
                timeout=8,
                context=ssl.create_default_context(cadata=cert),
            )
            try:
                client.request("GET", "/")
                response = client.getresponse()
                assert response.status == 200 and b"_app/" in response.read()
            finally:
                client.close()
            print("PASS loopback HTTPS with temporary certificate", flush=True)
            yield
        finally:
            server.shutdown()


def interactive():
    print("https://localhost:8443 · synthetic identities only")
    while True:
        action = input("verify or call or quit > ").strip()
        if action == "quit":
            break
        if action in ("verify", "call"):
            run(
                "run",
                "--rm",
                "--no-deps",
                "acceptance",
                "python3",
                "/checks/manual.py",
                action,
            )


assert sys.argv[1:] in [["test"], ["site"]]
spec = json.loads(run("config", "--format", "json", read=True))
assert all(n["internal"] for n in spec["networks"].values())
for name, s in spec["services"].items():
    assert (
        not s.get("privileged")
        and s.get("network_mode", "service:asterisk") == "service:asterisk"
    )
    assert all(
        v["type"] == "volume"
        and v["source"] in ("family", "spool", "ledger", "receipts")
        for v in s.get("volumes", [])
    )
    assert not s.get("ports")
run("build")
try:
    run(
        "up",
        "--no-build",
        "--pull",
        "never",
        "--wait",
        "api",
        "web",
        "voice",
        "asterisk",
    )
    if sys.argv[1] == "site":
        with local_site():
            interactive()
    else:
        run("run", "--rm", "--no-deps", "acceptance")
finally:
    run("down", "--volumes")
