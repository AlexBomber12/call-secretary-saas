#!/bin/bash
# Exercise the packaged owner launcher without root, systemd, network or credentials.
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp/opt" "$tmp/opt/cs-screen-v3" "$tmp/data"
echo fixture > "$tmp/opt/cs-screen-v3/ws.whl"
hash=$(sha256sum "$tmp/opt/cs-screen-v3/ws.whl" | cut -d' ' -f1)
echo fixture > "$tmp/data/studio-profiles-v1.sqlite"
cp ./*.py "$tmp/"
sed -e 's/if (( EUID != 0 )); then/if false; then/' \
    -e "s|/opt/|$tmp/opt/|g;s|/run/cs-screen-install.lock|$tmp/lock|g;s|/var/lib/cs-studio|$tmp/data|g;s|/etc/credstore.encrypted/cs-lab-openai|$tmp/key|g" \
    -e "s/^[ ]*echo \"[0-9a-f]\{64\}  ws.whl/echo \"$hash  ws.whl/" \
    -e '/^umask 077/r /dev/stdin' pilot.sh > "$tmp/launch" <<'STUB'
uname(){ echo aarch64; }
systemctl(){ return 3; }
systemd-run(){ echo "stub $*"; return "${STUB_STATUS:-0}"; }
journalctl(){ :; }
sudo(){ exit 98; }
STUB
cd "$tmp"
rev=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
run(){ bash launch "$rev" "$@"; }
out=$(run plan)
[[ $out == *"PrivateNetwork=yes"* && $out == *ReadOnlyPaths=* && $out != *Credential* ]]
if run approved-resume a,b; then exit 1; fi
echo fixture > key
for i in 1 2; do
    out=$(run approved-resume a,b)
    [[ $out == *LoadCredentialEncrypted=* && $out == *"campaign.py approved-resume a,b"* ]]
done
code=0
STUB_STATUS=42 run approved-resume b >/dev/null || code=$?
[[ $code == 42 ]]
echo corrupted >> "opt/cs-studio-resume-$rev/campaign.py"
if run approved-resume b >/dev/null; then exit 1; fi
if run approved-resume; then exit 1; fi
if run plan extra; then exit 1; fi
