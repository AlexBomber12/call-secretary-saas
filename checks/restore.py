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


def inspect(snapshot, name, deleted, kept):
    assert name in ("old_copy", "new_copy")
    subprocess.run(["createdb", name], check=True)

    def psql(q):
        return subprocess.check_output(
            ["psql", "-XAtq", "-v", "ON_ERROR_STOP=1", name], input=q
        ).strip()

    key, iv, blob = snapshot
    psql(AESGCM(key).decrypt(iv, blob, b"family-test"))
    psql(b"""begin; truncate sessions,flows,invites,challenges,link_index;
 update bindings set revoked=now(),link=null,confirmed=false;
 update lines set state='quarantine' where state!='retired';
 update jobs set state='blocked',fence=null;
 update slots set state='blocked' where state='active';commit;""")
    data = Path("/ledger/events").read_bytes()
    mark = int(Path("/ledger/watermark").read_text())
    from checkpoint import latest

    observed = latest()
    previous = b"".join(data.splitlines(keepends=True)[:-1])
    for damaged, local in [
        (data[:-1], mark),
        (previous, len(previous)),
        (data, mark - 1),
    ]:
        try:
            plan(damaged, local, observed)
        except ValueError:
            pass
        else:
            raise AssertionError("rollback allowed")
    ids = plan(data, mark, observed)
    assert latest() == observed
    assert deleted in ids
    for cid in ids:
        psql(f"delete from calls where id='{cid}'".encode())
    for table in [
        "sessions",
        "invites",
        "challenges",
        "flows",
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
