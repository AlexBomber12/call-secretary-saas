#!/bin/bash
# One-time bootstrap on Spark. Never install this as a sudo command.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
if ((EUID != 0)); then
    [[ $# == 1 && $1 =~ ^[0-9a-f]{40}$ && $(id -un) != sg-audit ]]
    cd "$(git rev-parse --show-toplevel)"
    tmp=$(mktemp -d)
    trap 'rm -rf -- "$tmp"' EXIT
    git -c core.autocrlf=false archive "$1:offline/studio" | tar -xf - -C "$tmp"
    sudo /usr/bin/env -i PATH="$PATH" /bin/bash "$tmp/install.sh" install "$1"
    exit
fi
[[ $# == 2 && $1 == install && $2 =~ ^[0-9a-f]{40}$ && $(uname -m) == aarch64 ]]
cd "$(dirname "$0")"
exec 9>/run/cs-studio-install.lock
flock -n 9
getent group sg-audit >/dev/null
test -f /opt/cs-lab/control.py
units=(cs-studio-*.service cs-studio-*.socket cs-studio-expire.timer)
for path in /opt/cs-studio /var/lib/cs-studio{,-code} /usr/local/bin/cs-studio /run/cs-studio-{fetch,engine,promote,worker}.sock "${units[@]/#//etc/systemd/system/}"; do
    if [[ -e "$path" || -L "$path" ]]; then echo "Already exists: $path"; exit 1; fi
done
for account in cs-studio cs-studio-fetch; do
    if getent passwd "$account" || getent group "$account"; then exit 1; fi
done
stage=$(mktemp -d /opt/.cs-studio.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
install -m644 control.py studio.py review.py "$stage/"
install -d -m755 "$stage"/jail/{tmp,dev,usr,code,archive,fixtures}
ln -s usr/lib "$stage/jail/lib"
ln -s usr/lib64 "$stage/jail/lib64"
install -m644 control.py "$stage/jail/"
(
    src=$PWD
    cd "$stage/jail/fixtures"
    python3 -IB "$src/fixtures.py"
    chmod 644 ./*.wav ./*.txt
)
systemd-sysusers - <<'EOF'
u cs-studio - "Isolated synthetic diagnostics" /nonexistent
u cs-studio-fetch - "Studio public release reader" /nonexistent
EOF
install -d -m700 -o cs-studio -g cs-studio /var/lib/cs-studio
install -d -m755 -o cs-studio-fetch -g cs-studio-fetch /var/lib/cs-studio-code
install -d -m755 "/var/lib/cs-studio-code/$2"
install -m644 studio.py test_studio.py exam.py test_exam.py "/var/lib/cs-studio-code/$2/"
chmod 755 "$stage" "$stage/jail"
mv -T "$stage" /opt/cs-studio
trap - EXIT
install -m755 cs-studio /usr/local/bin/
install -m644 "${units[@]}" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now cs-studio-worker.socket cs-studio-promote.socket cs-studio-engine.socket cs-studio-fetch.socket cs-studio-expire.timer
python3 -IB - "$2" <<'PY'
import sys
sys.path.insert(0,"/opt/cs-studio")
import control
rev=sys.argv[1]
digest=control.fingerprint([(control.BASE/rev/p).read_bytes() for p in control.FILES])
if control.call("promote",f"activate {rev} {digest}")!=rev:
    raise SystemExit("Activation failed")
PY
runuser -u sg-audit -- /usr/local/bin/cs-studio demo ru
runuser -u sg-audit -- /usr/local/bin/cs-studio status
latest=$(runuser -u sg-audit -- /usr/local/bin/cs-studio status | python3 -IB -c 'import json,sys; print(json.load(sys.stdin)["latest"])')
runuser -u sg-audit -- /usr/local/bin/cs-studio inspect "$latest"
