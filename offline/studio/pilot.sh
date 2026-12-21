#!/bin/bash
# Owner-run pilot; only plan and approved-resume are repeatable. Never add to sudoers or the update broker.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
[[ ( $# == 3 || $# == 2 ) && $1 =~ ^[0-9a-f]{40}$ ]]
case "$2" in
    approved-one-pair)
        [[ $# == 3 && $3 =~ ^[0-9]{8}$ ]]
        (( 10#$3 >= 33198358 && 10#$3 <= 99000000 ))
        entry=pilot.py; name=pilot; timeout=260 ;;
    approved-resume)
        [[ $# == 3 && $3 =~ ^[a-z0-9_]+(,[a-z0-9_]+)*$ ]]
        entry=campaign.py; name=resume; timeout=13680 ;;
    plan)
        [[ $# == 2 ]]
        entry=campaign.py; name=resume; timeout=13680 ;;
    approved-unused)
        [[ $# == 2 ]]
        entry=profiles.py; name=unused; timeout=7300 ;;
    approved-rest|approved-rest-plus-one)
        [[ $# == 2 ]]
        entry=profiles.py; name=rest; timeout=11400 ;;
    approved-profiles)
        [[ $# == 2 ]]
        entry=profiles.py; name=profiles; timeout=13680 ;;
    approved-sample)
        [[ $# == 2 ]]
        entry=workshops.py; name=sample; timeout=6080 ;;
    approved-remaining)
        [[ $# == 2 ]]
        entry=workshops.py; name=remaining; timeout=1140 ;;
    approved-tail)
        [[ $# == 2 ]]
        entry=workshops.py; name=tail; timeout=1520 ;;
    approved-field)
        [[ $# == 2 ]]
        entry=workshops.py; name=field; timeout=1900 ;;
    approved-workshops)
        if (( $# == 3 )); then
            [[ $3 =~ ^([0-9]{1,2})[.,]([0-9]{2})$ ]] || { echo "Use USD with exactly two decimals." >&2; exit 1; }
            cents=$(( 10#${BASH_REMATCH[1]} * 100 + 10#${BASH_REMATCH[2]} ))
            (( cents > 0 && cents <= 9800 )) || { echo "No room for both reservations." >&2; exit 1; }
        fi
        entry=workshops.py; name=workshops; timeout=750 ;;
    *) exit 1 ;;
esac
files=(campaign.py ab.py profiles.py studio.py pilot.py workshops.py review.py transport.py)
if (( EUID != 0 )); then
    [[ $(id -un) != sg-audit ]]
    cd "$(git rev-parse --show-toplevel)"
    tmp=$(mktemp -d)
    trap 'rm -rf -- "$tmp"' EXIT
    git -c core.autocrlf=false archive "$1:offline/studio" pilot.sh "${files[@]}" | tar -xf - -C "$tmp"
    if [[ $name == resume ]]; then /usr/bin/python3 -IB "$tmp/ab.py" preview; fi
    sudo /usr/bin/env -i PATH="$PATH" /bin/bash "$tmp/pilot.sh" "$@"
    exit
fi
cd "$(dirname "$0")"
exec 9>/run/cs-screen-install.lock
flock -n 9
[[ $(uname -m) == aarch64 && -d /var/lib/cs-studio ]]
if [[ $2 != plan ]]; then test -s /etc/credstore.encrypted/cs-lab-openai; fi
if systemctl is-active --quiet cs-screen.service cs-studio-pilot.service cs-studio-workshops.service cs-studio-field.service cs-studio-tail.service cs-studio-remaining.service cs-studio-sample.service cs-studio-profiles.service cs-studio-rest.service cs-studio-unused.service cs-studio-resume.service; then exit 1; fi
if [[ $name == rest || $name == unused || $name == resume ]]; then test -s /var/lib/cs-studio/studio-profiles-v1.sqlite; fi
if [[ $name == profiles ]]; then test -s /var/lib/cs-studio/studio-sample-v1.sqlite; fi
if [[ $name == sample || $name == tail || $name == remaining ]]; then test -s /var/lib/cs-studio/studio-field-v1.sqlite; fi
if [[ $name == field ]]; then test -s /var/lib/cs-studio/studio-workshops-v1.sqlite; fi
if [[ $name == workshops ]]; then test -s /var/lib/cs-studio/studio-pilot-v1.sqlite; fi
if [[ -e /var/lib/cs-studio/studio-$name-v1.sqlite ]]; then
    echo "Pilot already reserved. Reconcile usage." >&2
    exit 1
fi
dest=/opt/cs-studio-$name-v1
# A denied extra hold must not block an owner-only run of the untouched rows.
if [[ $2 == approved-rest-plus-one ]]; then dest=/opt/cs-studio-rest-plus-one-v1; fi
stage=$(mktemp -d /opt/.cs-studio-pilot.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
install -m644 "${files[@]}" /opt/cs-screen-v3/ws.whl "$stage/"
cd "$stage"
echo "f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f  ws.whl" | sha256sum -c -
printf '%s\n' "$1" > revision
chmod 644 revision
chmod 755 "$stage"
access=(-p ReadWritePaths=/var/lib/cs-studio -p LoadCredentialEncrypted=cs-lab-openai:/etc/credstore.encrypted/cs-lab-openai)
if [[ $name == resume ]]; then dest=/opt/cs-studio-resume-$1; fi
if [[ $2 == plan ]]; then
    dest=$stage
    access=(-p ReadOnlyPaths=/var/lib/cs-studio -p PrivateNetwork=yes)
elif [[ $name == resume && -d $dest && ! -L $dest ]]; then
    for f in "${files[@]}" ws.whl revision; do
        [[ -f $dest/$f && ! -L $dest/$f ]]
        cmp -s "$stage/$f" "$dest/$f"
    done
else
    [[ ! -e $dest && ! -L $dest ]]
    mv -T "$stage" "$dest"
    trap - EXIT
fi
stdio=(--pipe)
if [[ $2 == approved-resume || $name == profiles || $name == rest || $name == unused ]]; then
    # Long run: avoid coupling service stdout to the lifetime of an SSH client.
    stdio=(-p StandardOutput=journal -p StandardError=journal)
    echo "Following the service until it exits. Progress: sudo journalctl -fu cs-studio-$name.service"
fi
result=0
since=$(date +%s)
systemd-run --unit="cs-studio-$name" --wait "${stdio[@]}" --collect --service-type=exec \
    -p User=cs-studio "${access[@]}" \
    -p ProtectSystem=strict -p ProtectHome=yes -p PrivateTmp=yes -p PrivateDevices=yes \
    -p NoNewPrivileges=yes -p CapabilityBoundingSet= -p UMask=0077 -p LimitCORE=0 \
    -p Restart=no -p RuntimeMaxSec="$timeout" -p MemoryMax=512M -p TasksMax=32 \
    -p 'RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6' \
    /usr/bin/python3 -IB "$dest/$entry" "${@:2}" || result=$?
if [[ $2 == approved-resume ]]; then
    journalctl -u cs-studio-resume.service --since "@$since" --no-pager -o cat
fi
exit "$result"
