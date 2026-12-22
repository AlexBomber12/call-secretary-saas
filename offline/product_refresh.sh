#!/bin/bash
# Temporary supervisor for the existing pilot only. Never grant this via sudoers.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ $# == 1 && $1 =~ ^[0-9a-f]{40}$ && $(uname -m) == aarch64 ]]
[[ $EUID != 0 && $(id -un) != sg-audit ]]
cd "$(git rev-parse --show-toplevel)"
rev=$1
[[ $(git rev-parse --verify "$rev^{commit}") == "$rev" ]]
sudo -v
sudo test -s /var/lib/cs-product-v1/1.started
sudo test -s /var/lib/cs-product-v1/reserved.json
sudo test ! -e /run/cs-product-refresh
if systemctl is-active --quiet cs-pv6-delegate.service cs-pv6-owner.service; then
    echo "A prior pilot is active. Wait for it to finish."
    exit 1
fi
dir=$(sudo mktemp -d /run/cs-refresh-code.XXXXXXXX)
git -c core.autocrlf=false archive "$rev" .dockerignore Dockerfile compose.yaml checks offline |
    sudo tar --no-same-owner -xf - -C "$dir"
sudo chmod 700 "$dir"
sudo systemd-run --unit=cs-refresh-view --collect --service-type=exec \
    -p RuntimeDirectory=cs-product-refresh -p RuntimeDirectoryMode=0700 \
    -p RuntimeMaxSec=86400 -p NoNewPrivileges=yes -p CapabilityBoundingSet= \
    /usr/bin/sleep 86399
sudo systemd-run --unit=cs-refresh --collect --service-type=exec \
    --working-directory="$dir" --setenv=HOME=/root \
    -p BindsTo=cs-refresh-view.service -p After=cs-refresh-view.service \
    -p Restart=no -p RuntimeMaxSec=86300 -p LimitCORE=0 \
    /usr/bin/python3 -IBu "$dir/offline/product_refresh.py"
for ((i=0;i<30;i++)); do
    if sudo test -S /run/cs-product-refresh/control.sock; then
        echo 'Refresh ready. Revoke with sudo systemctl stop cs-refresh-view.service'
        exit 0
    fi
    sleep 1
done
echo 'No control socket. Check sudo journalctl -u cs-refresh.service' >&2
exit 1
