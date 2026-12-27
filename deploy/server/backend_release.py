"""Owner-run SERVER cutover. Only API and voice change. The gateway must stay off."""

import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import tarfile
import time
from pathlib import Path

ROOT = Path("/opt/cs-operator")
REV = "2da0c6a6c2888f13fba172dc029453ef972196bf"
ARCHIVE = "546de58b9434e22ca0755c73c8145efbf130e148351b675d620ff4738f729c99"
BEFORE = "a39ab0306c7e777b3a79e17629c393feda12e67264f8a28c8df07855a380e939"
AFTER = "0608a4c3206e71b8de4b852f3481d398df8e31922486f32482fcfb7b8b5ad81a"
PAIR = ("api", "voice")
BASELINE = {
    "api": ("cs-operator-hello-api:v1",),
    "voice": ("cs-operator-voice", "cs-operator-voice:latest"),
    "web": ("cs-operator-discovery-web:2da0c6a",),
}
UP = [
    "up",
    "-d",
    "--force-recreate",
    "--no-deps",
    "--pull",
    "never",
    "--no-build",
    *PAIR,
]

# PostgreSQL 17. Fingerprint catalog metadata only, without application rows.
SCHEMA = r"""select encode(sha256(convert_to(string_agg(x, E'\n' order by x collate "C"),'UTF8')),'hex') from (
select concat_ws('|',c.relname,c.relkind,pg_get_userbyid(c.relowner),c.relrowsecurity,c.relforcerowsecurity,
a.attnum,a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull,pg_get_expr(d.adbin,d.adrelid)) x
from pg_class c join pg_attribute a on a.attrelid=c.oid
left join pg_attrdef d on (d.adrelid,d.adnum)=(c.oid,a.attnum)
where c.relnamespace='public'::regnamespace and c.relkind in ('r','v','p') and a.attnum>0 and not a.attisdropped
union all select concat_ws('|',relname,pg_get_viewdef(oid),reloptions) from pg_class where relnamespace='public'::regnamespace and relkind='v'
union all select concat_ws('|',conrelid::regclass,conname,pg_get_constraintdef(oid)) from pg_constraint where connamespace='public'::regnamespace
union all select indexdef from pg_indexes where schemaname='public'
union all select concat_ws('|',tablename,policyname,cmd,roles,qual,with_check) from pg_policies where schemaname='public'
) structure"""
SAFE = """select count(*)=1 and bool_and(revision=0 and not enabled and status='off'
    and applied=revision and observed>clock_timestamp()-interval '10 seconds')
    and not exists(select from calls)
    and not exists(select from outbound_tasks where state='calling')
    and not has_table_privilege('cs_voice','approved_outbound','select')
    and (select pg_get_userbyid(relowner)='cs_outbound_locked' from pg_class
         where oid='approved_outbound'::regclass)
    and (select not rolcanlogin and not rolbypassrls and not rolsuper
         from pg_roles where rolname='cs_outbound_locked')
    from pilot_route"""


def transaction(ddl):
    def guard(digest):
        return f"""do $guard$
        begin
          if ({SAFE}) is not true or ({SCHEMA}) is distinct from '{digest}'
          then raise exception 'Unexpected schema or line state'; end if;
        end $guard$;"""

    return f"""\\set ON_ERROR_STOP on
begin;
set local lock_timeout='3s';
set local statement_timeout='15s';
lock table pilot_route in share row exclusive mode;
{guard(BEFORE)}
{ddl}
{guard(AFTER)}
commit;"""


def overlay(version):
    return {
        "services": {
            r: {"image": f"cs-operator-{r}:b028-{version}-{REV[:7]}"} for r in PAIR
        }
    }


def cutover(stop, migrate, launch, verify):
    try:
        stop()
        migrate()
        launch("new")
        verify("new")
    except BaseException:
        print("Restoring saved API and voice images", flush=True)
        launch("old")
        verify("old")
        print(
            "RESTORED previous binaries. Any committed additive schema remains.",
            flush=True,
        )
        raise


