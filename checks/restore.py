"""Isolated test only. No roles are re-enabled by restore."""

import base64, hashlib, os, uuid, subprocess
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

assert os.environ["VM_ONLY"] == "ramfs" and os.listdir("/sys/class/net") == ["lo"]


def backup():
    raw = subprocess.check_output(
        ["pg_dump", "--no-owner", "--no-privileges", "family_test"]
    )
    key = AESGCM.generate_key(bit_length=256)
    iv = os.urandom(12)
    encrypted = AESGCM(key).encrypt(iv, raw, b"family-test")
    assert b"marker-" not in encrypted
    return key, iv, encrypted


def plan(data, watermark, checkpoint):
    actual = (
        base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
    )
    if not data or len(data) != watermark or checkpoint != (len(data), actual):
        raise ValueError("incomplete")
    result = []
    size = 0
    for line in data.splitlines(keepends=True):
        seq, action, target, digest = line.decode().split()
        row = f"{seq} {action} {target}"
        if (
            int(seq) != size
            or base64.urlsafe_b64encode(hashlib.sha256(row.encode()).digest())
            .decode()
            .rstrip("=")
            != digest
        ):
            raise ValueError("gap")
        if action == "delete":
            result.append(str(uuid.UUID(target)))
        size += len(line)
    return result


def substitute(data):
    first, rest = data.split(b"\n", 1)
    seq, action, _, _ = first.split()
    row = b" ".join((seq, action, str(uuid.uuid4()).encode()))
    digest = base64.urlsafe_b64encode(hashlib.sha256(row).digest()).rstrip(b"=")
    changed = row + b" " + digest + b"\n" + rest
    assert len(changed) == len(data) and changed != data
    return changed


def inspect(snapshot, name, deleted, kept):
    assert name in ("old_copy", "new_copy")
    subprocess.run(["createdb", name], check=True)

    def psql(q):
        return subprocess.check_output(
            ["psql", "-XAtq", "-v", "ON_ERROR_STOP=1", name], input=q
        ).strip()

    key, iv, blob = snapshot
    # Deny new application connections even if a dump changes object grants.
    psql(f"revoke connect on database {name} from public".encode())
    psql(AESGCM(key).decrypt(iv, blob, b"family-test"))
    assert psql(b"select count(*) from ai_grants") == (
        b"1" if name == "old_copy" else b"0"
    )
    psql(b"""begin; update accounts set disabled=true; truncate sessions,flows,oauth_pending,oauth_secrets,mail_codes,vault_values,invites,challenges,link_index,ai_grants,ai_subscriptions,ai_events,permitted_questions;
 update outbound_tasks set state='unknown',version=version+1 where state='calling';
 delete from sip_changes where outcome in ('pending','blocked');
 update vault_slots set state='failed';
 update bindings set revoked=now(),link=null,confirmed=false;
 update lines set state='quarantine' where state!='retired';
 update jobs set state='blocked',fence=null;
 update slots set state='blocked' where state='active';commit;""")
    assert psql(f"select count(*) from calls where id='{deleted}'".encode()) == (
        b"1" if name == "old_copy" else b"0"
    )
    assert psql(b"select count(*) from utterances where body like 'marker-8 / %'") == (
        b"1" if name == "old_copy" else b"0"
    )
    # pg_dump excludes grants. Recreate only the two SELECT grants for an RLS probe.
    ws = uuid.UUID(psql(f"select ws from calls where id='{kept}'".encode()).decode())
    psql(b"grant select on calls,utterances to cs_api")
    for scope, expected in [(ws, b"1"), (uuid.uuid4(), b"0")]:
        assert (
            psql(
                f"""begin; set local role cs_api; set local app.ws='{scope}';
        select count(*) from calls join utterances using(ws,id) where id='{kept}' and body='marker-106 / desk1' and summary=body; rollback;""".encode()
            )
            == expected
        )
    print("PASS pre-replay retention and scoped read", name)
    data = Path("/ledger/events").read_bytes()
    mark = int(Path("/ledger/watermark").read_text())
    from checkpoint import latest

    observed = latest()
    previous = b"".join(data.splitlines(keepends=True)[:-1])
    for damaged, local in [
        (substitute(data), mark),
        (data[:-1], mark),
        (previous, len(previous)),
        (data, mark - 1),
    ]:
        try:
            plan(damaged, local, observed)
        except ValueError:
            assert (
                psql(
                    b"select bool_and(not has_database_privilege(rolname,current_database(),'CONNECT')) from pg_roles where rolname in ('cs_api','cs_voice')"
                )
                == b"t"
            )
            assert psql(b"select count(*) from lines where state='active'") == b"0"
            assert psql(b"select count(*) from jobs where state!='blocked'") == b"0"
        else:
            raise AssertionError("rollback allowed")
    ids = plan(data, mark, observed)
    assert latest() == observed
    assert deleted in ids
    for cid in ids:
        psql(f"delete from calls where id='{cid}'".encode())
    for table in [
        "sessions",
        "accounts where not disabled",
        "ai_grants",
        "ai_subscriptions",
        "ai_events",
        "invites",
        "challenges",
        "flows",
        "mail_codes",
        "oauth_pending","oauth_secrets",
        "vault_values",
        "sip_changes where outcome in ('pending','blocked')",
        "vault_slots where state!='failed'",
        "jobs where state!='blocked'",
        "lines where state='active'",
        "bindings where revoked is null",
    ]:
        assert psql(("select count(*) from " + table).encode()) == b"0"
    for table in ("calls", "utterances", "jobs", "outbox"):
        assert (
            psql(f"select count(*) from {table} where id='{deleted}'".encode()) == b"0"
        )
    assert psql(f"select count(*) from calls where id='{kept}'".encode()) == b"1"
    assert (
        psql(
            b"select count(*) from utterances where body like 'marker-8 / %' or body like 'marker-103 / %'"
        )
        == b"0"
    )
    assert (
        psql(
            b"select count(*) from calls where summary like 'marker-8 / %' or summary like 'marker-103 / %'"
        )
        == b"0"
    )
    print("PASS isolated encrypted restore", name, "tokens suppressed, gap denied")
