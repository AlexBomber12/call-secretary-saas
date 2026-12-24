"""Run locally as the trusted database operator. Never pass a login ticket in argv."""

import hashlib
import re
import secrets
from base64 import urlsafe_b64encode


def issue(execute, action, subject):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,62}", subject):
        raise ValueError("invalid operator identity")
    if action not in ("bootstrap", "ticket"):
        raise ValueError("invalid operation")
    ticket = secrets.token_urlsafe(32)
    digest = (
        urlsafe_b64encode(hashlib.sha256(ticket.encode()).digest()).decode().rstrip("=")
    )
    create = ""
    if action == "bootstrap":
        create = f"""
        lock table accounts in share row exclusive mode;
        do $$ begin
          if exists(select from accounts where admin) then raise exception 'already initialized'; end if;
        end $$;
        insert into accounts(issuer,sub,email,admin)
          values('local:operator','{subject}','{subject}@operator.invalid',true);
        insert into audit(actor,action) select id,'pilot.bootstrap' from accounts where admin;
        """
    result = execute(f"""
        begin;
        {create}
        with owner as (select id from accounts where issuer='local:operator' and sub='{subject}'
                       and admin and not disabled for update),
        ticket as (insert into pilot_ticket(digest,actor,expires)
          select '{digest}',id,clock_timestamp()+interval '3 minutes' from owner
          on conflict (actor) do update set digest=excluded.digest,expires=excluded.expires returning actor)
        insert into audit(actor,action) select actor,'pilot.ticket' from ticket returning 'issued';
        commit;
    """)
    if result.strip() != "issued":
        raise RuntimeError("operator unavailable")
    return ticket


if __name__ == "__main__":
    import os
    import subprocess
    import sys
    from pathlib import Path

    if not sys.stdout.isatty() or len(sys.argv) != 3:
        raise SystemExit(
            "Use a private terminal: provision.py bootstrap|ticket operator-id"
        )

    def local(sql):
        return subprocess.run(
            [
                "docker",
                "--context",
                "default",
                "compose",
                "--env-file",
                "/dev/null",
                "-f",
                str(Path(__file__).with_name("compose.yaml").resolve()),
                "-p",
                "cs-operator",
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
            ],
            input=sql,
            capture_output=True,
            check=True,
            text=True,
            env={
                key: os.environ[key] for key in ("PATH", "PILOT_ORIGIN", "PILOT_KEYS")
            },
            timeout=12,
        ).stdout

    print(issue(local, *sys.argv[1:]))