def prepare_tree(folder):
    archive = ROOT / "invite-2da0c6a/release.tgz"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE:
        raise RuntimeError("Expected the verified invitation release archive")
    with tarfile.open(archive) as f:
        f.extractall(folder, filter="data")
    return folder / ("call-secretary-saas-" + REV)


def backend(p, folder, tree, check_http, rollback):
    services = [
        "postgres",
        "witness",
        "asterisk",
        "web",
        "identity-relay",
        "site-tunnel",
    ]
    receipt = folder / "recovery.json"

    def cid(role, stopped=False):
        val = p.run(p.NEW + ["ps", "-aq" if stopped else "-q", role], True)
        p.need(val and val.isalnum(), "Service missing: " + role)
        return val

    def inspect(role, expr, stopped=False):
        return p.run(p.DOCKER + ["inspect", "-f", expr, cid(role, stopped)], True)

    def running():
        return {r: inspect(r, "{{.Image}}") for r in PAIR}

    def images(version):
        return {r: d["image"] for r, d in overlay(version)["services"].items()}

    def ids(version):
        return {
            r: p.run(p.DOCKER + ["image", "inspect", "-f", "{{.Id}}", name], True)
            for r, name in images(version).items()
        }

    def command(version):
        return p.NEW + ["-f", folder / (version + ".json")]

    def dependencies():
        return {s: cid(s) for s in services}

    def state():
        p.need(p.sql(SAFE) == "t", "Line, call or outbound privileges changed")
        return p.sql(SCHEMA)

    def check_model(version):
        p.need(
            json.loads((folder / (version + ".json")).read_text()) == overlay(version),
            "Overlay changed",
        )
        cfg = json.loads(p.run(command(version) + ["config", "--format", "json"], True))
        for role, mode, nets in (
            ("api", "site", {"edge", "identity"}),
            ("voice", "operator", {"media"}),
        ):
            s = cfg["services"][role]
            p.need(
                s["image"] == images(version)[role]
                and s["build"]["target"] == "runtime"
                and Path(s["build"]["context"]) == tree
                and s["command"] == ["/bin/" + role]
                and s["environment"] == {"MODE": mode, "ORIGIN": "https://hellofor.me"}
                and not s.get("privileged")
                and not s.get("ports")
                and s["read_only"]
                and set(s["networks"]) == nets
                and all(cfg["networks"][n]["internal"] for n in nets),
                "Unexpected service model: " + role,
            )

    def launch(version):
        check_model(version)
        p.need(ids(version) == saved[version], "Saved image changed")
        p.run(command(version) + UP)

    def verify(version):
        p.need(running() == saved[version], "Unexpected running images")
        # A previous process may still have a recent heartbeat. Observe a new one.
        pulse = "select heartbeat from pilot_route"
        initial = p.sql(pulse)
        for _ in range(45):
            if p.identity() == "0|f|off" and p.sql(pulse) != initial:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Stale voice or gateway")
        # Allow the web resolver's five-second API address cache to expire.
        for attempt in range(3):
            try:
                check_http()
                break
            except (OSError, RuntimeError):
                if attempt == 2:
                    raise
                time.sleep(3)
        p.need(
            p.preflight() == "0|f|off" and dependencies() == saved["unchanged"],
            "Unrelated services changed",
        )
        schema = state()
        p.need(
            schema in ([AFTER] if version == "new" else [BEFORE, AFTER]),
            "Unexpected database state",
        )
        print(
            "Verified",
            version,
            "schema",
            "028" if schema == AFTER else "027",
            "line off",
            flush=True,
        )

    def migrate():
        ddl = (tree / "migrations/028_booking.sql").read_text()
        result = subprocess.run(
            p.NEW
            + [
                "exec",
                "-T",
                "-u",
                "postgres",
                "postgres",
                "psql",
                "-XqAt",
                "-d",
                "family",
            ],
            input=transaction(ddl),
            env=p.ENV,
            check=False,
            capture_output=True,
            text=True,
            timeout=90,
        )
        p.need(result.returncode == 0, "Transaction refused. Check schema and locks.")
        print("Migration 028 committed", flush=True)

    if rollback:
        saved = json.loads(receipt.read_text())
        p.need(
            dependencies() == saved["unchanged"] and state() in (BEFORE, AFTER),
            "Changed deployment",
        )
        for r in PAIR:
            name = p.run(p.NEW + ["ps", "-aq", r], True)
            if name:
                p.need(
                    inspect(r, "{{.Image}}", True)
                    in (saved["old"][r], saved["new"][r]),
                    "Unexpected deployment",
                )
        launch("old")
        verify("old")
        return

    p.need(not receipt.exists(), "Existing release receipt")
    p.need(
        p.preflight() == "0|f|off" and state() == BEFORE, "Expected inactive 027 pilot"
    )
    for role, expected in BASELINE.items():
        p.need(
            inspect(role, "{{.Config.Image}}") in expected,
            "Unexpected baseline: " + role,
        )
    saved = {"old": running(), "unchanged": dependencies()}
    for version in ("old", "new"):
        (folder / (version + ".json")).write_text(json.dumps(overlay(version)))
        check_model(version)
    verify("old")
    for r, name in images("old").items():
        p.run(p.DOCKER + ["tag", saved["old"][r], name])
    p.need(ids("old") == saved["old"], "Previous image preservation failed")
    print(
        "Building the two release services while the previous pair is running",
        flush=True,
    )
    p.run(command("new") + ["build", *PAIR])
    saved["new"] = ids("new")
    p.need(all(saved["new"][r] != saved["old"][r] for r in PAIR), "Missing candidate")
    verify("old")
    p.need(state() == BEFORE and ids("old") == saved["old"], "Baseline changed")
    with receipt.open("x") as f:
        json.dump(saved, f)
        f.flush()
        os.fsync(f.fileno())
    print("Starting maintenance window", flush=True)
    cutover(lambda: p.run(p.NEW + ["stop", *PAIR]), migrate, launch, verify)
    print("READY API + voice " + REV + " / schema 028 / calls off", flush=True)


