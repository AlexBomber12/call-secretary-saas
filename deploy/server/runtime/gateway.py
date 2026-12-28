"""One dedicated PJSIP registration, no public control port or arbitrary CLI."""

import json
import os
import re
import signal
import subprocess as sp
import time
from pathlib import Path

ROOT = Path("/run/secrets")
LOGIN = "cs_gateway"


def matches(did, dest, to):
    if to.startswith("<") and to.endswith(">"):
        to = to[1:-1]
    uri = r"sip:" + re.escape(did) + r"@[a-zA-Z0-9.-]+(?::[0-9]+)?"
    return bool(
        re.fullmatch(uri + r";line=[a-zA-Z0-9._~-]+", dest) and re.fullmatch(uri, to)
    )


def idle(output):
    return {"0 active channels", "0 active calls"}.issubset(output.splitlines())


def inbound():
    if not (ROOT / "inbound").is_file():
        return None
    route = json.loads((ROOT / "inbound").read_text())
    if not re.fullmatch(r"\+390[0-9]{5,10}", route["did"]) or not re.fullmatch(
        r"[a-z0-9_-]{1,48}", route["ingress"]
    ):
        raise ValueError("invalid provisioned route")
    return route


def drain(rev):
    # Admission is already fenced by the committed database revision.
    deadline = time.monotonic() + 260
    while not idle(cli("core show channels count")):
        if time.monotonic() >= deadline:
            raise RuntimeError("drain deadline")
        query(
            f"update pilot_route set observed=clock_timestamp() where revision={rev} and not enabled"
        )
        time.sleep(0.5)


def withdraw(proc, rev):
    drain(rev)
    deadline = time.monotonic()
    cli("pjsip send unregister pilot")
    while time.monotonic() < deadline + 6:
        status = cli("pjsip show registrations")
        if re.search(
            r"(?m)^\s*pilot/sip:\S+\s+credential\s+(Unregistered|Stopped)\b", status
        ):
            stop(proc)
            return
        time.sleep(0.25)
    raise RuntimeError("withdrawal unconfirmed")


def render(host, port, user, password):
    if not (
        len(host) <= 253
        and all(
            re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,62}", s) for s in host.split(".")
        )
        and type(port) is int
        and 1 <= port <= 65535
        and re.fullmatch(r"[a-zA-Z0-9_.+-]{1,63}", user)
        and re.fullmatch(r"[a-zA-Z0-9_!@.+/-]{12,128}", password)
    ):
        raise ValueError("invalid carrier profile")
    return f"""[transport]
type=transport
protocol=udp
bind=0.0.0.0:5060
[credential]
type=auth
auth_type=userpass
username={user}
password={password}
[pilot]
type=endpoint
context=refuse
disallow=all
allow=ulaw
direct_media=no
dtmf_mode=rfc4733
[pilot]
type=registration
outbound_auth=credential
transport=transport
server_uri=sip:{host}:{port}
client_uri=sip:{user}@{host}
contact_user={user}
endpoint=pilot
line=yes
expiration=120
max_random_initial_delay=1
max_retries=0
auth_rejection_permanent=yes
"""


def query(sql):
    return sp.check_output(
        [
            "psql",
            "-XqAt",
            "-w",
            "-h",
            "/primary",
            "-U",
            LOGIN,
            "-d",
            "family",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            sql,
        ],
        timeout=3,
        text=True,
        stderr=sp.DEVNULL,
    ).strip()


def cli(command):
    return sp.check_output(
        ["asterisk", "-rx", command], timeout=3, text=True, stderr=sp.DEVNULL
    )


def stop(p):
    if p is None:
        return
    if p.poll() is not None:
        raise RuntimeError("unexpected gateway exit")
    cli("core stop gracefully")
    if p.wait(timeout=12) != 0:
        raise RuntimeError("unconfirmed stop")


def registration(output):
    statuses = re.findall(
        r"(?m)^[ \t]*pilot/sip:\S+[ \t]+credential[ \t]+(Registered|Unregistered|Rejected)\b",
        output,
    )
    return statuses[0] if len(statuses) == 1 else None


def run():
    import fcntl

    os.umask(0o077)
    with Path("/ownership/controller").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        supervise()


