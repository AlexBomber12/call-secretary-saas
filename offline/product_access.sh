#!/bin/bash
# Run as the owner from a pinned Git archive. No persistent group or sudo changes.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ $# == 1 && $1 =~ ^[0-9a-f]{40}$ && $(uname -m) == aarch64 ]]
[[ $EUID != 0 && $(id -un) != sg-audit ]]
cd "$(git rev-parse --show-toplevel)"
rev=$1
[[ $(git rev-parse --verify "$rev^{commit}") == "$rev" ]]
sudo -v
sudo test ! -e /run/cs-pv6-access
sudo test -s /var/lib/cs-product-v1/0.started
sudo test -s /var/lib/cs-product-v1/continuation
sudo test -s /var/lib/cs-product-v1/1.started
sudo test ! -e /var/lib/cs-product-v1/continuation-2
sudo test ! -e /var/lib/cs-product-v1/2.started
dir=$(sudo mktemp -d /run/cs-pv6-code.XXXXXXXX)
git -c core.autocrlf=false archive "$rev" .dockerignore Dockerfile compose.yaml Cargo.toml Cargo.lock rust-toolchain.toml openapi.json src checks offline gateway migrations |
    sudo tar --no-same-owner -xf - -C "$dir"
sudo chmod 700 "$dir"
sudo systemd-run --unit=cs-pv6-view --collect --service-type=exec \
    -p RuntimeDirectory=cs-pv6-access -p RuntimeDirectoryMode=0700 \
    -p RuntimeMaxSec=86400 -p NoNewPrivileges=yes -p CapabilityBoundingSet= \
    /usr/bin/sleep 86399
sudo systemd-run --unit=cs-pv6-delegate --collect --service-type=exec \
    --working-directory="$dir" --setenv=HOME=/root \
    -p BindsTo=cs-pv6-view.service -p After=cs-pv6-view.service \
    -p Restart=no -p RuntimeMaxSec=18000 -p LimitCORE=0 \
    /usr/bin/python3 -IBu "$dir/offline/product_access.py" "$rev"
for ((i=0;i<30;i++)); do
    if sudo test -S /run/cs-pv6-access/continue.sock; then
        echo 'Temporary lab access ready. Revoke with sudo systemctl stop cs-pv6-view.service'
        exit 0
    fi
    sleep 1
done
echo 'No control socket. Check sudo journalctl -u cs-pv6-delegate.service' >&2
exit 1
