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


def exercise(c, docker, inside, sql, until, proof, project, pin, paid, tmp, telegram=False):
    # Always keep a separate unauthorized workspace. In continuous mode the owner receives.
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
    owner = pin.get("continuous", False)
    if owner:
        setup = (ROOT / "deploy/server/runtime/assign_incoming.sql").read_text()
        sql(f"\\set subject operator-lab\n\\set did +390600001\n\\set ingress line1\n\\set pin {pin['assignment']}\n" + setup)
        assert sql("select count(*) from incoming_ready") == '1'
    else:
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
        controller, reader = (uid, admin) if owner and action == "read" else (admin, uid)
        result = node(
            (ROOT / "checks/server_incoming.mjs").read_text(),
            json.dumps({"cookie": controller, "other": reader, "action": action,"continuous":pin.get("continuous",False)}),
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
        notify=Notifications(project,docker,sql,node,admin if owner else uid,admin,until,subject="operator-lab" if owner else "member")
        args.append("ledger")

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
            notify.link(False)
        ui("receive")
        until(lambda: status(1, "registered"))
        assert inside("peer", "cat", "/tmp/registrar-confirmed").endswith(
            "pilot001 line1 A 120"
        )
        if pin.get("continuous"):
            def count():
                return inside("peer","cat","/tmp/registrar-confirmed").count("pilot001 line1 A 120")
            before = count()
            assert sql("select confirmed_revision=1 from pilot_route") == "t"
            c("restart","asterisk")
            until(lambda: count()>before and status(1,"registered"))
            print("PASS confirmed registration resumed after gateway restart",flush=True)
            c("stop","voice")
            until(lambda: status(1,"starting") and inside("peer","cat","/tmp/registrar-confirmed").endswith("pilot001 line1 A 0"))
            c("start","voice")
            until(lambda: status(1,"registered") and inside("peer","cat","/tmp/registrar-confirmed").endswith("pilot001 line1 A 120"))
            print("PASS voice outage withdraws and recovers",flush=True)
            after=count()
            until(lambda: count()>after and status(1,"registered"),145)
            print("PASS automatic registration renewal",flush=True)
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
                *(["pcma"] if owner and phase=="1" else []),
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
            if phase in ("0", "1"):
                assert (
                    "greeting received" in r.stdout and "speech delivered 1" in r.stdout
                )
                print(
                    "PASS greeting and caller media",
                    phase,
                    "PCMA" if owner and phase=="1" else "PCMU",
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
            notify.restart(pin["hold_micro_eur"])

        assert inside("peer", "cat", "/tmp/registrar-confirmed").endswith(
            "pilot001 line1 A 0"
        )
        print(
            "PASS 2 private reports after restart, operator denied, no outbound or notifications" if not telegram else "PASS 2 private reports after restart, foreign workspace denied, no outbound calls",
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
