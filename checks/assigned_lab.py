"""Two independent registrars. Executed only by the disposable site rehearsal."""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess as sp
import sys
from copy import deepcopy
from pathlib import Path
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "deploy/server"))
from routes import expand, plan, review

MEMBERS = [str(uuid4()) for _ in range(4)]


def configure(base, keys, tmp, managed=False):
    rows = [
        {
            "assignment": str(uuid4()),
            "workspace": MEMBERS[i],
            "carrier": name,
            "ingress": name + "_desk",
            "did": "+39060000" + number,
            "hold_micro_eur": 200000,
        }
        for i, (name, number) in enumerate([("alba", "1"), ("bravo", "9")])
    ]
    pins = plan(rows)
    spec = expand(base, rows, keys, managed)
    peer = spec["services"]["peer"]
    second = deepcopy(peer)
    second["environment"]["SIP_FIXTURE"] = secrets.token_hex(32)
    second["networks"] = {"carrier2": None}
    spec["services"]["peer2"] = second

    def write(name, data):
        path = keys / name
        if path.exists():
            path.chmod(0o600)
        path.write_text(data)
        path.chmod(0o444)

    write("verification", secrets.token_hex(32))
    write("inbound", json.dumps(pins))
    for i, pin in enumerate(pins):
        seed = (peer, second)[i]["environment"]["SIP_FIXTURE"]
        trunk = pin["ingress"] + "."
        write("gate_" + UUID(pin["assignment"]).hex, secrets.token_hex(32))
        for key, value in {
            "control": secrets.token_hex(32),
            "inbound": json.dumps(pin),
            "registrar": ("peer", "peer2")[i],
            "username": "fixture" + str(i),
            "port": "5070",
            "password": hmac.digest(seed.encode(), b"line1A", "sha256").hex(),
        }.items():
            write(trunk + key, value)
    if managed:
        sys.path.insert(0, str(ROOT / "deploy/server/runtime"))
        from inventory import prepare

        for name in ("catalog", "openai", "alba_desk.sip", "bravo_desk.sip"):
            folder = keys / "readers" / name
            folder.mkdir(parents=True)
            folder.chmod(0o711)
        prepare(
            {
                "sip": [
                    {
                        "id": pin["carrier"] + "-next",
                        "ingress": pin["ingress"],
                        "registrar": ("peer", "peer2")[i],
                        "port": 5070,
                        "username": "newlogin",
                        "password": hmac.digest(
                            p["environment"]["SIP_FIXTURE"].encode(),
                            b"line1B",
                            "sha256",
                        ).hex(),
                    }
                    for i, (pin, p) in enumerate(zip(pins, (peer, second), strict=True))
                ],
                "openai": [
                    {"id": name, "roles": [role], "key": "sk-synthetic-test-" + name}
                    for name, role in [
                        ("voice-next", "live"),
                        ("reports-next", "report"),
                    ]
                ],
            },
            keys,
            {pin["ingress"] for pin in pins},
        )
        for name in ("catalog", "alba_desk.sip", "bravo_desk.sip"):
            (keys / name).chmod(0o444)
    path = tmp / "assigned.json"
    # Compose config already quotes shell dollars for a subsequent Compose read.
    path.write_text(json.dumps(spec))
    return path, rows


