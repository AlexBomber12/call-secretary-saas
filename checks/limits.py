"""Exercise wall-clock expiry against actual Rust tasks, no accelerated time."""

import socket, struct, sys, os, time, uuid, requests, subprocess

assert os.environ["VM_ONLY"] == "ramfs" and os.listdir("/sys/class/net") == ["lo"]
sys.path.insert(0, "/gateway")
from control import send


def connect(i):
    cid = uuid.uuid4()
    send(
        dict(
            id=str(cid),
            time=int(time.time() * 1000),
            ingress=f"line{i}",
            did=f"+39060000{i}",
        )
    )
    sock = socket.create_connection(("voice", 9092), timeout=310)
    sock.sendall(bytes([1, 0, 16]) + cid.bytes)
    return sock, cid


def count(cid):
    q = f"select count(*) from slots s join usage_events e using(id) join calls c using(id) where s.id='{cid}' and c.outcome='partial' and s.state='closed' and s.hold=0"
    return int(subprocess.check_output(["psql", "-XAt", "-c", q]))


requests.post("http://peer:8000/scenario/keep").raise_for_status()
start = time.monotonic()
long, cid = connect(1)
time.sleep(0.5)
idle_start = time.monotonic()
idle, iid = connect(2)
idle.settimeout(24)
assert idle.recv(1) == b""
elapsed = time.monotonic() - idle_start
assert 19 <= elapsed <= 23
time.sleep(1)
assert count(iid) == 1
print("PASS idle cap", elapsed)
assert long.recv(1) == b""
elapsed = time.monotonic() - start
assert 299 <= elapsed < 302
time.sleep(1)
assert count(cid) == 1
print("PASS duration cap", elapsed)
