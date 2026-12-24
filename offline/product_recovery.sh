#!/bin/bash
# Single transient owner launch. No service is enabled at boot.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ $# == 2 && $1 =~ ^[0-9a-f]{40}$ && ( $2 == remaining-30.00 || $2 =~ ^continue-([1-9]|1[01])(-isolated)?$ ) ]]
[[ $(uname -m) == aarch64 && $EUID != 0 && $(id -un) != sg-audit ]]
cd "$(git rev-parse --show-toplevel)"
rev=$1
[[ $(git rev-parse --verify "$rev^{commit}") == "$rev" ]]
sudo -v
sudo test -s /var/lib/cs-product-v1/11.started
if systemctl is-active --quiet cs-recovery-12.service; then exit 1; fi
if [[ $2 == remaining-30.00 ]]; then
    sudo test ! -e /var/lib/cs-product-recovery-12
    sudo test ! -e /run/cs-pv6-recovery
else
    sudo test -s /var/lib/cs-product-recovery-12/reserved.json
fi
sudo test -s /opt/cs-screen-v3/ws.whl
sudo test -s /etc/credstore.encrypted/cs-lab-openai
dir=$(sudo mktemp -d /run/cs-recovery-code.XXXXXXXX)
git -c core.autocrlf=false archive "$rev" .dockerignore Dockerfile compose.yaml Cargo.toml Cargo.lock rust-toolchain.toml openapi.json src gateway migrations checks offline |
    sudo tar --no-same-owner -xf - -C "$dir"
sudo chmod 700 "$dir"
if ! systemctl is-active --quiet cs-recovery-view.service; then
sudo systemd-run --unit=cs-recovery-view --collect --service-type=exec \
    -p RuntimeDirectory=cs-pv6-recovery -p RuntimeDirectoryMode=0700 \
    -p RuntimeMaxSec=86400 -p NoNewPrivileges=yes -p CapabilityBoundingSet= \
    /usr/bin/sleep 86399
fi
sudo systemd-run --unit=cs-recovery-12 --collect --service-type=exec \
    --working-directory="$dir" --setenv=HOME=/root \
    -p BindsTo=cs-recovery-view.service -p After=cs-recovery-view.service \
    -p Restart=no -p RuntimeMaxSec=10800 -p LimitCORE=0 \
    /usr/bin/python3 -IBu "$dir/offline/product_recovery.py" approved-recovery-12 "$rev" "$2"
echo 'Submitted. Do not retry. Inspect sudo journalctl -u cs-recovery-12.service -n 15'