def verify(base, actual, keys, rows, validate, managed=False):
    # Reverse only the changes individually checked here, then run all original gates.
    spec = deepcopy(actual)
    assert set(spec["networks"]) == {"edge", "carrier", "media", "carrier2", "media2"}
    for kind, name in (
        ("networks", "carrier2"),
        ("networks", "media2"),
        ("volumes", "ownership2"),
    ):
        entry = spec[kind].pop(name)
        assert entry.pop("name") == base["name"] + "_" + name
        assert entry == {k: v for k, v in base[kind][name[:-1]].items() if k != "name"}
    services = spec["services"]
    for service in ("postgres", "witness"):
        assert (
            services[service]["healthcheck"] == base["services"][service]["healthcheck"]
        )
    pg = services["postgres"]["secrets"]
    expected = {"verification"}
    for consumer in ("api", "voice", "voice2"):
        services[consumer]["secrets"].remove(
            {"source": "verification", "target": "/run/secrets/verification"}
        )
    if managed:
        services["api"]["secrets"].remove(
            {"source": "catalog", "target": "/run/secrets/catalog"}
        )
        expected.add("catalog")
        for role, name in (
            ("api", "catalog"),
            ("asterisk", "alba_desk.sip"),
            ("asterisk2", "bravo_desk.sip"),
        ):
            mounts = services[role]["volumes"]
            reader = next(m for m in mounts if m["target"] == "/run/provider")
            assert (
                reader["source"] == str(keys / "readers" / name)
                and reader["read_only"]
                and reader["type"] == "bind"
            )
            mounts.remove(reader)
    for i, row in enumerate(rows):
        suffix = "2" if i else ""
        login = "gate_" + UUID(row["assignment"]).hex
        pg.remove({"source": login, "target": "/run/secrets/" + login})
        for name in ("asterisk", "voice", "peer"):
            service = services[name + suffix]
            orig = base["services"][name]
            if name == "peer" and i:
                assert (
                    service["environment"]["SIP_FIXTURE"]
                    != orig["environment"]["SIP_FIXTURE"]
                )
                service["environment"] = orig["environment"]
            assert set(service["networks"]) == {n + suffix for n in orig["networks"]}
            if name == "voice":
                assert service["networks"]["media" + suffix]["aliases"] == ["voice"]
            service["networks"] = orig["networks"]
            for mount in service.get("volumes", []):
                if mount["target"] == "/ownership":
                    assert mount["source"] == "ownership" + suffix
                    mount["source"] = "ownership"
            if managed and name == "asterisk":
                key = row["ingress"] + ".sip"
                service["secrets"].remove({"source": key, "target": "/run/secrets/sip"})
                expected.add(key)
            for secret in service.get("secrets", []):
                target = secret["target"].split("/")[-1]
                if target == "cs_voice":
                    continue
                want = (
                    login if target == "cs_gateway" else row["ingress"] + "." + target
                )
                assert secret["source"] == want
                expected.add(want)
                secret["source"] = target
            if i:
                assert services.pop(name + suffix) == orig, (
                    name,
                    [k for k in service if service[k] != orig.get(k)],
                )
    assert (
        set(spec["secrets"])
        == {
            k
            for k in base["secrets"]
            if k not in {"control", "registrar", "port", "username", "password"}
        }
        | expected
    ), sorted(set(spec["secrets"]) ^ (set(base["secrets"]) | expected))
    validate(spec, keys)


def provision(sql, rows):
    admin = str(UUID(sql("select id from accounts where sub='operator-lab' and admin")))
    address = "operator@example.invalid"
    digest = (
        base64.urlsafe_b64encode(hashlib.sha256(address.encode()).digest())
        .decode()
        .rstrip("=")
    )
    sql(
        f"\\set subject operator-lab\n\\set address {address}\n\\set digest {digest}\n\\set sender sender@example.invalid\nbegin;\n"
        + (ROOT / "deploy/server/runtime/owner.sql").read_text()
        + "\ncommit;"
    )
    for i, ws in enumerate(MEMBERS):
        sql(
            f"insert into accounts(issuer,sub,email,ws) values('test','m{i}','m{i}@example.invalid','{ws}'); insert into assistants(ws) values ('{ws}');"
        )
    sql(f"""insert into outbound_tasks(ws,dedupe,original,title)
        values('{MEMBERS[3]}',gen_random_uuid(),'fixture','Existing private draft')""")
    _, approved = review(rows)

    def apply(entries, expected=approved):
        snapshot, _ = review(entries)
        text = f"\\set operator_id {admin}\n\\set approved {expected}\n\\set assignments '{snapshot}'\n"
        sql(text + (ROOT / "deploy/server/runtime/assigned.sql").read_text())

    def denied(entries, expected=approved):
        try:
            apply(entries, expected)
        except sp.CalledProcessError:
            return
        raise AssertionError("unexpected claim")

    denied([dict(rows[0], workspace=MEMBERS[1]), dict(rows[1], workspace=MEMBERS[0])])
    missing = [rows[0], dict(rows[1], workspace=str(uuid4()))]
    denied(missing, review(missing)[1])
    assert sql("select count(*) from assignments") == "0"
    assert sql("select count(*) from pg_roles where rolname like 'gate_%'") == "0"
    # Verify a successful two-line batch without consuming the two identities.
    snapshot, _ = review(rows)
    script = (ROOT / "deploy/server/runtime/assigned.sql").read_text().rstrip()
    assert script.endswith("commit;\n\\endif")
    assert (
        sql(
            f"\\set operator_id {admin}\n\\set approved {approved}\n\\set assignments '{snapshot}'\n"
            + "\\set managed_install 1\nbegin;\n"
            + script
            + "\n"
            + "select count(*) from assignments; rollback;"
        )
        == "2"
    )
    assert sql("select count(*) from assignments") == "0"
    # First installation, then addition with a populated line inventory.
    for row in rows:
        apply([row], review([row])[1])
    denied(rows)
    assert (
        sql(f"""select count(*) from outbound_tasks where ws='{MEMBERS[3]}'
         and title='Existing private draft' and state='draft'""")
        == "1"
    )
    assert sql("select count(*) from assignments") == "2"
    sql((ROOT / "deploy/server/runtime/fleet.sql").read_text())
    for row in rows:
        role = "gate_" + UUID(row["assignment"]).hex
        assert (
            sql(f"set role {role}; select pin from {role}.pilot_route")
            == row["assignment"]
        )
        assert (
            sql(f"select has_table_privilege('{role}','carrier_routes','select')")
            == "f"
        )
        other = next(r for r in rows if r != row)
        other_role = "gate_" + UUID(other["assignment"]).hex
        assert (
            sql(f"select has_schema_privilege('{role}','{other_role}','usage')") == "f"
        )
    print(
        "PASS atomic denials, additive assignments, preserved draft and scoped gateway grants",
        flush=True,
    )


