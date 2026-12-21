#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 022
root=$(mktemp -d /opt/studiotest.XXXXXXXX)
prefix=cs-test-${root##*.}
unit=/run/systemd/system/$prefix
cleanup(){
systemctl stop "$prefix"-{engine,promote,worker}.socket || true
rm -f -- "$unit"-*.socket "$unit"-*@.service
systemctl daemon-reload
rm -rf -- "$root"
}
trap cleanup EXIT
mkdir -p "$root"/{jail/{tmp,dev,usr,archive,code,fixtures},code/{aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa,bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb},state}
chmod 755 "$root"
ln -s usr/lib "$root/jail/lib"
ln -s usr/lib64 "$root/jail/lib64"
chown nobody:nogroup "$root/state"
chmod 700 "$root/state"
install -m644 control.py "$root/jail/"
install -m644 studio.py review.py "$root/"
for dir in "$root"/code/*; do install -m644 studio.py test_studio.py exam.py test_exam.py "$dir/";done
python3 - "$root/jail/fixtures" <<'PY'
import sys,wave
from pathlib import Path
for lang in ("ru","it"):
 for side in ("0","1"):
  stem=Path(sys.argv[1])/(lang+"-"+side)
  stem.with_suffix(".txt").write_text("test"+side)
  with wave.open(str(stem.with_suffix(".wav")),"wb") as w:
    w.setparams((1,2,8000,0,"NONE","not compressed"))
    w.writeframes((b"ab"*10+b"AB"*10)*400)
PY
sed -e "s|/run/cs-studio-|/run/$prefix-|" -e "s|/var/lib/cs-studio-code|$root/code|" -e "s|/var/lib/cs-studio|$root/state|" control.py > "$root/control.py"
for u in engine worker promote; do
sed -e "s|/opt/cs-studio|$root|g" -e "s|/var/lib/cs-studio-code|$root/code|" -e "s|/var/lib/cs-studio|$root/state|" -e 's/User=cs-studio/User=nobody/' -e 's/StandardError=null/StandardError=journal/' cs-studio-$u@.service > "$unit-$u@.service"
sed -e "s|/run/cs-studio-|/run/$prefix-|" -e 's/SocketGroup=.*/SocketGroup=nogroup/' cs-studio-$u.socket > "$unit-$u.socket"
done
systemctl daemon-reload
systemctl start "$prefix"-{engine,worker,promote}.socket
cd "$root"
if ! python3 -B - "$root" <<'PY'
import control as c,sys,shutil
from pathlib import Path
root=Path(sys.argv[1])
a,b,d="a"*40,"b"*40,"d"*40
def activate(i):
 digest=c.fingerprint([(root/"code"/i/p).read_bytes() for p in c.FILES])
 assert c.call("promote","activate "+i+" "+digest)==i
for i in [a,b]: activate(i)
assert c.cli("rollback "+b+" "+a)==a
assert c.cli("exam")["requests_sent"]==0
key=c.cli("demo ru")
assert c.cli("inspect "+key)["requests_sent"]==0
assert c.cli("show "+key)["captions"][1]["text"]=="test0"
assert c.cli("status")["active"]==a
assert c.cli("export "+key)==key
shutil.copytree(root/"code"/a,root/"code"/d)
with (root/"code"/d/"test_studio.py").open("a") as out:
    out.write(f'\nopen("{root}/state/active.json","w").write("broken")')
try: activate(d)
except ValueError: pass
else: raise AssertionError
assert c.cli("status")["active"]==a and c.cli("list")[0]["id"]==key
print("PASS activation, rollback, demo, captions, audio, rejected archive write")
PY
then journalctl -b --no-pager -n 25 -u "$prefix-*" ; exit 1;fi