def launch(config, rev, receiving):
    if receiving:
        Path("/tmp/revision").write_text(str(rev))
    Path("/tmp/pilot.conf").write_text(config)
    return sp.Popen(["asterisk", "-f", "-q"], stdout=sp.DEVNULL, stderr=sp.DEVNULL)


def continuous_config(config):
    config = config.replace("allow=ulaw\n", "allow=ulaw,alaw\n")
    config = config.replace(
        "direct_media=no",
        "direct_media=no\nrtp_symmetric=yes\nforce_rport=yes\nrewrite_contact=yes",
    )
    config = config.replace(
        "max_retries=0", "max_retries=3\nretry_interval=10\nforbidden_retry_interval=0"
    )
    return config


def continuous(config, route):
    import uuid

    pin = str(uuid.UUID(route["assignment"]))

    def start(revision):
        try:
            candidate = config
            if "carrier" in route:
                name = query(
                    f"select handle from carrier_account where revision={revision}"
                )
                if name != "default":
                    import sys

                    sys.path.insert(0, "/opt")
                    from inventory import select_sip

                    entry = select_sip(ROOT / "sip", name, route["ingress"])
                    user = entry["username"]
                    candidate = render(
                        entry["registrar"], entry["port"], user, entry["password"]
                    ).replace(
                        "contact_user=" + user + "\n",
                        "contact_user=" + route["did"] + "\n",
                    )
        except (ValueError, TypeError, KeyError, OSError):
            return None
        return launch(continuous_config(candidate), revision, True)

    # Keep one contact. PJSIP renews it. Never replay a pending start or a
    # rejected credential. A confirmed revision survives a temporary outage.
    proc = current = None
    state = "off"
    deadline = retry = failures = 0
    eligible = f"""inbound_assignment='{pin}' and exists
        (select from incoming_ready where id=inbound_assignment)"""
    ready = "heartbeat>clock_timestamp()-interval '8 seconds'"
    try:
        while True:
            row = query(f"""select revision,enabled,coalesce({ready},false),
                    coalesce(confirmed_revision=revision and applied=revision,false),
                    coalesce(({eligible}),false) from pilot_route""")
            value, on, voice, confirmed, assigned = row.split("|")
            rev = int(value)
            if rev != current:
                if proc:
                    withdraw(proc, rev)
                    proc = None
                retry = failures = 0
                state = "off" if on == "f" else "blocked"
                if (
                    on == assigned == voice == "t"
                    and current is not None
                    and rev == current + 1
                    and query(f"""update pilot_route set applied={rev},status='starting',observed=clock_timestamp()
                        where revision={rev} and enabled and applied={current} and status='off'
                        and issued>clock_timestamp()-interval '20 seconds'
                        and {ready} and {eligible} returning revision""")
                    == value
                ):
                    proc = start(rev)
                    deadline = time.monotonic() + 60
                    state = "starting" if proc else "failed"
                current = rev
            if on == "t":
                if voice != "t" and assigned == confirmed == "t":
                    state = "starting"
                    if proc:
                        query(
                            f"update pilot_route set status='starting' where revision={rev}"
                        )
                        withdraw(proc, rev)
                        proc = None
                elif assigned != "t":
                    if proc:
                        withdraw(proc, rev)
                        proc = None
                    state = "blocked"
                elif confirmed == "t" and not proc and time.monotonic() >= retry:
                    state = "starting"
                    if (
                        voice == "t"
                        and query(f"""update pilot_route set status='starting', observed=clock_timestamp()
                         where revision={rev} and enabled and applied=revision and confirmed_revision=revision
                         and {ready} and {eligible} returning revision""")
                        == value
                    ):
                        proc = start(rev)
                        if not proc:
                            state = "failed"
                        deadline = time.monotonic() + 60
            if proc:
                if proc.poll() is not None:
                    raise RuntimeError("gateway exited")
                try:
                    status = registration(cli("pjsip show registrations"))
                except sp.CalledProcessError:
                    status = None
                if status == "Registered":
                    state = "registered"
                    failures = 0
                    deadline = time.monotonic() + 60
                elif status == "Rejected" or time.monotonic() >= deadline:
                    state = "failed"
                    if status != "Rejected" and confirmed == "t":
                        failures += 1
                        retry = time.monotonic() + min(300, 10 * 2 ** min(failures, 5))
                        state = "starting"
                    else:
                        query(
                            f"update pilot_route set confirmed_revision=null where revision={rev}"
                        )
                    query(
                        f"update pilot_route set status='{state}' where revision={rev}"
                    )
                    drain(rev)
                    stop(proc)
                    proc = None
                else:
                    state = "starting"
            if not proc:
                Path("/tmp/pilot.conf").unlink(missing_ok=True)
            latch = {
                "registered": "revision",
                "off": "null",
                "blocked": "null",
                "failed": "null",
            }.get(state, "confirmed_revision")
            query(f"""update pilot_route set applied={rev}, status='{state}',
                confirmed_revision={latch}, observed=clock_timestamp() where revision={rev}""")
            time.sleep(1)
    finally:
        if proc and proc.poll() is None:
            stop(proc)


