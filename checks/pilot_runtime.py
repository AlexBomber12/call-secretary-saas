"""Disposable, offline release exercise. No host publications, production files or calls."""

import hmac
import json
import os
import secrets
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path

from server_prep import ROOT, check_ipv6, require

sys.path.insert(0, str(ROOT / "deploy/server/runtime"))
from provision import issue

PROJECT = "csrt" + secrets.token_hex(7)
roles = {
    "postgres": {"cs_api", "cs_gateway", "cs_voice", "primary"},
    "witness": {"cs_checkpoint", "receipt"},
    "api": {"cs_api", "cs_checkpoint"},
    "voice": {"cs_voice", "control"},
    "web": {"cert", "tls"},
    "asterisk": {"cs_gateway", "username", "registrar", "port", "password"},
    "peer": set(),
    "browser": set(),
}


BOT_ONLY = sys.argv[1:]==["--telegram-only"]
MANAGED_BOT = sys.argv[1:] == ["--managed-telegram"]
MANAGED = MANAGED_BOT or sys.argv[1:] == ["--managed"]
ASSIGNED = MANAGED or sys.argv[1:] == ["--assigned"]
CONTINUOUS = ASSIGNED or sys.argv[1:] == ["--continuous"]
TELEGRAM = MANAGED_BOT or (CONTINUOUS and not ASSIGNED) or BOT_ONLY or sys.argv[1:]==["--inbound-telegram"]
if TELEGRAM:
    roles["api"].update({"telegram-A","telegram-B","telegram-id"})
INBOUND = CONTINUOUS or sys.argv[1:] in (["--inbound-telegram"],["--inbound"],["--approved-inbound-6"])
SITE = TELEGRAM or INBOUND or sys.argv[1:] == ["--site"]
if INBOUND:
    roles["api"].add("inbound")
    roles["voice"].add("inbound")
    roles["asterisk"].update({"inbound","control"})
ORIGIN = "https://hellofor.me" if SITE else "https://web:8443"
if SITE:
    roles["api"].update({"site-proof", "vault-root", "google-client", "google-A", "smtp-A"})


def validate(spec, keys):
    require(spec["name"] == PROJECT and set(spec["services"]) == set(roles), "project")
    require(set(spec["networks"]) == {"edge", "media", "carrier"}, "networks")
    for group in ("networks", "volumes"):
        for name, obj in spec[group].items():
            require(
                obj.get("name") == PROJECT + "_" + name
                and not obj.get("external")
                and not obj.get("driver_opts")
                and not obj.get("driver"),
                "external resource",
            )
            if group == "networks":
                require(obj.get("internal") and not obj.get("enable_ipv6"), "egress")
    for k, obj in spec["secrets"].items():
        require(
            obj == {"file": str(keys / k), "name": PROJECT + "_" + k}
            and (keys / k).is_file()
            and not (keys / k).is_symlink(),
            "secret source",
        )
    for name, s in spec["services"].items():
        require(
            not any(
                k in s
                for k in (
                    "privileged",
                    "ports",
                    "devices",
                    "cap_add",
                    "extra_hosts",
                    "pid",
                    "ipc",
                    "volumes_from",
                    "configs",
                    "env_file",
                    "dns",
                    "extends",
                    "image",
                )
            ),
            "isolation",
        )
        require(
            s.get("network_mode")
            == ("none" if name in ("postgres", "witness") else None),
            "network mode",
        )
        require(
            set(s.get("networks", {}))
            == {
                "api": {"edge"},
                "web": {"edge"},
                "voice": {"media"},
                "asterisk": {"carrier", "media"},
                "browser": {"edge"},
                "peer": {"carrier"},
            }.get(name, set()),
            "topology",
        )
        require(
            sorted((o["source"], o["target"]) for o in s.get("secrets", []))
            == sorted((k, "/run/secrets/" + k) for k in roles[name]),
            "role secrets",
        )
        primary = ("volume", "family_socket", "/primary", True)
        expected = {
            "api": [
                primary,
                ("volume", "receipt_socket", "/receipt", True),
                ("volume", "ledger", "/ledger", False),
            ],
            "voice": [primary],
            "asterisk": [primary, ("volume", "ownership", "/ownership", False)],
            "postgres": [
                ("volume", "records", "/var/lib/postgresql/data", False),
                ("volume", "family_socket", "/var/run/postgresql", False),
            ],
            "witness": [
                ("volume", "receipts", "/var/lib/postgresql/data", False),
                ("volume", "receipt_socket", "/var/run/postgresql", False),
            ],
        }
        if CONTINUOUS and name=="web":
            expected[name]=[("bind",str(keys/"proxy.cfg"),"/etc/nginx/nginx.conf",True)]
        if TELEGRAM and name=="api":
            expected[name].append(("volume","telegram_ipc","/bot",True))
        if INBOUND and name in ("api","voice"):
            expected[name].append(("volume","report_ipc" if name=="api" else "live_ipc","/models",True))
        require(
            sorted(
                (o["type"], o["source"], o["target"], o.get("read_only", False))
                for o in s.get("volumes", [])
            )
            == sorted(expected.get(name, [])),
            "volume boundaries",
        )