def exercise(
    c,
    docker,
    inside,
    sql,
    until,
    project,
    rows,
    managed=False,
    keys=None,
    telegram=False,
):
    tokens = []
    for sub in ("operator-lab", "m0", "m1", "m2", "m3"):
        token = secrets.token_urlsafe(32)
        tokens.append(token)
        digest = (
            base64.urlsafe_b64encode(hashlib.sha256(token.encode()).digest())
            .decode()
            .rstrip("=")
        )
        sql(
            f"insert into sessions(token,uid) select '{digest}',id from accounts where sub='{sub}'"
        )
    ids = [row["assignment"] for row in rows]

    def ui(action):
        fleet = action in (
            "fleet",
            "busy",
            "restore",
            "issue",
            "confirm1",
            "confirm2",
            "resumed",
            "stop",
            "busy-old",
            "retire",
        )
        result = c(
            "run",
            "--no-deps",
            "--rm",
            "-T",
            "--entrypoint",
            "node",
            "browser",
            "--input-type=module",
            "-e",
            (
                ROOT
                / (
                    "checks/fleet_browser.mjs"
                    if fleet
                    else "checks/assigned_browser.mjs"
                )
            ).read_text(),
            stdin=json.dumps(
                {"action": action, "tokens": tokens, "ids": ids, "managed": managed}
            ),
            check=False,
        )
        if result.returncode:
            print(
                "browser step",
                action,
                re.findall(r"eval1\]:(\d+)", result.stderr)[-3:],
                flush=True,
            )
            raise AssertionError("browser")
        if action == "issue":
            assert re.fullmatch("[0-9]{6}", result.stdout)
            return result.stdout
        for line in result.stdout.splitlines():
            width, raw = line.split()
            if re.fullmatch(r"(form|admin|fees|member)-(390|1366)", width):
                (ROOT / (width + ".png")).write_bytes(
                    base64.b64decode(raw, validate=True)
                )
                continue
            assert width in ("390", "1366")
            (ROOT / (("fleet-" if fleet else "routes-") + width + ".png")).write_bytes(
                base64.b64decode(raw, validate=True)
            )

    def status(i, rev, state):
        return (
            sql(f"""select revision={rev} and applied=revision and status='{state}'
           and observed>clock_timestamp()-interval '10 seconds' and heartbeat>clock_timestamp()-interval '8 seconds'
           from carrier_routes where pin='{ids[i]}'""")
            == "t"
        )

    until(
        lambda: (
            sql(
                "select count(*) from carrier_routes where observed is not null and heartbeat is null"
            )
            == "2"
        )
    )
    ipc = ("-v", project + "_live_ipc:/live", "-v", project + "_report_ipc:/report")
    owner = f"{os.geteuid()}:{os.getegid()}"
    if managed and os.geteuid() != 0:
        # The runner owns the 0400 snapshot, including rotations after boot.
        # Initialize only the two disposable socket volumes before mounting keys.
        docker(
            "run",
            "--rm",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--cap-add=CHOWN",
            "--security-opt=no-new-privileges",
            *ipc,
            "--entrypoint",
            "/bin/chown",
            project + "-models",
            owner,
            "/live",
            "/report",
        )
    docker(
        "run",
        "--network",
        "none",
        "--name",
        project + "-relay",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=32",
        "--memory=256m",
        *ipc,
        *(
            [
                "--user",
                owner,
                "-v",
                str(keys / "openai") + ":/run/secrets/openai:ro",
                "-v",
                str(keys / "readers/openai") + ":/run/provider:ro",
            ]
            if managed
            else []
        ),
        "-d",
        project + "-models",
        *(["managed"] if managed else []),
    )
    until(lambda: all(status(i, 0, "off") for i in range(2)))
    if managed:
        from inventory import prepare

        # Publish one more generation after every container is already up.
        prepare(
            {
                "sip": [],
                "openai": [
                    {
                        "id": "after-boot",
                        "key": "sk-synthetic-test-after-boot",
                        "roles": ["report"],
                    }
                ],
            },
            keys,
            {"alba_desk", "bravo_desk"},
        )
        ui("fleet")
        until(lambda: status(0, 1, "off"))
    ui("start")
    until(
        lambda: (
            status(0, 2 if managed else 1, "registered") and status(1, 1, "registered")
        )
    )
    if managed:
        ui("busy")
        assert "newlogin line1 B " in inside("peer", "cat", "/tmp/registrar-confirmed")
    print("PASS two independent registrations through the operator UI", flush=True)

    def handset(i, suffix, digits=None):
        raw = inside("peer" + suffix, "cat", "/tmp/loopback-contact")
        did = rows[i]["did"]
        match = re.fullmatch(
            r"<sip:" + re.escape(did) + r"@[0-9.]+:5060;line=([A-Za-z0-9._~-]+)>", raw
        )
        assert match
        gateway = c("ps", "-q", "asterisk" + suffix).stdout.strip()
        assert re.fullmatch("[a-f0-9]{64}", gateway)
        result = docker(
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
            "verify" if digits else str(i),
            *(["pcma"] if i else []),
            stdin=f"sip:{did}@127.0.0.1:5060;line="
            + match[1]
            + (" " + digits if digits else ""),
            check=False,
        )
        if result.returncode:
            if digits:
                print(
                    "Verification state",
                    sql(
                        "select direct,attempts,verified is not null from challenges c join assignments a on c.assignment=a.id"
                    ),
                    flush=True,
                )
            print(
                "handset",
                i,
                re.findall(r'File "/checks/([a-z_.]+)", line ([0-9]+)', result.stderr)[
                    -3:
                ],
            )
        assert result.returncode == 0
        if not digits:
            assert "speech delivered 1" in result.stdout

    for i, suffix in enumerate(("", "2")):
        handset(i, suffix)
        until(
            lambda i=i: (
                sql(
                    f"select count(*) from calls where ws='{MEMBERS[i]}' and outcome='complete' and summary is not null"
                )
                == "1"
            ),
            42,
        )
        if i:
            sql(f"update carrier_routes set carrier='drift' where pin='{ids[1]}'")
            until(
                lambda: (
                    sql(
                        f"select enabled and status='blocked' from carrier_routes where pin='{ids[1]}'"
                    )
                    == "t"
                )
            )
            assert inside("peer2", "cat", "/tmp/registrar-confirmed").endswith(
                "line1 A 0"
            )
        ui(str(i))
        if i:
            assert (
                sql(
                    f"select not enabled and revision=2 from carrier_routes where pin='{ids[1]}'"
                )
                == "t"
            )
            sql(f"update carrier_routes set carrier='bravo' where pin='{ids[1]}'")
        until(lambda i=i: status(i, 3 if managed and not i else 2, "off"))
        assert inside("peer" + suffix, "cat", "/tmp/registrar-confirmed").endswith(
            "line1 B 0" if managed and not i else "line1 A 0"
        )
        if not i:
            assert status(1, 1, "registered")
            # Drift in an offline service must not prevent withdrawal of a healthy one.
            sql(f"update carrier_routes set carrier='drift' where pin='{ids[0]}'")
    if managed:
        sql(f"update carrier_routes set carrier='alba' where pin='{ids[0]}'")
        logs = docker("logs", project + "-relay").stdout
        assert "used live voice-next" in logs and "used report reports-next" in logs
        assert (
            sql(
                f"select rate='incoming-{ids[0]}-2' and estimate=143500 from budgets where ws='{MEMBERS[0]}'"
            )
            == "t"
        )
        # Live 10 s, Astra 40 in / 30 out. One currency per supplier.
        assert (
            sql(
                f"select live_usd=8334 and astra_usd=1520 and unpriced=0 "
                f"and (select s.initial_hold from slots s where s.id=charges.id)=143500 "
                f"from charges where ws='{MEMBERS[0]}'"
            )
            == "t"
        )
        sql(f"update slots set state='blocked' where ws='{MEMBERS[0]}'")
        ui("busy-old")
        sql(f"update slots set state='closed' where ws='{MEMBERS[0]}'")
        assert (
            sql(
                f"select profile->>'live' from carrier_history where pin='{ids[0]}' and version=2"
            )
            == "voice-next"
        )
        if telegram:
            sql(f"""insert into bindings(ws,chat,browser,expires,confirmed,full_text)
                values ('{MEMBERS[0]}',4003,'expired-owner',now()+interval '1 hour',true,true)""")
        ui("restore")
        if telegram:
            assert (
                sql(
                    f"select revoked is not null from bindings where ws='{MEMBERS[0]}' and chat=4003"
                )
                == "t"
            )
        assert sql(f"select state from lines where ingress='alba_desk'") == "pending"
        ui("resumed")
        until(lambda: status(0, 7, "registered"))
        assert (
            "line1 A "
            in inside("peer", "cat", "/tmp/registrar-confirmed").splitlines()[-1]
        )
        for stage in ("confirm1", "confirm2"):
            print("Checking pending route", stage, flush=True)
            handset(0, "", ui("issue"))
            ui(stage)
            assert sql("select count(*) from calls") == "2"
            assert sql("select count(*) from pilot_reports") == "2"
            assert sql("select count(*) from slots") == "2"
        assert (
            sql(
                f"select profile is null and recipient<>pin and exists(select from incoming_ready where id=recipient) from carrier_routes where pin='{ids[0]}'"
            )
            == "t"
        )
        assert (
            sql(
                f"select profile->>'live' from pilot_reports where assignment='{ids[0]}'"
            )
            == "voice-next"
        )
        assert (
            sql(
                f"select ws from assignments where id=(select recipient from carrier_routes where pin='{ids[0]}')"
            )
            == MEMBERS[2]
        )
        print(
            "PASS rotated PJSIP + both model roles, pinned pricing, rollback and quarantine",
            flush=True,
        )
    ui("read")
    assert sql("select count(*) from calls") == "2"
    assert sql("select count(*) from outbound_tasks where state<>'draft'") == "0"
    assert sql("select count(*) from jobs where kind='send'") == "0"
    assert sql("select count(*) from outbox") == "0"
    assert sql("select count(*) from jobs where state='done' and kind='summary'") == "2"
    if managed:
        if telegram:
            from notification_flow import Notifications

            def node(script, data):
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
                    script,
                    stdin=data,
                ).stdout.strip()

            notify = Notifications(
                project, docker, sql, node, tokens[3], tokens[0], until, subject="m2"
            )
            notify.link(False)
            assert sql("select ws from bindings where revoked is null") == MEMBERS[2]
        handset(0, "")
        until(
            lambda: (
                sql(
                    f"select count(*) from calls where ws='{MEMBERS[2]}' and outcome='complete' and summary is not null"
                )
                == "1"
            ),
            42,
        )
        ui("reread")
        if telegram:
            notify.first()
            assert sql("select ws from outbox") == MEMBERS[2]
            assert sql("select ws from jobs where kind='send'") == MEMBERS[2]
            assert sql("select count(*) from bindings where revoked is null") == "0"
            print(
                "PASS old binding revoked and only the new member received the private notification",
                flush=True,
            )
        assert (
            sql(f"select estimate=200000 from budgets where ws='{MEMBERS[2]}'") == "t"
        )
        ui("stop")
        until(lambda: status(0, 8, "off"))
        ui("retire")
        assert sql("select count(*) from retired_accounts") == "1"
        assert sql("select count(*) from calls") == "3"
        print(
            "PASS direct and forwarded DTMF, third private report after reassignment, old IDs denied",
            flush=True,
        )
        # After the real call assertions, make a distinct pagination fixture.
        sql(f"""insert into calls(ws,id,assignment,ver,settings,started,ended,summary)
          select a.ws,gen_random_uuid(),a.id,a.ver,'{{}}', now()-n*interval '3 seconds',
                 now(),'synthetic-'||n
          from assignments a cross join generate_series(1,31) as n
          where a.ws='{MEMBERS[2]}' and a.ended is null order by n""")
        ui("clock")
        print("PASS 31 reverse-clock fixtures and one call across two inbox pages")
    assert sql("select not enabled and revision=0 from pilot_route") == "t"
    print(
        "PASS 4 members + separate operator, private reports, scoped withdrawal",
        flush=True,
    )