def main():
    import fcntl

    folder = Path(__file__).resolve().parent
    if (
        os.getuid() != 0
        or socket.gethostname().split(".")[0].lower() != "server"
        or folder != ROOT / "backend-028"
        or sys.argv[1:] not in (["install"], ["rollback"])
    ):
        raise SystemExit("Use the designated SERVER release directory")
    for d in (ROOT, folder):
        if d.is_symlink() or d.stat().st_uid or d.stat().st_mode & 0o077:
            raise SystemExit("Insecure release directory")
    os.umask(0o077)

    def interrupt(*args):
        raise SystemExit("Interrupted")

    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, interrupt)
    locks = [(ROOT / n).open("a") for n in ("site.lock", "login.lock")]
    for lock in locks:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    rollback = sys.argv[1] == "rollback"
    tree = folder / ("call-secretary-saas-" + REV) if rollback else prepare_tree(folder)
    sys.path.insert(0, str(tree / "deploy/server"))
    import upgrade_login as login

    p = login.previous()
    p.DIR = ROOT / "hello-v1"
    p.HOST = "hellofor.me"
    p.ENV["PILOT_ORIGIN"] = "https://hellofor.me"
    rt = tree / "deploy/server/runtime"
    p.NEW = p.BASE
    for f in (
        rt / "compose.yaml",
        ROOT / "carrier.json",
        rt / "site.yaml",
        p.DIR / "bridge.json",
        rt / "login.yaml",
        ROOT / "hello-discovery-v1/candidate.json",
        ROOT / "invite-2da0c6a/update.json",
    ):
        p.NEW = p.NEW + ["-f", f]
    backend(p, folder, tree, lambda: login.verify(p), rollback)


if __name__ == "__main__":
    main()
