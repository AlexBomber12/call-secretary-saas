"""Only opaque lengths and digests can be stored in this external PostgreSQL cluster."""

import os, subprocess
from pathlib import Path

assert os.environ["VM_ONLY"] == "ramfs" and os.listdir("/sys/class/net") == ["lo"]


def witness(query, role="cs_checkpoint", deny=False):
    r = subprocess.run(
        [
            "psql",
            "-XAtq",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            role,
            "-p",
            "5433",
            "-d",
            "checkpoint_test",
            "-c",
            query,
        ],
        text=True,
        capture_output=True,
    )
    if deny:
        assert r.returncode and (
            "permission denied" in r.stderr or "invalid checkpoint" in r.stderr
        )
    else:
        assert not r.returncode
    return r.stdout.strip()


def latest():
    row = witness(
        "select end_byte,digest from checkpoints order by end_byte desc limit 1"
    )
    n, digest = row.split("|")
    return int(n), digest


def verify_privileges():
    size, digest = latest()
    assert size > 0 and len(digest) == 43
    witness("delete from checkpoints", deny=True)
    witness("update checkpoints set digest=repeat('a',43)", deny=True)
    witness("truncate checkpoints", deny=True)
    witness(
        "insert into checkpoints values(0,1,repeat('b',43),repeat('c',43))", deny=True
    )
    assert latest() == (size, digest)
    print("PASS independent checkpoint monotonicity and append-only role")
