#!/bin/sh
set -eu
test "$WSL_DISTRO_NAME" = CSFamilyLab
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
unset DOCKER_HOST DOCKER_CONTEXT DOCKER_CONFIG
exec 9>/run/cs-wsl-engine.lock
flock -n 9
if ! docker --context default info >/dev/null 2>&1; then
    if pidof dockerd >/dev/null; then exit 1; fi
    dockerd --host unix:///var/run/docker.sock </dev/null >/run/cs-wsl-engine.log 2>&1 9>&- &
    pid=$!
    trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
    for i in $(seq 1 60); do
        kill -0 "$pid"
        if docker --context default info >/dev/null 2>&1; then break; fi
        sleep 1
    done
    docker --context default info >/dev/null
fi
python3 -IB offline/wsl_lab.py "$@"
