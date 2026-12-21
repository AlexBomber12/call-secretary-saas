#!/bin/bash
# Run as the lab checkout owner, from a reviewed commit. Never grant this script to sg-audit.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 022
if (( EUID != 0 )); then
    [[ $# == 1 && $1 =~ ^[0-9a-f]{40}$ && $(git rev-parse HEAD) == "$1" ]] || {
        echo 'Run from the lab checkout with its full reviewed commit ID.' >&2; exit 1; }
    cd "$(git rev-parse --show-toplevel)/offline/spark"
    tmp=$(mktemp -d /tmp/cs-lab.XXXXXXXX)
    trap 'rm -rf -- "$tmp"' EXIT
    git -C ../.. archive "$1:offline/spark" | tar -x -C "$tmp"
    git -C ../.. archive "$1:checks" controlled.py brief.py recipient.py date_controls.py date_reader.py date_reports.json | tar -x -C "$tmp"
    sudo /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin SUDO_USER="$(id -un)" /bin/bash "$tmp/install-control.sh" install "$1" "$PWD/.run"
    exit
fi
[[ $# == 3 && $1 == install && $2 =~ ^[0-9a-f]{40}$ && -n ${SUDO_USER:-} && $SUDO_USER != sg-audit ]]
[[ $(uname -m) == aarch64 && -d /run/systemd/system ]]
cd "$(dirname "$0")"
getent passwd sg-audit >/dev/null
getent group sg-audit >/dev/null
[[ $(id -gn sg-audit) == sg-audit ]]
/usr/bin/python3 -I -c 'import sys; assert sys.version_info >= (3,11)'
command -v nvidia-smi >/dev/null
for path in /opt/cs-lab /usr/local/bin/cs-lab /etc/systemd/system/cs-lab.socket /etc/systemd/system/cs-lab@.service /run/cs-lab; do
    if [[ -e $path || -L $path ]]; then echo "Already exists: $path. Stop." >&2; exit 1; fi
done
if getent passwd cs-lab || getent group cs-lab; then echo 'Account already exists.' >&2; exit 1; fi
systemd-analyze verify ./cs-lab.socket ./cs-lab@.service
stage=$(mktemp -d /opt/.cs-lab.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
chmod 755 "$stage"
install -d -m755 "$stage"/{empty,models,large-v3}
install -m644 qualification.py controlled.py brief.py recipient.py date_controls.py date_reader.py date_reports.json control.py gpu_idle.py scenes.py scenarios.py trials.py judge.py dialogue.py run.py asr.py lab.py assets.py voices.json "$stage/"
printf '%s\n' "$2" > "$stage/revision"
engine=(/usr/bin/docker --config "$stage/empty" --host unix:///var/run/docker.sock)
tts=sha256:24550e5d0d24ef32e90651388c5a05adb9128aaddef3f09e02a7c51967a9a9e7
asr=learnedmachine/whisperx-asr-service:0.4.4-spark@sha256:cc2e70ab903c53ffa36c6c341ce951ba4bc54be989a9b4511ecc91248dbf2606
"${engine[@]}" image inspect --format '{{.Id}}' "$tts" > "$stage/tts.id"
"${engine[@]}" image inspect --format '{{.Id}}' "$asr" > "$stage/asr.id"
echo 'Copying and verifying the existing lab assets (approximately 4 GB).'
# Read as the lab owner. No directory in the live checkout becomes a Docker mount.
for item in models/{en,it,fr,es,de,ru}.onnx{,.json} large-v3/{model.bin,config.json,preprocessor_config.json,tokenizer.json,vocabulary.json}; do
    runuser -u "$SUDO_USER" -- cat -- "$3/$item" > "$stage/$item"
done
/usr/bin/python3 -I -B - "$stage" <<'PY'
import sys
from pathlib import Path
root=Path(sys.argv[1])
sys.path.insert(0,str(root))
import assets, asr, control, scenes, qualification
for lang in control.LANGS:
    assets.verify(root/"models",lang)
for name,digest in asr.FILES.items():
    assets.check(root/"large-v3"/name,digest)
for mode,file in [(b"speak","tts.id"),(b"listen","asr.id")]:
    control.docker(mode,(root/file).read_text().strip())
PY
useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin cs-lab
mv -T "$stage" /opt/cs-lab
trap - EXIT
install -m755 cs-lab /usr/local/bin/cs-lab
install -m644 cs-lab.socket cs-lab@.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now cs-lab.socket
runuser -u sg-audit -- /usr/local/bin/cs-lab status
