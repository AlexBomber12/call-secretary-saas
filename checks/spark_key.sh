#!/bin/bash
# Run from a trusted interactive SSH terminal. No API connection or service restart.
set +x
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
ulimit -c 0
[[ $EUID == 0 && -t 0 && -t 1 && $# == 0 ]] || {
    echo 'Requires an interactive root terminal.' >&2; exit 1; }
dir=/etc/credstore.encrypted
name=cs-lab-openai
[[ ! -L $dir && $(stat -c '%u:%a' "$dir") == 0:700 ]] || {
    echo 'Expected a private root credential store.' >&2; exit 1; }
cd "$dir"
[[ ! -e $name && ! -L $name ]] || {
    echo 'Already staged. Refusing overwrite.' >&2; exit 1; }
tmp=$(mktemp .cs-lab-openai.XXXXXXXX)
trap 'rm -f -- "$tmp"' EXIT
systemd-ask-password --echo=no --timeout=120 -n 'OpenAI lab key' |
    python3 -I -B -c '
import re,sys
data=sys.stdin.buffer.read(513)
if not re.fullmatch(rb"sk-[a-zA-Z0-9_-]{20,509}",data):
    sys.exit("Invalid key format")
sys.stdout.buffer.write(data)
' |
    systemd-creds encrypt --with-key=host --name="$name" - - >"$tmp"
systemd-creds decrypt --name="$name" "$tmp" - >/dev/null
ln -T -- "$tmp" "$name"
echo KEY_STORED_OFFLINE