def execute(tmp):
    keys = tmp / "keys"
    keys.mkdir(mode=0o700)
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp),
        "DOCKER_CONFIG": str(tmp),
        "PILOT_ORIGIN": ORIGIN,
        "PILOT_KEYS": str(keys),
        "PILOT_FIXTURE": secrets.token_hex(32),
    }
    inputs = {k: secrets.token_hex(32) for k in set.union(*roles.values())}
    inputs.update(
        username="pilot001",
        registrar="peer",
        port="5070",
        password=hmac.digest(env["PILOT_FIXTURE"].encode(), b"line1A", "sha256").hex(),
    )
    if SITE:
        inputs["vault-root"] = secrets.token_hex(16)
        inputs["google-client"] = "isolated.apps.googleusercontent.com"
    if INBOUND:
        import uuid
        pin=dict(did="+390600001",ingress="line1",assignment=str(uuid.uuid4()),hold_micro_eur=90000)
        if CONTINUOUS:
            pin.update(continuous=True,hold_micro_eur=200000)
        inputs["inbound"]=json.dumps(pin)
    if TELEGRAM:
        inputs.update({"telegram-A":"123456:"+"x"*35,"telegram-id":"123456"})
    for k, v in inputs.items():
        (keys / k).write_text(v)
        (keys / k).chmod(0o444)

    if CONTINUOUS:
        import runpy
        candidate = runpy.run_path(str(ROOT/"deploy/server/continuous.py"))
        config=(ROOT/"deploy/server/runtime/site.cfg").read_text()
        marker="        location /api/v1/ {"
        deployed=config.replace(marker,r"""        if ($request_uri ~ "^[^?]*(%|//|/\.)") { return 400; }
        location = /api/v1/admin/pilot {
            limit_except GET { deny all; }
            set $backend api;
            proxy_pass http://$backend:8080;
            proxy_set_header Host $http_host;
        }
""" + marker)
        (keys/"previous.cfg").write_text(deployed)
        (keys/"previous.cfg").chmod(0o444)
        (tmp/"previous.json").write_text(json.dumps({"services":{"web":{
            "volumes":[str(keys/"previous.cfg")+":/etc/nginx/nginx.conf:ro"]}}}))
        (keys/"proxy.cfg").write_text(candidate["proxy"](deployed))
        (keys/"proxy.cfg").chmod(0o444)
        (tmp/"web.json").write_text(json.dumps({"services":{"web":{
            "volumes":[str(keys/"proxy.cfg")+":/etc/nginx/nginx.conf:ro"]}}}))

    def docker(*args, stdin="", check=True, wait=90):
        return sp.run(
            ["docker", "--context", "default", *args],
            cwd=ROOT,
            text=True,
            env=env,
            input=stdin,
            capture_output=True,
            timeout=wait,
            check=check,
        )

    expanded = None

    def c(*args, previous=False, **kwargs):
        if expanded is not None:
            return docker("compose", "--env-file", "/dev/null", "-p", PROJECT,
                "-f", str(expanded), "--profile", "checks", *args, **kwargs)
        return docker(
            "compose",
            "--env-file",
            "/dev/null",
            "-p",
            PROJECT,
            "-f",
            "deploy/server/runtime/compose.yaml",
            *(["-f", "deploy/server/runtime/site.yaml"] if SITE else []),
            "-f",
            "checks/pilot_lab.yaml",
            *(["-f","deploy/server/runtime/inbound.yaml","-f","checks/inbound_peer.yaml"] if INBOUND and not previous else []),
            *(["-f","deploy/server/runtime/telegram.yaml"] if TELEGRAM else []),
            *(["-f",str(tmp/("previous.json" if previous else "web.json"))] if CONTINUOUS else []),
            "--profile",
            "checks",
            *args,
            **kwargs,
        )

    def inside(name, *args, **kw):
        return c("exec", "-T", name, *args, **kw).stdout.strip()

    def sql(text):
        return c(
            "exec",
            "-T",
            "-u",
            "postgres",
            "postgres",
            "psql",
            "-XqAt",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            "family",
            stdin=text,
        ).stdout.strip()

    def until(check, timeout=30):
        deadline = time.monotonic() + timeout
        while not check():
            if time.monotonic() > deadline:
                raise RuntimeError("observation timeout")
            time.sleep(0.5)

    base = json.loads(c("config", "--format", "json").stdout)
    validate(base, keys)
    if ASSIGNED:
        from assigned_lab import configure, verify
        expanded, rows = configure(base, keys, tmp, MANAGED)
        verify(base, json.loads(c("config", "--format", "json").stdout), keys, rows, validate, MANAGED)
    print("Isolated configuration verified. Building disposable release", flush=True)
    try:
        try:
            c("build", wait=1200)
        except sp.CalledProcessError as e:
            print(e.stderr[-900:])
            raise
        if INBOUND:
            docker("build","--target","test","-t",PROJECT+"-phone",".",wait=300)
            if sys.argv[1]=="--approved-inbound-6":
                docker("build","-f","deploy/server/Dockerfile","--target","inboundrelay","-t",PROJECT+"-models",".",wait=300)
            else:
                docker("build","--target","inboundmodels","-t",PROJECT+"-models",".",wait=300)
        if BOT_ONLY:
            docker("build","--target","inboundmodels","-t",PROJECT+"-models",".",wait=300)
        # The certificate has no trust outside this browser network.
        pem = c(
            "run",
            "--rm",
            "--no-deps",
            "-T",
            "--entrypoint",
            "sh",
            "browser",
            "-c",
            "openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=web -keyout /tmp/key -out /tmp/cert && cat /tmp/key /tmp/cert",
        ).stdout
        key, cert = pem.split("-----BEGIN CERTIFICATE-----")
        for k, value in [("tls", key), ("cert", "-----BEGIN CERTIFICATE-----" + cert)]:
            (keys / k).chmod(0o600)
            (keys / k).write_text(value)
            (keys / k).chmod(0o444)
        if INBOUND or BOT_ONLY:
            c("up","--pull","never","--no-build","--wait","postgres")
            if INBOUND:
                sql((ROOT/"deploy/server/runtime/inbound.sql").read_text())
                if CONTINUOUS:
                    sql((ROOT/"deploy/server/runtime/continuous.sql").read_text())
                if ASSIGNED:
                    from assigned_lab import provision
                    c("up","--pull","never","--no-build","--wait","witness")
                    issue(sql,"bootstrap","operator-lab")
                    c("run","--rm","-T","--no-deps","api","/bin/api","owner-checkpoint")
                    provision(sql, rows)
            if TELEGRAM:
                sql((ROOT/"deploy/server/runtime/telegram.sql").read_text())
        c(
            "up",
            "--pull",
            "never",
            "--no-build",
            "--wait",
            "web",
            "peer",
            "api",
            "asterisk",
            "voice",
            *(["asterisk2","voice2","peer2"] if ASSIGNED else []),
        )
        for service in (roles.keys() - {"browser"}) | ({"asterisk2","voice2","peer2"} if ASSIGNED else set()):
            routes = inside(service, "cat", "/proc/net/route")
            require(
                routes
                and all(r.split()[1] != "00000000" for r in routes.splitlines()[1:]),
                "IPv4",
            )
            check_ipv6(service, inside(service, "cat", "/proc/net/ipv6_route"))
        if ASSIGNED:
            from assigned_lab import exercise
            exercise(c,docker,inside,sql,until,PROJECT,rows,MANAGED,keys,MANAGED_BOT)
            return
        until(
            lambda: (
                sql(
                    "select heartbeat is null and observed is not null from pilot_route" if INBOUND else "select heartbeat is not null and observed is not null from pilot_route"
                )
                == "t"
            )
        )
        assert sql("select count(*) from accounts") == "0"
        assert (
            sql(
                "select count(*) from pg_hba_file_rules where auth_method='trust' or error is not null"
            )
            == "0"
        )
        assert (
            c(
                "run",
                "--rm",
                "--no-deps",
                "-T",
                "-e",
                "TEST_ISSUER=synthetic",
                "api",
                check=False,
            ).stderr.find("release locked")
            >= 0
        )
        assert (
            c(
                "run",
                "--rm",
                "--no-deps",
                "-T",
                "-e",
                "OPENAI_KEY=synthetic",
                "voice",
                check=False,
            ).stderr.find("release locked")
            >= 0
        )
        assert c(
            "exec",
            "-T",
            "postgres",
            "psql",
            "-w",
            "-U",
            "cs_api",
            "-d",
            "family",
            "-c",
            "select 1",
            check=False,
        ).returncode
        ticket = issue(sql, "bootstrap", "operator-lab")
        try:
            issue(sql, "bootstrap", "second-lab")
            raise AssertionError("second operator")
        except sp.CalledProcessError:
            pass
        assert sql("select count(*) from accounts where admin and ws is null") == "1"
        print(
            "PASS isolated sockets, first operator, model relay absent and receiving disabled" if INBOUND else "PASS authenticated sockets, first operator, voice and gateway heartbeat",
            flush=True,
        )

        def proof():
            if not SITE:
                return issue(sql, "ticket", "operator-lab")
            raw = secrets.token_urlsafe(32)
            digest = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")
            browser = digest(hashlib.sha256(raw.encode()).digest())
            tag = digest(hmac.digest(inputs["site-proof"].encode(), f"mail-v1:{browser}:314159".encode(), "sha256"))
            sql(f"""delete from mail_codes;
                insert into mail_codes(email,browser,verifier,uid,access_version)
                select email,'{browser}','{tag}',id,access_version from accounts where sub='operator-lab';""")
            return raw

        if SITE:
            import base64
            import hashlib
            owner = "owner@example.invalid"
            digest = base64.urlsafe_b64encode(hashlib.sha256(owner.encode()).digest()).decode().rstrip("=")
            migration = (ROOT / "deploy/server/runtime/owner.sql").read_text()
            setup = f"""\\set subject operator-lab
\\set address {owner}
\\set digest {digest}
\\set sender sender@example.invalid
begin;
{migration}
commit;
"""
            c("stop", "api")
            c("run", "--rm", "-T", "--no-deps", "api", "/bin/api", "owner-checkpoint")
            sql(setup)
            sql(setup)
            c("start", "api")
            assert sql("select count(*) from accounts where admin and ws is not null") == "1"
            assert sql("select count(*) from pilot_ticket") == "0"
            ticket = proof()

        def browser(script, data=""):
            return c(
                "run",
                "--no-deps",
                "--rm",
                "-T",
                "--entrypoint",
                "node",
                "browser",
                "--input-type=module",
                "-e",
                script.replace("https://web:8443", ORIGIN),
                stdin=data,
            )

        if BOT_ONLY:
            from notification_flow import Notifications
            sys.path.insert(0,str(ROOT/"deploy/server"))
            import telegram_release as release
            assert sql(release.SAFE)=="t"
            until(lambda: sql(release.READY)=="t")
            (keys/"telegram-A").chmod(0o600)
            (keys/"telegram-A").write_text("")
            (keys/"telegram-A").chmod(0o444)
            c("restart","api")
            until(lambda: c("exec","-T","web","wget","-qO-","--no-check-certificate",ORIGIN+"/api/v1/auth/options",check=False).returncode==0)
            def node(script,data):
                return browser(script,data).stdout.strip()
            session=secrets.token_urlsafe(32)
            hashed=base64.urlsafe_b64encode(hashlib.sha256(session.encode()).digest()).decode().rstrip("=")
            sql(f"insert into sessions(token,uid) select '{hashed}',id from accounts where sub='operator-lab'")
            notify=Notifications(PROJECT,docker,sql,node,session,session,until,subject="operator-lab")
            notify.link(False)
            assert notify.read("received").splitlines()==["4001 code","4001 test"]
            notify.ui("disconnect")
            assert sql("select count(*) from bindings where revoked is null")=="0"
            assert sql("select not enabled and status='off' and revision=0 and applied=0 from pilot_route")=="t"
            assert sql("select count(*) from calls")=="0"
            assert sql("select to_regclass('pilot_reports') is null")=="t"
            print("PASS Telegram without inbound route, owner pairing, test, revoke, zero calls, line off",flush=True)
            return
        if INBOUND:
            from server_incoming import exercise
            exercise(c,docker,inside,sql,until,proof,PROJECT,pin,sys.argv[1]=="--approved-inbound-6",tmp,TELEGRAM)
            if CONTINUOUS:
                # Restore the closed Telegram profile on the same DB, leaving private reports intact.
                from server_fallback import restore
                restore(c,docker,inside,sql,until,PROJECT)
            return

        negative = """
          import https from 'node:https'; import assert from 'node:assert/strict';
          import {readFileSync} from 'node:fs';
          const ticket=readFileSync(0,'utf8').trim();
          function post(path,data,csrf=true,cookie=''){
            return new Promise((ok,fail)=>{
              const r=https.request('https://web:8443/api/v1/'+path,{method:'POST',rejectUnauthorized:false,
                headers:{origin:'https://web:8443','x-csrf':csrf?'1':'0',cookie}},res=>{
                  res.resume();ok([res.statusCode,res.headers['set-cookie']?.[0].split(';')[0]]);
                });r.on('error',fail);r.end(JSON.stringify(data));
            });
          }
          const cmd={action:'start',revision:0};
          assert.equal((await post('admin/pilot',cmd))[0],401);
          assert.equal((await post('operator/login',{ticket},false))[0],403);
          const [code,cookie]=await post('operator/login',{ticket});
          assert.equal(code,200);
          assert.equal((await post('operator/login',{ticket}))[0],403);
          assert.equal((await post('admin/pilot',cmd,false,cookie))[0],403);
          assert.equal((await post('admin/pilot',{...cmd,revision:99},true,cookie))[0],409);
          assert.equal((await post('logout',{},true,cookie))[0],200);
          assert.equal((await post('admin/pilot',cmd,true,cookie))[0],401);
        """
        if SITE:
            negative = negative.replace("post('operator/login',{ticket},false)",
                "post('auth/email/verify',{code:'314159'},false,'__Host-mail='+ticket)")
            negative = negative.replace("post('operator/login',{ticket})",
                "post('auth/email/verify',{code:'314159'},true,'__Host-mail='+ticket)")
            negative += "assert.equal((await post('operator/login',{ticket}))[0],404);"
        # Exercise disabled and non-admin sessions through HTTPS, without forging headers in production.
        import base64
        import hashlib

        for admin, disabled in (("false", "false"), ("true", "true")):
            key = secrets.token_urlsafe(32)
            digest = (
                base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest())
                .decode()
                .rstrip("=")
            )
            sql(f"""with actor as (insert into accounts(issuer,sub,email,admin,disabled)
                  values('test','subject-{admin}','subject-{admin}@example.invalid',{admin},{disabled}) returning id)
                  insert into sessions(token,uid) select '{digest}',id from actor;""")
            browser(
                negative.split("const cmd=")[0]
                + """
              assert.equal((await post('admin/pilot',{action:'start',revision:0},true,'__Host-cs='+ticket))[0],401);
            """,
                key,
            )
        browser(negative, ticket)
        assert sql("select revision from pilot_route") == "0"
        c("restart", "api")
        until(
            lambda: (
                c(
                    "exec",
                    "-T",
                    "web",
                    "wget",
                    "-qO-",
                    "--no-check-certificate",
                    ORIGIN + "/healthz",
                    check=False,
                ).returncode
                == 0
            )
        )
        browser(
            "import https from 'node:https'; https.get('https://web:8443/api/v1/admin/pilot',{rejectUnauthorized:false},r=>{if(r.statusCode!==401)process.exit(1);r.resume()});"
        )
        ticket = proof()
        c("run", "--no-deps", "--rm", "-T", "browser", *(["site"] if SITE else []), stdin=ticket)
        assert (
            sql(
                "select revision=2 and not enabled and status='off' and applied=2 from pilot_route"
            )
            == "t"
        )
        assert (
            sql(
                "select count(*) from audit where action in ('pilot.start.1','pilot.rollback.2')"
            )
            == "2"
        )
        rows = inside("peer", "cat", "/tmp/registrar-confirmed").splitlines()
        assert len(rows) >= 2 and rows[-1].endswith(" 0") and not rows[0].endswith(" 0")
        print("PASS browser registration and peer-observed unregister", flush=True)
        if SITE:
            # Stand in only for upstream identity verification. Use the actual
            # invitation, cookie rotation, claim, workspace and role checks.
            session = secrets.token_urlsafe(32)
            digest = base64.urlsafe_b64encode(hashlib.sha256(session.encode()).digest()).decode().rstrip("=")
            sql(f"""insert into sessions(token,issuer,sub,email,invite,expires)
                select '{digest}','test','site-member',email,token,now()+interval '10 minutes'
                from invites where email='member@example.invalid' and internal and outbound_only and not used;""")
            c("run", "--no-deps", "--rm", "-T", "browser", "member", stdin=session)
            assert sql("select count(*) from outbound_tasks where state='cancelled'") == "1"
            print("PASS private site invitation, member claim, settings, draft, dial and role fences", flush=True)
        helper = (
            negative.split("const cmd=")[0]
            + """
          const [code,cookie]=await post('operator/login',{ticket});
          assert.equal(code,200);
        """
        )
        if SITE:
            helper = helper.replace("post('operator/login',{ticket})",
                "post('auth/email/verify',{code:'314159'},true,'__Host-mail='+ticket)")
        browser(
            helper
            + """
          const launch=()=>post('admin/pilot',{action:'start',revision:2},true,cookie);
          assert.deepEqual((await Promise.all([launch(),launch()])).map(r=>r[0]).sort(),[200,409]);
        """,
            proof(),
        )
        until(
            lambda: (
                sql("select applied=3 and status='registered' from pilot_route") == "t"
            )
        )
        c("restart", "asterisk")
        until(
            lambda: sql("select applied=3 and status='blocked' from pilot_route") == "t"
        )
        before = inside("peer", "cat", "/tmp/registrar-confirmed")
        assert before.splitlines()[-1].endswith(" 0")
        browser(
            helper
            + """
          assert.equal((await post('admin/pilot',{action:'rollback',revision:3},true,cookie))[0],200);
        """,
            proof(),
        )
        until(lambda: sql("select applied=4 and status='off' from pilot_route") == "t")
        assert inside("peer", "cat", "/tmp/registrar-confirmed") == before
        browser(
            helper
            + """
          assert.equal((await post('admin/pilot',{action:'start',revision:4},true,cookie))[0],200);
        """,
            proof(),
        )
        until(
            lambda: (
                sql("select applied=5 and status='registered' from pilot_route") == "t"
            )
        )
        c("stop", "voice")
        until(lambda: sql("select status='failed' from pilot_route") == "t")
        lost = inside("peer", "cat", "/tmp/registrar-confirmed")
        assert lost != before and lost.splitlines()[-1].endswith(" 0")
        c("start", "voice")
        until(
            lambda: (
                sql(
                    "select heartbeat>clock_timestamp()-interval '4 seconds' from pilot_route"
                )
                == "t"
            )
        )
        browser(
            helper
            + """
          assert.equal((await post('admin/pilot',{action:'rollback',revision:5},true,cookie))[0],200);
        """,
            proof(),
        )
        until(lambda: sql("select applied=6 and status='off' from pilot_route") == "t")
        assert inside("peer", "cat", "/tmp/registrar-confirmed") == lost
        assert sql("select count(*) from calls") == "0"
        logs = c("logs", "--no-color").stdout
        assert all(
            v not in logs
            for v in [ticket, inputs["password"], inputs["control"], inputs["cs_api"]]
        )
        print(
            "PASS HTTPS operator, CSRF, replay, stale revision, logout, API restart, browser start and rollback, peer REGISTER and expiry zero, zero calls"
        )
    except Exception as exc:
        # Never dump container logs, SQL inputs, tickets or environment.
        print(c("ps", "-a", "--format", "{{.Service}} {{.State}}", check=False).stdout)
        if isinstance(exc, sp.CalledProcessError):
            print("command failed", exc.returncode)
            if SITE:
                import re
                for item in re.findall(r"^site-(?:check \d+|response \d+ [a-z-]+)$", exc.stderr or "", re.M):
                    print(item)
        raise
    finally:
        if BOT_ONLY:
            docker("rm","-f",PROJECT+"-bot",check=False)
            docker("image","rm",PROJECT+"-models",check=False)
        if INBOUND:
            if TELEGRAM:
                docker("rm","-f",PROJECT+"-bot",check=False)
            docker("rm","-f",PROJECT+"-relay",check=False)
            docker("image","rm",PROJECT+"-phone",PROJECT+"-models",check=False)
        c("down", "--volumes", "--rmi", "local", "--timeout", "15", wait=140)
        for obj in ("container", "network", "volume"):
            assert not docker(
                obj,
                "ls",
                "-q",
                "--filter",
                "label=com.docker.compose.project=" + PROJECT,
            ).stdout.strip()
        print("Disposable project removed")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("requires assertions")
    with tempfile.TemporaryDirectory() as td:
        execute(Path(td))
