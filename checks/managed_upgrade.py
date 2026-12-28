"""Exercise installation and the admin enable fence with an isolated, temporary cluster."""

import json
import secrets
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "deploy/server"))
import managed


def run(root):
    name = "csmig" + secrets.token_hex(7)

    def docker(*args, data=None, check=True):
        return sp.run(
            ["docker", "--context", "default", *args],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=check,
            input=data,
            timeout=240,
        )

    def sql(text, ok=True):
        result = docker(
            "exec",
            "-u",
            "postgres",
            "-i",
            name,
            "psql",
            "-XqAt",
            "-v",
            "ON_ERROR_STOP=1",
            "-d",
            "family",
            data=text,
            check=False,
        )
        if ok and result.returncode:
            print("migration error", result.stderr.splitlines()[0][:130], flush=True)
        assert (result.returncode == 0) == ok
        return result.stdout.strip()

    for key in ("cs_api", "cs_gateway", "cs_voice", "primary"):
        (root / key).write_text(secrets.token_hex(32))
        (root / key).chmod(0o444)
    pin = {
        "carrier": "ehiweb",
        "assignment": str(uuid4()),
        "ingress": "ehiweb",
        "did": "+390600004",
        "continuous": True,
        "hold_micro_eur": 200000,
    }
    (root / "inbound").write_text(json.dumps(pin))
    managed.prepare(root)
    docker(
        "build",
        "-f",
        "deploy/server/Dockerfile",
        "--target",
        "pilotdb",
        "-t",
        name,
        ".",
    )
    try:
        # Keep the new gateway password out of the cluster's mounts.
        mounts = [
            arg
            for key in ("cs_api", "cs_gateway", "cs_voice", "primary")
            for arg in ("-v", str(root / key) + ":/run/secrets/" + key + ":ro")
        ]
        docker(
            "run",
            "--name",
            name,
            "--network",
            "none",
            "--rm",
            "-d",
            *mounts,
            "-e",
            "POSTGRES_DB=family",
            "-e",
            "POSTGRES_PASSWORD_FILE=/run/secrets/primary",
            "-e",
            "POSTGRES_INITDB_ARGS=--auth-local=peer",
            name,
            "postgres",
            "-c",
            "listen_addresses=",
        )
        for _ in range(80):
            if (
                docker(
                    "exec",
                    name,
                    "sh",
                    "-ec",
                    'test "$(cat /proc/1/comm)" = postgres && test -S /var/run/postgresql/.s.PGSQL.5432',
                    check=False,
                ).returncode
                == 0
            ):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("cluster not ready")
        import telegram_release

        # This temporary database initially has every migration. Emulate the
        # previous API schema and run the actual Telegram installer SQL twice.
        migrations = managed.HERE.parents[1] / "migrations"
        old_view = (
            (migrations / "023_live.sql")
            .read_text()
            .split("create or replace view charges as")[1]
        )
        sql(f"""alter table calls drop column arrival;
          drop view charges;
          drop table line_fees;
          alter table metering drop column cached, drop column written, drop column model;
          alter table slots drop column report_skipped, drop column price_book, drop column initial_hold;
          create view charges as {old_view}
          grant select on charges to cs_api;""")
        for _ in range(2):
            sql(telegram_release.upgrade_sql())
        for file in ("inbound.sql", "continuous.sql"):
            sql((managed.HERE / "runtime" / file).read_text())
        operator, ws = str(uuid4()), str(uuid4())
        sql(f"""insert into accounts(id,issuer,sub,email,ws,admin) values('{operator}','local:operator','operator-lab','owner@example.invalid','{ws}',true);
        insert into assistants(ws) values ('{ws}');""")
        install = managed.migration(root, pin, operator, ws)
        assert install.count("revoke update(revision)") == 1
        sql(
            install.replace(
                "revoke update(revision)", "select 1/0; revoke update(revision)"
            ),
            False,
        )
        assert (
            sql(
                "select not exists(select from assignments) and to_regclass('carrier_routes') is null"
            )
            == "t"
        )
        sql(install)
        assert sql(managed.off(pin)) == "t"

        def permission():
            return sql(
                "select has_column_privilege('cs_api','carrier_routes','revision','update')"
            )

        assert permission() == "f"
        sql(managed.unlock(pin), False)
        assert permission() == "f"
        login = "gate_" + pin["assignment"].replace("-", "")
        sql(f"""set role {login};
        update {login}.pilot_route set observed=clock_timestamp();
        reset role;set role cs_voice;
        update carrier_routes set heartbeat=clock_timestamp();""")
        assert sql(managed.off(pin, True)) == "t"
        sql(managed.unlock(pin))
        assert permission() == "t"
        sql("set role cs_api; update carrier_routes set revision=1,enabled=true")
        assert sql(managed.off(pin)) == "f"
        sql("set role cs_api; update carrier_routes set revision=2,enabled=false")
        assert sql(managed.off(pin)) == "f"
        sql(f"set role {login}; update {login}.pilot_route set applied=2")
        assert sql(managed.off(pin)) == "t"
        print("PASS isolated initial migration, disabled before health, rollback fence")
        # Price oracle in micro-USD. A EUR hold and invoice are independent.
        call = str(uuid4())
        fixture = f"""begin;
            insert into slots(id,ws,hold,rate,state,price_book,initial_hold)
              values('{call}','{ws}',200000,'test','closed','openai-standard-2026-12',200000);
            select live_usd is null and astra_usd is null and unpriced=1
              from charges where id='{call}';
            insert into live_receipts values('{call}','gpt-live-1.2',60000);
            select live_usd=50000 and astra_usd is null and unpriced=1
              from charges where id='{call}';
            insert into metering(id,provider,event,input,output,model,cached,written)
              values('{call}','responses','synthetic',1000,120,'gpt-6.3-astra',200,100);
            insert into invoices(id,provider,ref,amount,actor)
              values('{call}','openai','synthetic',42000,'{operator}');
            select live_usd=50000 and astra_usd=11480 and unpriced=0
               and estimate=200000 and invoiced=42000 and budget=200000
              from charges where id='{call}';
            insert into usage_events values('{call}','test',200000);
            update slots set hold=0,spent=42000 where id='{call}';
            select reserved_eur=200000 and budget=42000 from charges where id='{call}';
            delete from usage_events where id='{call}';
            select reserved_eur=200000 and budget=42000 from charges where id='{call}';
            update metering set cached=950 where id='{call}';
            select astra_usd is null and unpriced=1 from charges where id='{call}';
            update metering set cached=null where id='{call}';
            select astra_usd is null and unpriced=1 from charges where id='{call}';
            update metering set input=1024,cached=0,written=null where id='{call}';
            select astra_usd is null and unpriced=1 from charges where id='{call}';
            update metering set input=40,cached=null,written=null where id='{call}';
            select astra_usd=5120 and unpriced=0 from charges where id='{call}';
            update metering set model='unknown',cached=0 where id='{call}';
            select astra_usd is null and unpriced=1 from charges where id='{call}';
            update slots set report_skipped=true where id='{call}';
            select astra_usd is null and unpriced=1 from charges where id='{call}';
            delete from metering where id='{call}';
            select astra_usd=0 and unpriced=0 from charges where id='{call}';
            update slots set price_book=null where id='{call}';
            select live_usd is null and astra_usd is null and unpriced=1
              from charges where id='{call}';rollback;"""
        assert sql(fixture).splitlines() == ["t"] * 13
        print(
            "PASS provider currencies, cache writes, pricing gaps and invoice separation"
        )
        # A committed call may have an earlier wall time than its predecessor.
        # Roll the synthetic history back once the order and upgrade are verified.
        seed = f"""insert into calls(ws,id,assignment,ver,settings,started,ended,summary)
          select '{ws}',gen_random_uuid(),'{pin["assignment"]}',1,'{{}}',
                 now()-n*interval '3 seconds',now(),n::text
          from generate_series(1,3) as n order by n;"""
        order = "select string_agg(summary,',' order by arrival desc) from calls;"
        assert sql("begin;" + seed + order + "rollback;") == "3,2,1"
        upgrade = (managed.HERE.parents[1] / "migrations/029_arrival.sql").read_text()
        assert (
            sql(
                "begin;alter table calls drop column arrival;"
                + seed
                + upgrade
                + upgrade
                + order
                + "rollback;"
            )
            == "1,2,3"
        )
        print("PASS clock reversal and historical order on repeated migration")
    finally:
        docker("rm", "-f", name, check=False)
        docker("image", "rm", name, check=False)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
