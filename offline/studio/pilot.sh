#!/bin/bash
# Single-use, owner-run pilot. Never add to sudoers or the update broker.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
[[ $# == 3 && $1 =~ ^[0-9a-f]{40}$ && $2 == approved-one-pair && $3 =~ ^[0-9]{8}$ ]]
(( 10#$3 >= 33198358 && 10#$3 <= 99000000 ))
if (( EUID != 0 )); then
    [[ $(id -un) != sg-audit ]]
    cd "$(git rev-parse --show-toplevel)"
    tmp=$(mktemp -d)
    trap 'rm -rf -- "$tmp"' EXIT
    git -c core.autocrlf=false archive "$1:offline/studio" pilot.sh pilot.py studio.py review.py transport.py | tar -xf - -C "$tmp"
    sudo /usr/bin/env -i PATH="$PATH" /bin/bash "$tmp/pilot.sh" "$@"
    exit
fi
cd "$(dirname "$0")"
exec 9>/run/cs-screen-install.lock
flock -n 9
[[ $(uname -m) == aarch64 && -d /var/lib/cs-studio && -s /etc/credstore.encrypted/cs-lab-openai ]]
if systemctl is-active --quiet cs-screen.service; then exit 1; fi
if [[ -e /var/lib/cs-studio/studio-pilot-v1.sqlite ]]; then
    echo "Pilot already reserved. Reconcile usage." >&2
    exit 1
fi
dest=/opt/cs-studio-pilot-v1
stage=$(mktemp -d /opt/.cs-studio-pilot.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
install -m644 studio.py pilot.py review.py transport.py /opt/cs-screen-v3/ws.whl "$stage/"
cd "$stage"
echo "f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f  ws.whl" | sha256sum -c -
printf '%s\n' "$1" > revision
chmod 644 revision
chmod 755 "$stage"
[[ ! -e $dest && ! -L $dest ]]
mv -T "$stage" "$dest"
trap - EXIT
systemd-run --unit=cs-studio-pilot --wait --pipe --collect --service-type=exec \
    -p User=cs-studio -p ReadWritePaths=/var/lib/cs-studio \
    -p LoadCredentialEncrypted=cs-lab-openai:/etc/credstore.encrypted/cs-lab-openai \
    -p ProtectSystem=strict -p ProtectHome=yes -p PrivateTmp=yes -p PrivateDevices=yes \
    -p NoNewPrivileges=yes -p CapabilityBoundingSet= -p UMask=0077 -p LimitCORE=0 \
    -p Restart=no -p RuntimeMaxSec=260 -p MemoryMax=512M -p TasksMax=32 \
    -p 'RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6' \
    /usr/bin/python3 -IB "$dest/pilot.py" "$2" "$3"
