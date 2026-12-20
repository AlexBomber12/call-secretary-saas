#!/usr/bin/env bash
# Run as the lab user on the Spark host. Only Docker commands need sudo.
set -euo pipefail
cd "$(dirname "$0")"
umask 022
unset DOCKER_CONTEXT DOCKER_HOST COMPOSE_FILE COMPOSE_PROFILES COMPOSE_PROJECT_NAME
export COMPOSE_DISABLE_ENV_FILE=1
[[ $(uname -m) == aarch64 && $(uname -s) == Linux && $EUID != 0 ]] || {
    echo 'Use a non-root account on the Linux arm64 lab host.' >&2
    exit 1
}
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else "Python 3.11+ required")'
docker_local=(sudo docker --host unix:///var/run/docker.sock)
compose=("${docker_local[@]}" compose --env-file /dev/null -p cs-spark-voice-lab -f compose.yaml)
case "${1:-}" in
    trial|calibrate) ;;
    roles) exec python3 scenes.py list ;;
    scene) [[ $# -ge 2 && $# -le 5 ]] || { echo "Usage: scene ROLE [clean|noise|gap] [SEED] [--judge]" >&2; exit 2; } ;;
    prepare|prepare-asr|bench-tts|bench-asr) ;;
    dialogue) [[ $# == 2 && ( $2 == courier || $2 == mechanic ) ]] || { echo 'Choose courier or mechanic.' >&2; exit 2; } ;;
    *) echo 'Select prepare, prepare-asr, bench-tts, bench-asr, dialogue, roles, calibrate, trial or scene.' >&2; exit 2 ;;
esac
sudo -v
python3 run.py --sudo-docker check
case "$1" in
    prepare)
        python3 wheels.py
        python3 assets.py
        "${docker_local[@]}" pull "$(awk 'NR==1 {print $2}' Dockerfile)"
        "${compose[@]}" build tts
        "${compose[@]}" run --rm -T --no-deps --pull never --entrypoint python tts -B test_lab.py
        ;;
    prepare-asr)
        image=$(awk '$1=="image:" {print $2}' compose.yaml)
        [[ $image == learnedmachine/whisperx-asr-service:*@sha256:* ]]
        # Use the digest only. Never move an installed service tag.
        "${docker_local[@]}" pull "learnedmachine/whisperx-asr-service@${image##*@}"
        python3 assets.py asr
        ;;
    bench-tts|bench-asr|dialogue|scene|trial|calibrate)
        exec 9>.run/benchmark.lock
        flock -n 9 || { echo 'Lab busy.' >&2; exit 1; }
        if [[ $1 != bench-tts ]]; then
            [[ $1 == calibrate || -f .run/large-v3/model.bin ]] || { echo 'Run prepare-asr first.' >&2; exit 1; }
            for sample in 1 2 3; do
                busy=$(nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits)
                [[ $busy =~ ^[0-9]+$ && $busy -le 10 ]] || {
                    echo 'GPU busy or utilization unavailable. Defer the probe.' >&2; exit 1;
                }
                sleep 1
            done
        fi
        awk '/^MemAvailable:/ {ok=$2>=33554432} END {exit !ok}' /proc/meminfo ||
            { echo 'Less than 32 GiB available. Defer the probe.' >&2; exit 1; }
        git rev-parse HEAD
        if [[ $1 == trial || $1 == calibrate ]]; then
            python3 scenes.py "$@"
        elif [[ $1 == scene ]]; then
            shift
            python3 scenes.py "$@"
        elif [[ $1 == dialogue ]]; then
            python3 dialogue.py "$2"
        else
            python3 run.py --sudo-docker "$1"
        fi
        ;;
esac
