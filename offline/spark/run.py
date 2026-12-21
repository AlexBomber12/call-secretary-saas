"""Local only. Never accept a target, URL, filename or external caller audio."""

import hashlib
import io
import json
import os
import subprocess
import sys
import time
import wave
from pathlib import Path

from lab import LINES

ROOT = Path(__file__).resolve().parent
PROJECT = "cs-spark-voice-lab"
COMPOSE = [
    "docker",
    "compose",
    "--env-file",
    "/dev/null",
    "-p",
    PROJECT,
    "-f",
    "compose.yaml",
]
MOUNTS = {
    "tts": {"/voices": ".run/models"},
    "asr": {"/asr": ".run/large-v3", "/probe.py": "asr.py"},
}


def config():
    return json.loads(
        subprocess.check_output(
            [*COMPOSE, "--profile", "gpu", "config", "--format", "json"],
            cwd=ROOT,
            timeout=20,
        )
    )


def denies_creation(bind):
    if not isinstance(bind, dict):
        return False
    if "create_host_path" in bind:
        return bind["create_host_path"] is False
    # Some Compose encoders omit false. Only accept that encoding for the
    # reviewed file with all three bind mounts explicitly set to false.
    source = (ROOT / "compose.yaml").read_bytes()
    return hashlib.sha256(source).hexdigest() == (
        "b7f1a7268a8be4e2cca5f9f61d9176b948af983b49497aeb3631df0b994b8c33"
    )


def validate(manifest):
    services = manifest["services"]
    if (
        manifest["name"] != PROJECT
        or services.keys() != MOUNTS.keys()
        or manifest.get("networks")
        or manifest.get("volumes")
    ):
        raise ValueError("unexpected project resources")
    for name, s in services.items():
        env = {"HOME": "/tmp", "OMP_NUM_THREADS": "2"}
        if name == "tts":
            env["OPENBLAS_NUM_THREADS"] = "1"
            if (
                s.get("deploy")
                or s["build"]["network"] != "none"
                or Path(s["build"]["context"]) != ROOT
            ):
                raise ValueError("unexpected synthesis resources")
        else:
            env.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
            if (
                s.get("profiles") != ["gpu"]
                or s["pull_policy"] != "never"
                or s["platform"] != "linux/arm64"
            ):
                raise ValueError("GPU must be opt-in and offline")
        limit = (2 if name == "tts" else 16) * 1024**3
        if (
            int(s["mem_limit"]) != limit
            or int(s["memswap_limit"]) != limit
            or float(s["cpus"]) != (2 if name == "tts" else 4)
            or s["pids_limit"] != 128
        ):
            raise ValueError("unexpected resource budget")
        forbidden = {
            "ports",
            "networks",
            "devices",
            "gpus",
            "cap_add",
            "privileged",
            "pid",
            "ipc",
            "env_file",
            "secrets",
            "configs",
            "volumes_from",
            "runtime",
            "use_api_socket",
            "extra_hosts",
        }
        if (
            forbidden.intersection(s)
            or s["environment"] != env
            or s["network_mode"] != "none"
            or s["user"] != "65532:65532"
            or not s["read_only"]
            or s["cap_drop"] != ["ALL"]
            or s["security_opt"] != ["no-new-privileges:true"]
            or s["logging"]["driver"] != "none"
            or s["restart"] != "no"
            or len(s["volumes"]) != len(MOUNTS[name])
            or {m["target"] for m in s["volumes"]} != MOUNTS[name].keys()
        ):
            raise ValueError("unsafe isolation")
        for mount in s["volumes"]:
            rel = MOUNTS[name].get(mount["target"])
            if (
                not rel
                or mount["type"] != "bind"
                or not mount["read_only"]
                or not denies_creation(mount.get("bind"))
                or Path(mount["source"]) != ROOT / rel
                or (ROOT / rel).resolve() != ROOT / rel
            ):
                raise ValueError("unexpected mount")


def invoke(service, *args, data=b""):
    return subprocess.run(
        [*COMPOSE, "run", "--rm", "-T", "--no-deps", "--pull", "never", service, *args],
        cwd=ROOT,
        check=True,
        input=data,
        stdout=subprocess.PIPE,
        timeout=180,
    ).stdout


def check_smoke(report):
    pending = set(LINES)
    for line in report.decode("ascii").splitlines():
        lang, size = line.split()
        if lang not in pending or not 1644 <= int(size) <= 256044 or int(size) % 2:
            raise ValueError("unexpected smoke result")
        pending.remove(lang)
    if pending:
        raise ValueError("incomplete voice inventory")


def benchmark(service, data=b""):
    launch = time.time_ns()
    start = time.monotonic()
    try:
        report = invoke(service, "bench", data=data)
    except subprocess.CalledProcessError as exc:
        report = exc.stdout
        if not report:
            raise
        failed = True
    else:
        failed = False
    total = round((time.monotonic() - start) * 1000)
    stamp, *rows = report.splitlines()
    print(f"{service} launch_ms={round((int(stamp) - launch) / 1e6)} total_ms={total}")
    pending = set(LINES) if service == "tts" else {"en"}
    for row in rows:
        result = json.loads(row)
        pending.remove(result["lang"])
        print(json.dumps(result, sort_keys=True), flush=True)
    if pending or failed:
        raise SystemExit("incomplete or rejected benchmark")


def run(mode):
    if os.getenv("DOCKER_CONTEXT") or not os.getenv(
        "DOCKER_HOST", "unix:///var/run/docker.sock"
    ).startswith("unix://"):
        raise ValueError("use a local Unix Docker socket")
    if (
        not os.getenv("DOCKER_HOST")
        and subprocess.check_output(["docker", "context", "show"], timeout=10).strip()
        != b"default"
    ):
        raise ValueError("use the default local context")
    validate(config())
    if mode == "check":
        return
    if mode == "bench-tts":
        benchmark("tts")
        return
    if mode == "smoke":
        check_smoke(invoke("tts", "smoke"))
        return
    if mode in ("speak", "seeded"):
        data = sys.stdin.buffer.read(2049)
    elif mode in ("roundtrip", "bench-asr"):
        data = json.dumps({"lang": "en", "text": LINES["en"]}).encode()
    else:
        raise ValueError("unknown mode")
    pcm = invoke("tts", "seeded" if mode == "seeded" else "speak", data=data)
    with wave.open(io.BytesIO(pcm), "rb") as w:
        if w.getparams()[:3] != (1, 2, 8000) or not 800 <= w.getnframes() <= 128000:
            raise ValueError("unexpected audio")
    if mode == "bench-asr":
        benchmark("asr", pcm)
    elif mode in ("speak", "seeded"):
        if sys.stdout.isatty():
            raise ValueError("pipe binary output to the lab")
        sys.stdout.buffer.write(pcm)
    else:
        if invoke("asr", data=pcm).strip() != b"verified synthetic courier facts":
            raise ValueError("missing recognition evidence")
        print("verified synthetic courier facts")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--sudo-docker"]:
        COMPOSE[:1] = ["sudo", "-n", "docker", "--host", "unix:///var/run/docker.sock"]
        sys.argv.pop(1)
    if len(sys.argv) != 2:
        sys.exit(
            "select check, smoke, speak, seeded, roundtrip, bench-tts or bench-asr"
        )
    run(sys.argv[1])
