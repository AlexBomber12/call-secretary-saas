"""Owner-run migration of the pinned ticket site. No carrier operations."""
import base64
import json
import socket
import uuid
import os
from pathlib import Path
import re
import signal
import sys

TREE = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(TREE/"deploy/server"))
import upgrade_login as login

HOST = "hellofor.me"
STATE = login.ROOT/"hello-v1"
CONNECT = ["up","-d","--no-deps","--force-recreate","--no-build","--pull","never","site-tunnel"]


def manifest(old, new, *, reuse=False):
    # Keep the existing URI and read-only pilot restrictions.
    cfg = (old.DIR/"site.cfg").read_text()
    new.need(cfg.count(old.HOST)==2 and "limit_except GET" in cfg and
             "proxy_read_timeout 6s;" in cfg and "return 421;" in cfg, "Unexpected previous proxy")
    proxy = new.DIR/"site.cfg"
    proxy.write_text(cfg.replace(old.HOST,HOST).replace("proxy_read_timeout 6s;","proxy_read_timeout 25s;"))
    proxy.chmod(0o444)
    rt=TREE/"deploy/server/runtime"
    bridge=new.bridge()
    if reuse:
        bridge["secrets"]["connector"]["file"]=str(old.DIR/"connector")
    for role in ("api","web"):
        bridge["services"][role]["image"]="cs-operator-hello-"+role+":v1"
    overlay=new.DIR/"bridge.json"
    overlay.write_text(json.dumps(bridge))
    return new.BASE+["-f",rt/"compose.yaml","-f",new.ROOT/"carrier.json","-f",rt/"site.yaml",
                     "-f",overlay,"-f",rt/"login.yaml"]


def tunnel_id(token):
    try:
        data=json.loads(base64.b64decode(token + "=" * (-len(token)%4),altchars=b"-_",validate=True))
        return str(uuid.UUID(data["t"]))
    except Exception:
        raise RuntimeError("Invalid tunnel token format") from None


def existing_connector(old, new):
    source=old.DIR/"connector"
    staged=new.DIR/"connector"
    new.need(source.is_file() and not source.is_symlink() and not staged.exists()
             and not staged.is_symlink(), "Missing or conflicting connector")
    if os.name == "posix":
        info=source.stat()
        new.need(info.st_uid == os.geteuid() and not info.st_mode & 0o022,
                 "Unsafe connector permissions")
    tunnel_id(source.read_text().strip())


def separate_connector(old, new):
    expected=input("New Cloudflare tunnel UUID (not the token): ").strip().lower()
    token = new.private_input("NEW hellofor.me tunnel token only (hidden): ")
    new.need(re.fullmatch(r"[a-zA-Z0-9_+/=-]{80,4096}",token) and
             expected == tunnel_id(token) and
             expected != tunnel_id((old.DIR/"connector").read_text().strip()),
             "Expected a different tunnel matching the new UUID")
    path=new.DIR/"connector"
    new.need(not path.is_symlink() and (not path.exists() or path.read_text()==token),
             "Different connector already staged")
    if not path.exists():
        with path.open("x") as f:
            f.write(token)
    path.chmod(0o444)


def secrets(old, new, *, reuse=False):
    if reuse:
        existing_connector(old,new)
    else:
        separate_connector(old,new)
    if not (new.DIR/"cert").exists():
        new.need(not (new.DIR/"tls").exists(),"Incomplete origin keypair")
        new.run(["openssl","req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1",
                 "-nodes","-days","365","-subj","/CN="+HOST,"-addext","subjectAltName=DNS:"+HOST,
                 "-keyout",new.DIR/"tls","-out",new.DIR/"cert"])
    for k in ("cert","tls"):
        (new.DIR/k).chmod(0o444)
    return login.configure(new)


def retired_origin(old):
    try:
        socket.getaddrinfo(old.HOST+".",443,type=socket.SOCK_STREAM)
    except socket.gaierror as err:
        if err.errno == socket.EAI_NONAME:
            return
        raise
    raise RuntimeError("Previous hostname still resolves. Do not use retired mode.")


def restore(old,new):
    new.run(new.NEW+["stop","site-tunnel"])
    old.offline(old.identity())
    marker=(STATE/"switching").read_bytes()
    if marker not in (b"",b"retired"):
        raise RuntimeError("Unknown switch marker. Tunnel stopped.")
    new.run(new.NEW+["stop","api"])
    old.sql("begin; delete from sessions; delete from flows; delete from mail_codes; delete from pilot_ticket; commit;")
    old.run(old.NEW+old.UPDATE)
    old.local_check()
    if marker==b"retired":
        new.run(new.NEW+["stop","identity-relay"])
        (STATE/"switching").unlink()
        print("Previous site restored locally. Tunnel stopped. Additive migration retained.")
        return
    old.verify_public(private_only=True)
    old.run(old.NEW+CONNECT)
    new.run(new.NEW+["stop","identity-relay"])
    old.verify_public()
    (STATE/"switching").unlink()
    print("Original ticket site restored. Additive migration retained.")


