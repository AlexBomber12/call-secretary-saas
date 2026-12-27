"""Disposable server-mode route. Only the opt-in model process can leave Docker."""

import base64
import hashlib
import json
import os
import re
import secrets
import subprocess as sp
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def exercise(
    c,
    docker,
    inside,
    sql,
    until,
    proof,
    project,
    pin,
    paid,
    tmp,
    telegram=False,
    first=False,
):
    # The operator and the subscriber must never share a workspace.
    uid = secrets.token_urlsafe(32)
    digest = (
        base64.urlsafe_b64encode(hashlib.sha256(uid.encode()).digest())
        .decode()
        .rstrip("=")
    )
    sql(f"""begin;
    insert into accounts(issuer,sub,email,ws) values('test','member','caller@example.invalid',gen_random_uuid());
    insert into sessions(token,uid) select '{digest}',id from accounts where sub='member';
    insert into assistants(ws) select ws from accounts where sub='member';
    commit;""")
    if not first:
        sql(f"""begin;
    insert into lines(did,ingress,secret_ref,state,ver) values('+390600001','line1','fixture','active',1);
    insert into assignments(id,line,ws,ver,direct) select '{pin["assignment"]}',l.id,a.ws,l.ver,true
      from accounts a cross join lines l where a.sub='member' and l.ingress='line1';
    commit;""")
    # Use the real code verifier and an isolated pre-authorized email challenge.
    js = """import https from 'node:https'; import {readFileSync} from 'node:fs';
    const origin='https://hellofor.me';
    const r=https.request(origin+'/api/v1/auth/email/verify',{method:'POST',rejectUnauthorized:false,
    headers:{origin,'x-csrf':'1',cookie:'__Host-mail='+readFileSync(0,'utf8').trim()}},res=>{
    if(res.statusCode!==200)process.exit(1);
    console.log(res.headers['set-cookie'].find(v=>v.startsWith('__Host-cs=')).split(';')[0].slice(10));res.resume()});
    r.end(JSON.stringify({code:'314159'}));"""

    def node(script, data):
        r = c(
            "run",
            "--no-deps",
            "--rm",
            "-T",
            "--entrypoint",
            "node",
            "browser",
            "--input-type=module",
            "-e",
            script,
            stdin=data,
            check=False,
        )
        if r.returncode:
            # Browser assertions can include private content. Emit only source locations.
            print(
                "browser failed",
                re.findall(r"eval1\]:(\d+)", r.stderr)[-3:],
                flush=True,
            )
            raise RuntimeError("browser")
        return r.stdout.strip()

    admin = node(js, proof())
    assert len(admin) > 20

    def ui(action):
        result = node(
            (ROOT / "checks/server_incoming.mjs").read_text(),
            json.dumps(
                {
                    "cookie": uid if action == "single" else admin,
                    "other": admin if action == "single" else uid,
                    "action": action,
                }
            ),
        )
        for row in result.splitlines():
            width, raw = row.split()
            assert width in ("390", "1366", "admin390", "admin1366")
            (ROOT / ("incoming-" + width + ".png")).write_bytes(
                base64.b64decode(raw, validate=True)
            )

    def status(rev, state):
        return (
            sql(
                f"select applied={rev} and revision=applied and status='{state}' from pilot_route"
            )
            == "t"
        )

    # No command line secrets. The only external service in paid mode has two socket volumes.
    assert re.fullmatch(r"csrt[0-9a-f]{14}", project)
    name = project + "-relay"
    args = [
        "docker",
        "--context",
        "default",
        "run",
        "-i",
        "--name",
        name,
        "--network",
        "bridge" if paid else "none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=32",
        "--memory=256m",
        "-v",
        project + "_live_ipc:/live",
        "-v",
        project + "_report_ipc:/report",
    ]
    args += [project + "-models"]

    if telegram:
        assert not paid
        from notification_flow import Notifications

        notify = Notifications(
            project,
            docker,
            sql,
            node,
            admin if first else uid,
            admin,
            until,
            subject="operator-lab" if first else "member",
        )
        args.append("once" if first else "ledger")

    def trace():
        result = docker("logs", name, check=False)
        return result.stdout.splitlines()

    def logs():
        return [
            v
            for v in trace()
            if re.fullmatch(
                r"(claimed (live|report) [12]|voice receipt [0-9.]+|report receipt [0-9 ]+|stopped (live|report) [A-Za-z0-9]+)",
                v,
            )
        ]

    if paid:
        # Never resume a paid attempt, including a previous crash or lost response.
        key = sys.stdin.buffer.readline(520).strip()
        assert re.fullmatch(rb"sk-[A-Za-z0-9_-]{16,512}", key)
        ledger = Path("/var/lib/cs-wsl-lab/server-incoming-two-6")
        ledger.mkdir(mode=0o700, parents=True, exist_ok=False)
        (ledger / "hold").write_text("6 USD / 2 live + 2 reports / no retry")
    relay = sp.Popen(
        args,
        stdin=sp.PIPE,
        stdout=sp.DEVNULL,
        stderr=sp.DEVNULL,
        env={"PATH": os.environ["PATH"], "HOME": str(tmp), "DOCKER_CONFIG": str(tmp)},
    )
    try:
        if paid:
            relay.stdin.write(key + b"\n")
            del key
        relay.stdin.close()
        until(lambda: "ready" in trace(), 15)
        assert not logs()
        until(
            lambda: (
                sql(
                    "select heartbeat>clock_timestamp()-interval '4 seconds' from pilot_route"
                )
                == "t"
            )
        )
        if telegram:
            notify.link(first)
        if first:
            notify.ui("test")
            from first_stage import eligibility

            # Recreate the pre-migration catalog for the read-only staging query
            # in an isolated transaction. Other connections see no change.
            for subject, bot, expected_state in (
                ("operator-lab", "123456", "t"),
                ("other", "123456", "f"),
                ("operator-lab", "654321", "f"),
            ):
                assert (
                    sql(
                        "begin;alter table pilot_reports rename to later_reports;"
                        + eligibility(subject, bot)
                        + ";rollback;"
                    )
                    == expected_state
                )
            setup = (ROOT / "deploy/server/runtime/first.sql").read_text()
            sql(f"""\\set subject operator-lab
\\set did +390600001
\\set caller +390600008
\\set bot 123456
\\set ingress {pin["ingress"]}
\\set assignment {pin["assignment"]}
{setup}""")
            assert (
                sql("select count(*) from assignments where ended is null and direct")
                == "1"
            )
            assert status(0, "off")
            # Exercise timeout inside a transaction. No other session can observe the arm.
            assert (
                sql("""begin;
                update pilot_route set enabled=true,revision=1,issued=now()-interval '121 seconds',
                    inbound_assignment=(select id from assignments);
                update pilot_route set observed=clock_timestamp();
                select not enabled and revision=2 from pilot_route;
                rollback;""")
                == "t"
            )

        ui("receive")
        until(lambda: status(1, "registered"))
        assert inside("peer", "cat", "/tmp/registrar-confirmed").endswith(
            "pilot001 line1 A 120"
        )
        raw = inside("peer", "cat", "/tmp/loopback-contact")
        match = re.fullmatch(
            r"<sip:\+390600001@([0-9.]+):5060;line=([A-Za-z0-9._~-]+)>", raw
        )
        assert match, "unexpected registered contact"
        contact = "sip:+390600001@127.0.0.1:5060;line=" + match[2]
        gateway = c("ps", "-q", "asterisk").stdout.strip()
        assert re.fullmatch("[a-f0-9]{64}", gateway)

        def phone(phase):
            r = docker(
                "run",
                "--rm",
                "--network",
                "container:" + gateway,
                "--read-only",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "-i",
                project + "-phone",
                "python3",
                "-Bu",
                "/checks/server_phone.py",
                phase,
                stdin=contact,
                wait=64,
                check=False,
            )
            if r.returncode:
                print(
                    "phone failed",
                    phase,
                    re.findall(r'File "/checks/([a-z_.]+)", line ([0-9]+)', r.stderr)[
                        -3:
                    ],
                    re.findall(r"SIP/2.0 [0-9]{3}", r.stderr),
                    flush=True,
                )
                raise AssertionError("handset")
            if phase in ("0", "1", "first"):
                assert (
                    "greeting received" in r.stdout and "speech delivered 1" in r.stdout
                )
                print(
                    "PASS greeting and caller media",
                    phase,
                    "reply after message",
                    int("speech delivered 1" in r.stdout),
                    flush=True,
                )

        # A stale authenticated request must fail even while the workspace has no active slot.
        stale = """import control,time,uuid,pathlib
try:
 control.send(dict(id=str(uuid.uuid4()),time=int(time.time()*1000),ingress="line1",did="+390600001",revision=0),key=pathlib.Path('/run/secrets/control').read_bytes())
except (ValueError,ConnectionResetError):
 print('denied')
"""
        stale = stale.replace('ingress="line1"', 'ingress="' + pin["ingress"] + '"')
        assert (
            inside(
                "asterisk",
                "python3",
                "-B",
                "-c",
                "import sys;sys.path.insert(0,'/opt');" + stale,
            )
            == "denied"
        )
        phone("wrong")
        assert not logs() and sql("select count(*) from calls") == "0"
        print(
            "PASS admin login, role, CSRF, revision, registration and rejection before model use",
            flush=True,
        )

        def check(i):
            until(
                lambda: (
                    sql("select count(*) from calls where summary is not null")
                    == str(i)
                ),
                42,
            )
            print(
                "result",
                i,
                sql(
                    "select outcome,summary_unavailable,length(summary),(select count(*) from utterances u where u.id=c.id) from calls c order by started desc limit 1"
                ),
                flush=True,
            )
            assert sql(
                "select count(*) from calls where outcome='complete' and not summary_unavailable"
            ) == str(i)
            assert sql(
                "select count(*) from live_receipts where model='gpt-live-1.2'"
            ) == str(i)
            assert sql(
                "select count(*) from metering where provider='responses'"
            ) == str(i)

        if first:
            phone("screen")
            assert not logs() and sql("select count(*) from calls") == "0"
            with ThreadPoolExecutor(1) as pool:
                ongoing = pool.submit(phone, "first")
                until(
                    lambda: (
                        sql("select not enabled and revision=2 from pilot_route") == "t"
                    ),
                    14,
                )
                assert not ongoing.done()
                phone("repeat")
                ongoing.result()
            check(1)
            until(lambda: status(2, "off"))
            assert inside("peer", "cat", "/tmp/registrar-confirmed").endswith(
                "pilot001 line1 A 0"
            )
            until(
                lambda: (
                    sql("select count(*) from jobs where state='sent' and attempts=1")
                    == "1"
                )
            )
            ref = sql("select left(id::text,10) from calls")
            expected = ["4002 code", "4002 test", "4002 courier " + ref]
            assert notify.read("received").splitlines() == expected
            assert (
                sql(
                    "select count(*) from calls where caller='+390600008' and summary like 'Курьер%'"
                )
                == "1"
            )
            assert sql("select count(*) from outbound_tasks") == "0"
            assert sql("select count(*) from slots where state<>'closed'") == "0"
            assert (
                sql("select count(*) from first_window where used is not null") == "1"
            )
            c("restart", "voice", "api", "asterisk")
            until(lambda: status(2, "off"))
            ui("single")
            assert notify.read("received").splitlines() == expected and len(logs()) == 4
            print(
                "PASS one owner call, screened callers, auto withdrawal, private inbox and Telegram once across restart",
                flush=True,
            )
            return
        phone("0")
        check(1)
        if telegram:
            notify.first()
            notify.link(True)
        with ThreadPoolExecutor(1) as pool:
            ongoing = pool.submit(phone, "1")
            until(lambda: ongoing.done() or "claimed live 2" in trace(), 14)
            if ongoing.done():
                ongoing.result()
                raise RuntimeError("missed withdrawal window")
            start = time.monotonic()
            ui("rollback")
            assert sql("select not enabled and revision=2 from pilot_route") == "t"
            phone("deny")
            assert not ongoing.done()
            ongoing.result()
        until(lambda: status(2, "off"))
        assert inside("peer", "cat", "/tmp/registrar-confirmed").endswith(
            "pilot001 line1 A 0"
        )
        assert (
            "asterisk" not in docker("top", gateway, "-eo", "pid,comm").stdout.split()
        )
        assert time.monotonic() - start < 300
        print(
            "PASS in-call rollback, blocked overlap, PBX stopped and registrar withdrawal",
            round(time.monotonic() - start, 2),
            flush=True,
        )
        check(2)
        assert sql("select count(*) from slots where state<>'closed'") == "0"
        assert sql("select count(*) from outbound_tasks") == "0"
        if telegram:
            notify.second()
        else:
            assert sql("select count(*) from outbox") == "0"
            assert sql("select count(*) from jobs where state<>'done'") == "0"
        assert (
            sql(
                "select count(*) from audit where action in ('pilot.receive.1','pilot.rollback.2')"
            )
            == "2"
        )
        assert sql("select count(*) from calls where caller is null") == "1"
        assert (
            len(logs()) == 8
            and sum(x.startswith("voice receipt") for x in logs()) == 2
            and sum(x.startswith("report receipt") for x in logs()) == 2
        )
        c("restart", "voice", "api", "asterisk")
        until(
            lambda: (
                sql(
                    "select not enabled and revision=2 and status='off' and observed>clock_timestamp()-interval '3 seconds' and heartbeat>clock_timestamp()-interval '3 seconds' from pilot_route"
                )
                == "t"
            )
        )
        ui("read")
        if telegram:
            notify.restart()

        assert inside("peer", "cat", "/tmp/registrar-confirmed").endswith(
            "pilot001 line1 A 0"
        )
        print(
            "PASS 2 private reports after restart, operator denied, no outbound or notifications"
            if not telegram
            else "PASS 2 private reports after restart, operator denied, no outbound calls",
            flush=True,
        )
        checks = sql("""select summary ~* '(курьер|посыл|достав|пункт)' and summary ~* '(15|пятнадцат|три час)' from calls where caller is null;
            select summary ~* 'велосипед' and summary ~* 'завтра' and summary ~* '(10|десят)' from calls where caller is not null;""")
        print("facts by scenario", checks.splitlines(), flush=True)
        assert checks.splitlines() == ["t", "t"]
    finally:
        rows = logs()
        print("model evidence", rows, flush=True)
        if paid:
            (ledger / "receipts.json").write_text(json.dumps(rows))
        docker("rm", "-f", name, check=False)
        relay.wait(timeout=10)
