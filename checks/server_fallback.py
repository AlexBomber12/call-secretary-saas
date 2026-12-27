"""Prove the old closed server profile still runs after the two calls."""


def restore(c, docker, inside, sql, until, project):
    assert (
        sql(
            "select not enabled and status='off' and confirmed_revision is null from pilot_route"
        )
        == "t"
    )
    assert sql("select count(*) from jobs where state in ('pending','running')") == "0"
    assert sql("select count(*) from calls where summary is not null") == "2"
    before = inside("peer", "cat", "/tmp/registrar-confirmed")
    assert before.endswith("pilot001 line1 A 0")
    roles = ("api", "voice", "asterisk", "web")
    c("stop", *roles)
    # The handset harness removes its relay in finally, before returning.
    assert not docker(
        "ps", "-aq", "--filter", f"name=^/{project}-relay$"
    ).stdout.strip()
    c("build", "asterisk", previous=True, wait=240)
    c(
        "up",
        "-d",
        "--force-recreate",
        "--no-deps",
        "--no-build",
        "--pull",
        "never",
        *roles,
        previous=True,
    )
    until(
        lambda: (
            sql("""select not enabled and status='off' and heartbeat>now()-interval '4 seconds'
        and observed>now()-interval '4 seconds' from pilot_route""")
            == "t"
        )
    )
    for role in ("api", "voice", "asterisk"):
        inside(role, "test", "!", "-e", "/run/secrets/inbound")
    c(
        "run",
        "--no-deps",
        "--rm",
        "-T",
        "--entrypoint",
        "node",
        "browser",
        "--input-type=module",
        "-e",
        """
    import https from 'node:https';
    const origin='https://hellofor.me';
    const req=https.request(origin+'/api/v1/admin/pilot', {method:'POST',
       rejectUnauthorized:false,headers:{origin,'x-csrf':'1'}}, response=>{
       if(response.statusCode!==403)process.exit(1);response.resume()});
    req.end();
    """,
    )
    assert inside("peer", "cat", "/tmp/registrar-confirmed") == before
    assert sql("select count(*) from calls where summary is not null") == "2"
    assert sql("select count(*) from jobs where state='unknown' and attempts=1") == "1"
    print(
        "PASS closed profile rollback, POST locked, two reports and ambiguous receipt retained",
        flush=True,
    )
