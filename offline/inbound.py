"""T04/T06/T16 rehearsal on internal Compose networks only."""

import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from product_stack import validate


def validate_lab(spec, project):
    """Extend the product lab's network and mount checks to its browser."""
    services = dict(spec["services"])
    browser = services.pop("browser")
    validate(dict(spec, services=services))
    if set(browser.get("networks", {})) != {"default"} or any(
        browser.get(k)
        for k in (
            "privileged",
            "ports",
            "devices",
            "pid",
            "ipc",
            "network_mode",
            "cap_add",
            "secrets",
            "configs",
            "extra_hosts",
            "volumes",
        )
    ):
        raise ValueError("untrusted browser")
    for kind in ("networks", "volumes"):
        for key, obj in spec[kind].items():
            if obj.get("name") != project + "_" + key or obj.get("driver_opts"):
                raise ValueError("expected private project resources")
    for name, target in (
        ("asterisk", "registered-lab"),
        ("peer", "dialogue-lab"),
        ("browser", "pilotbrowser"),
    ):
        if spec["services"][name]["build"]["target"] != target:
            raise ValueError("unexpected lab target")


def idle(output):
    return (
        "0 active channels" in output.splitlines()
        and "0 active calls" in output.splitlines()
    )


def withdrawn(before, after, status):
    initial = before.splitlines()
    current = after.splitlines()
    if not initial or any(row != "pilot001 line1 A 120" for row in initial):
        return False
    return (
        len(current) > len(initial)
        and current[: len(initial)] == initial
        and current[-1] == "pilot001 line1 A 0"
        and bool(
            re.search(
                r"(?m)^\s*pilot/sip:127\.0\.0\.1:5070\s+.*\b(?:Unregistered|Stopped)\b",
                status,
            )
        )
    )


def exercise(run):
    deadline = time.monotonic() + 120

    def remaining():
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise TimeoutError("route deadline")
        return seconds

    def gateway(*args):
        return (
            run("exec", "-T", "asterisk", *args, read=True, timeout=remaining())
            .decode()
            .strip()
        )

    def cli(command):
        return gateway("asterisk", "-rx", command)

    def receipts():
        return gateway("cat", "/tmp/registrar-confirmed")

    for _ in range(30):
        contact = gateway(
            "sh",
            "-c",
            "if test -f /tmp/loopback-contact; then cat /tmp/loopback-contact; fi",
        )
        if contact:
            break
        time.sleep(0.4)
    assert re.fullmatch(
        r"<sip:\+390600001@127\.0\.0\.1:5060;line=[A-Za-z0-9._~-]+>", contact
    )
    assert receipts().endswith(" 120")
    assert re.search(r"\bRegistered\b", cli("pjsip show registrations"))

    def handset(phase):
        run(
            "run",
            "--rm",
            "--no-deps",
            "-T",
            "acceptance",
            "python3",
            "-Bu",
            "/checks/registered_call.py",
            phase,
            data=contact[1:-1].encode(),
            timeout=remaining(),
        )

    def switch(action):
        gateway("python3", "-B", "/gateway/registered.py", action)

    handset("closed")
    switch("arm")
    with ThreadPoolExecutor(1) as pool:
        active = pool.submit(handset, "run")
        # No pause or synthetic trigger on the product. Observe the second model connection.
        while not active.done():
            started = run(
                "exec",
                "-T",
                "peer",
                "python3",
                "-c",
                "import urllib.request as u;print(u.urlopen('http://127.0.0.1:8000/voice-starts',timeout=2).read().decode())",
                read=True,
                timeout=remaining(),
            )
            if started.strip() == b"2":
                break
            time.sleep(0.25)
        else:
            active.result()
            raise AssertionError("missed active call")
        assert "1 active channel" in cli("core show channels count").splitlines()
        start = time.monotonic()
        deadline = start + 300
        switch("drain")
        handset("overlap")
        assert "1 active channel" in cli("core show channels count").splitlines()
        active.result(timeout=remaining())
    handset("drained")
    while not idle(cli("core show channels count")):
        time.sleep(0.25)
    before = receipts()
    cli("pjsip send unregister pilot")
    for _ in range(30):
        status = cli("pjsip show registrations")
        if withdrawn(before, receipts(), status):
            break
        time.sleep(0.3)
    else:
        raise AssertionError("missing correlated unregister evidence")
    run("stop", "asterisk", timeout=remaining())
    assert not run("ps", "-q", "asterisk", read=True, timeout=remaining()).strip()
    duration = time.monotonic() - start
    assert duration < 300
    print(
        "PASS rollback during call, overlapping refusal and unregister in",
        round(duration, 2),
        "seconds",
        flush=True,
    )
    run("restart", "voice", "api", timeout=60)
    totals = run(
        "exec",
        "-T",
        "postgres",
        "psql",
        "-XqAt",
        "-U",
        "postgres",
        "-d",
        "family_test",
        "-c",
        "select (select count(*) from calls),(select count(*) from slots where state='closed'),"
        "(select count(*) from slots where state<>'closed'),(select count(*) from outbound_tasks),"
        "(select count(*) from calls c join slots s using(id,ws) where c.outcome='complete')",
        read=True,
        timeout=10,
    )
    assert totals.strip() == b"2|2|0|0|2", "unexpected extra or unfinished work"
    run(
        "run",
        "--rm",
        "--no-deps",
        "-T",
        "--entrypoint",
        "node",
        "browser",
        "--input-type=module",
        "-",
        data=Path("checks/inbound.mjs").read_bytes(),
        timeout=80,
    )