def supervise():
    global LOGIN
    import uuid

    route = inbound()
    if route and "carrier" in route:
        if route.get("continuous") is not True:
            raise ValueError("invalid carrier route")
        LOGIN = "gate_" + uuid.UUID(route["assignment"]).hex
    pw = (ROOT / "cs_gateway").read_text()
    if not re.fullmatch("[a-f0-9]{64}", pw):
        raise ValueError("invalid credential")
    path = Path("/tmp/pgpass")
    path.write_text(f"*:*:family:{LOGIN}:{pw}\n")
    os.environ["PGPASSFILE"] = str(path)
    config = render(
        (ROOT / "registrar").read_text(),
        int((ROOT / "port").read_text()),
        (ROOT / "username").read_text(),
        (ROOT / "password").read_text(),
    )
    if route:
        config = config.replace(
            "contact_user=" + (ROOT / "username").read_text() + "\n",
            "contact_user=" + route["did"] + "\n",
        )
        Path("/tmp/receive.inc").write_text(
            Path("/opt/receive.inc").read_text().replace("@DID@", route["did"])
        )
    if route and route.get("continuous") is True:
        return continuous(config, route)
    proc = None
    current = None
    state = "off"
    try:
        while True:
            row = query(
                "select revision,enabled,coalesce(issued>clock_timestamp()-interval '20 seconds',false),coalesce(heartbeat>clock_timestamp()-interval '8 seconds',false) from pilot_route"
            )
            rev, on, fresh, voice = row.split("|")
            rev = int(rev)
            if current != rev:
                if route and proc and state == "registered":
                    withdraw(proc, rev)
                else:
                    stop(proc)
                proc = None
                state = "off"
                if on == "t":
                    # Never replay a start after restart, stale command or lost ownership.
                    state = "blocked"
                    if (
                        current is not None
                        and fresh == voice == "t"
                        and rev == current + 1
                        and query(f"""update pilot_route set applied={rev},status='starting',observed=clock_timestamp()
                          where revision={rev} and enabled and applied={current} and status='off'
                          and issued>clock_timestamp()-interval '20 seconds'
                          and heartbeat>clock_timestamp()-interval '8 seconds' returning revision""")
                        == str(rev)
                    ):
                        proc = launch(config, rev, bool(route))
                        deadline = time.monotonic() + 14
                        state = "starting"
                current = rev
            if proc:
                if proc.poll() is not None:
                    raise RuntimeError("gateway exited")
                try:
                    output = cli("pjsip show registrations")
                except sp.CalledProcessError:
                    output = ""
                status = registration(output)
                if (
                    voice == "f"
                    or status == "Rejected"
                    or (
                        status != "Registered"
                        and (state == "registered" or time.monotonic() > deadline)
                    )
                ):
                    stop(proc)
                    proc = None
                    state = "failed"
                elif status == "Registered":
                    state = "registered"
            if proc is None:
                Path("/tmp/pilot.conf").unlink(missing_ok=True)
            query(
                f"update pilot_route set applied={rev},status='{state}',observed=clock_timestamp() where revision={rev}"
            )
            time.sleep(1)
    finally:
        if proc and proc.poll() is None:
            stop(proc)


if __name__ == "__main__":

    def shutdown(*_):
        raise SystemExit

    signal.signal(signal.SIGTERM, shutdown)
    run()