def switch(old,new,before,owner,sender,*,retired=False):
    old.need(old.preflight()==before,"Line or operator changed")
    new.verify_public(private_only=True)
    if retired:
        retired_origin(old)
        marker=STATE/"retired.tmp"
        marker.write_bytes(b"retired")
        os.link(marker,STATE/"switching")
        marker.unlink()
    else:
        (STATE/"switching").touch(exist_ok=False)
    try:
        old.run(old.NEW+["stop","site-tunnel"])
        old.run(old.NEW+["stop","api"])
        new.run(new.NEW+["run","--rm","-T","--no-deps","api","/bin/api","owner-checkpoint"])
        login.migrate(new,TREE,owner,sender)
        new.run(new.NEW+new.UPDATE)
        new.local_check()
        old.need(old.preflight()==before,"Line or operator changed")
        new.run(new.NEW+CONNECT)
        login.verify(new)
        old.need(old.preflight()==before,"Line or operator changed")
    except BaseException:
        restore(old,new)
        raise
    print("hellofor.me ready. Sign in by email first, then link Google from Settings.")


def baseline(old,*,retired=False):
    before=old.preflight()
    for role in ("api","web","site-tunnel"):
        flags=["--all"] if retired and role=="site-tunnel" else []
        cid=old.run(old.NEW+["ps",*flags,"-q",role],True)
        old.need(re.fullmatch(r"[a-f0-9]{12,64}",cid),"Missing previous "+role)
        actual=old.run(old.DOCKER+["inspect","-f","{{.Config.Image}}",cid],True)
        expected=old.IMAGE if role=="site-tunnel" else "cs-operator-site-"+role+":"+old.PIN
        old.need(actual==expected,"Unexpected previous "+role+" image")
    old.local_check()
    if retired:
        retired_origin(old)
    else:
        old.verify_public()
    return before


def main():
    import fcntl
    if os.getuid() or sys.argv[1:] not in (["check"],["install"],["reuse"],["retired"],["rollback"]):
        raise SystemExit("Use sudo python3 -IB domain_release.py check|install|reuse|retired|rollback")
    if (socket.gethostname().split(".")[0].lower()!="server" or not sys.stdin.isatty()
        or not sys.stdout.isatty() or sys.version_info<(3,12)):
        raise SystemExit("Use an interactive SERVER terminal with Python 3.12+")
    if (not login.ROOT.is_dir() or login.ROOT.is_symlink() or login.ROOT.stat().st_uid
        or login.ROOT.stat().st_mode & 0o077):
        raise SystemExit("Original operator installation required")
    os.umask(0o077)
    old=login.previous()
    new=login.previous()
    new.DIR=STATE
    new.HOST=HOST
    new.ENV["PILOT_ORIGIN"]="https://"+HOST
    with (login.ROOT/"site.lock").open("a") as lock,(login.ROOT/"login.lock").open("a") as second:
        for fd in (lock,second):
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        STATE.mkdir(mode=0o700,exist_ok=True)
        old.need(not STATE.is_symlink() and STATE.stat().st_uid==0 and STATE.stat().st_mode & 0o077==0,
                 "Unsafe deployment directory")
        active=(STATE/"switching").exists()
        if sys.argv[1]=="rollback":
            old.need(active,"No domain cutover to roll back")
            new.NEW=manifest(old,new,reuse=not (STATE/"connector").exists())
            return restore(old,new)
        old.need(not active,"Cutover already attempted. Check the site before rollback.")
        retired=sys.argv[1]=="retired"
        before=baseline(old,retired=retired)
        print("Previous ticket site verified. Line off.")
        if sys.argv[1]=="check":
            return
        new.verify_public(private_only=True)
        reuse=retired or sys.argv[1]=="reuse"
        new.NEW=manifest(old,new,reuse=reuse)
        owner,sender=secrets(old,new,reuse=reuse)
        new.run(new.DOCKER+["pull",new.IMAGE])
        try:
            login.prepare(new,new.NEW)
            switch(old,new,before,owner,sender,retired=retired)
        except BaseException:
            if not (STATE/"switching").exists():
                new.run(new.NEW+["stop","identity-relay"])
            raise


if __name__=="__main__":
    def interrupted(*args):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        raise SystemExit("Signal received")
    signal.signal(signal.SIGHUP,interrupted)
    signal.signal(signal.SIGTERM,interrupted)
    main()
