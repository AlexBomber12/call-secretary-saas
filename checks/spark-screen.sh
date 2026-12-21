#!/bin/bash
# Run as the lab checkout owner, never as the audit account. One fixed campaign.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
sha=f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f
url=https://files.pythonhosted.org/packages/fa/a8/5b41e0da817d64113292ab1f8247140aac61cbf6cfd085d6a0fa77f4984f/websockets-15.0.1-py3-none-any.whl
files=(openai_voice.py voice_regression.py voice_quality.py spark_screen.py screen_wire.py screen_campaign.py screen_prepare.py)
if (( EUID != 0 )); then
    [[ $# == 1 || ( $# == 2 && ( $2 == recheck || $2 == continue ) ) ]]
    [[  $1 =~ ^[0-9a-f]{40}$ && $(id -un) != sg-audit ]]
    cd "$(git rev-parse --show-toplevel)"
    tmp=$(mktemp -d)
    trap 'rm -rf -- "$tmp"' EXIT
    git -c core.autocrlf=false archive "$1:checks" spark-screen.sh "${files[@]}" | tar -xf - -C "$tmp"
    curl -q --proto '=https' -fsS --max-time 60 "$url" -o "$tmp/ws.whl"
    cd "$tmp"
    echo "$sha  ws.whl" | sha256sum -c -
    sudo /usr/bin/env -i PATH="$PATH" /bin/bash "$tmp/spark-screen.sh" install "$1" "${2:-first}"
    exit
fi
[[ $# == 3 && $1 == install && $2 =~ ^[0-9a-f]{40}$ ]]
[[ $(uname -m) == aarch64 && -s /etc/credstore.encrypted/cs-lab-openai && -d /opt/cs-lab/models ]]
exec 9>/run/cs-screen-install.lock
flock -n 9
dest=/opt/cs-screen
if [[ $3 == continue ]]; then
    [[ $(cat /opt/cs-screen-v2/revision) == b963dbe2491d5864ce501a1d100512c45debfa41 ]]
    [[ -s /var/lib/cs-screen/recheck.sqlite && ! -e /var/lib/cs-screen/follow.sqlite ]]
    dest=/opt/cs-screen-v3
elif [[ $3 == recheck ]]; then
    [[ $(cat /opt/cs-screen/revision) == 74d530c1226b35778d80867a39d8e840e7155d94 ]]
    [[ -s /var/lib/cs-screen/campaign.sqlite && ! -e /var/lib/cs-screen/recheck.sqlite ]]
    dest=/opt/cs-screen-v2
else
    [[ $3 == first && ! -e /var/lib/cs-screen && ! -L /var/lib/cs-screen ]]
fi
if systemctl is-active --quiet cs-screen.service || [[ -e $dest || -L $dest ]]; then
    echo 'Existing campaign. Refusing a duplicate launch.' >&2; exit 1
fi
stage=$(mktemp -d /opt/.cs-screen.XXXXXXXX)
trap 'rmdir "$stage" 2>/dev/null || true' EXIT
cd "$(dirname "$0")"
install -m644 ws.whl "${files[@]}" "$stage/"
cd "$stage"
echo "$sha  ws.whl" | sha256sum -c -
python3 -IB -c 'import sys; sys.path.insert(0,"ws.whl"); import websockets.asyncio.client; assert websockets.__version__=="15.0.1"'
printf '%s\n' "$2" > revision
chmod 644 revision
if [[ $3 == continue ]]; then
    install -m644 /opt/cs-screen-v2/{it,ru}-*.wav .
else
    echo 'Preparing 20 synthetic clips in isolated local Piper jobs'
    python3 -IB screen_prepare.py
fi
chmod 755 "$stage"
mv -T "$stage" "$dest"
install -d -m750 -g sg-audit /run/cs-screen-feed
feed=/run/cs-screen-feed/$3.jsonl
install -m640 -g sg-audit /dev/null "$feed"
trap - EXIT
systemd-run --unit=cs-screen --service-type=exec --collect \
    -p DynamicUser=yes -p StateDirectory=cs-screen -p StateDirectoryMode=0700 \
    -p RuntimeDirectory=cs-screen -p RuntimeDirectoryMode=0755 -p RuntimeDirectoryPreserve=yes \
    -p LoadCredentialEncrypted=cs-lab-openai:/etc/credstore.encrypted/cs-lab-openai \
    -p ProtectSystem=strict -p ProtectHome=yes -p PrivateTmp=yes -p PrivateDevices=yes \
    -p NoNewPrivileges=yes -p CapabilityBoundingSet= -p UMask=0077 -p LimitCORE=0 \
    -p "StandardOutput=append:$feed" -p StandardError=null -p Restart=no -p RuntimeMaxSec=4h \
    -p MemoryMax=512M -p TasksMax=32 -p 'RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6' \
    /usr/bin/python3 -IB "$dest/screen_campaign.py"
echo "Check only: tail -n 1 $feed"
