"""Local socket controller. Root owns the fixed image broker. Models run unprivileged."""

import fcntl
import json
import os
import re
import socket
import subprocess
import sys
import time
from http.client import HTTPConnection, HTTPException
from pathlib import Path

ROOT = Path("/opt/cs-lab")
STATE = Path("/run/cs-lab")
SOCKET = "/run/cs-lab/control.sock"
LANGS = ("en", "it", "ru", "es", "fr", "de")
CASES = [
    "garage",
    "restaurant",
    "parcels",
    "hotel",
    "clinic",
    "school",
    "neighbour",
    "reminder",
    "refusal",
    "corriere",
    "ricambi",
    "officina",
]
CHANNELS = ("clean", "noise", "gap")
LISTEN = [b"listen", *(f"listen-{lang}".encode() for lang in LANGS if lang != "en")]
ENGINE = [
    "/usr/bin/docker",
    "--config",
    "/opt/cs-lab/empty",
    "--host",
    "unix:///var/run/docker.sock",
]
LIMIT = 256044


def parse(line):
    args = line.split()
    if not args or line != " ".join(args):
        raise ValueError
    if line in ("status", "result", "calibrate"):
        return args
    if line in (
        "qualify",
        "qualify qwen25",
        "qualify mistral",
        "qualify qwen4",
        "audio it",
        "audio ru",
    ):
        return args
    if args[0] == "trial" and len(args) in (3, 4) and args[1] in LANGS:
        seed = args[2]
        channel = args[3] if len(args) == 4 else "clean"
    elif args[0] == "scene" and len(args) == 4 and args[1] in CASES:
        channel, seed = args[2:]
    else:
        raise ValueError
    if (
        channel not in CHANNELS
        or not re.fullmatch("0|[1-9][0-9]{0,3}", seed)
        or int(seed) >= 3456
    ):
        raise ValueError
    return args


def docker(name, image):
    if name not in [b"speak", b"seeded", *LISTEN] or not re.fullmatch(
        "sha256:[0-9a-f]{64}", image
    ):
        raise ValueError
    args = [
        *ENGINE,
        "run",
        "--rm",
        "-i",
        "--pull=never",
        "--network=none",
        "--user=65532:65532",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=128",
        "--log-driver=none",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=128m,mode=1777",
        "--env=HOME=/tmp",
        "--env=OMP_NUM_THREADS=2",
    ]
    if name in (b"speak", b"seeded"):
        return [
            *args,
            "--cpus=2",
            "--memory=2g",
            "--memory-swap=2g",
            "--env=OPENBLAS_NUM_THREADS=1",
            "--mount=type=bind,src=/opt/cs-lab/models,dst=/voices,readonly",
            *(
                ["--mount=type=bind,src=/opt/cs-lab/lab.py,dst=/app/lab.py,readonly"]
                if name == b"seeded"
                else []
            ),
            image,
            name.decode(),
        ]
    return [
        *args,
        "--cpus=4",
        "--memory=16g",
        "--memory-swap=16g",
        "--gpus=1",
        "--no-healthcheck",
        "--env=HF_HUB_OFFLINE=1",
        "--env=HF_HUB_DISABLE_TELEMETRY=1",
        "--mount=type=bind,src=/opt/cs-lab/large-v3,dst=/asr,readonly",
        "--mount=type=bind,src=/opt/cs-lab/asr.py,dst=/probe.py,readonly",
        "--entrypoint=python3",
        image,
        "-I",
        "-B",
        "/probe.py",
        name.decode(),
    ]


def media(name, data):
    if name not in [b"speak", b"seeded", *LISTEN] or len(data) > (
        2048 if name in (b"speak", b"seeded") else LIMIT
    ):
        raise ValueError
    image = (
        (ROOT / ("tts.id" if name in (b"speak", b"seeded") else "asr.id"))
        .read_text()
        .strip()
    )
    return subprocess.run(
        docker(name, image),
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=180,
        check=True,
    ).stdout


def send(stream, data):
    if not 0 < len(data) <= LIMIT + 32:
        raise ValueError
    stream.write(len(data).to_bytes(4, "big") + data)
    stream.flush()


def read(stream):
    header = stream.read(4)
    if not header:
        return b""
    n = int.from_bytes(header, "big")
    if len(header) != 4 or not 0 < n <= LIMIT + 32:
        raise ValueError
    data = stream.read(n)
    if len(data) != n:
        raise ValueError
    return data


def worker(args):
    # This process has already lost all privileged groups and runs with no new privileges.
    if os.getuid() == 0:
        raise SystemExit("worker requires dedicated account")
    sys.path.insert(0, str(ROOT))
    import dialogue
    import gpu_idle
    import scenes

    stream = socket.socket(fileno=int(os.environ["LAB_FD"])).makefile("rwb")

    def invoke(service, mode, *, data):
        send(stream, mode.encode() + b"\n" + data)
        answer = read(stream)
        if not answer:
            raise dialogue.Failure("media unavailable")
        return answer

    def preflight():
        dialogue.verify(dialogue.api("/api/tags"), dialogue.api("/api/ps"), True)
        dialogue.memory(88)

    dialogue.run.invoke = invoke
    dialogue.preflight = preflight
    if args[0] == "scene":
        args = [*args[1:], "--judge"]
    sys.argv = ["scenes.py", *args]
    try:
        gpu_idle.wait()
        if args[0] in ("qualify", "audio"):
            import qualification as q

            if args[0] == "qualify":
                raise SystemExit(q.qualify(*args[1:]))
            q.idle()
            dialogue.memory(32)
            raise SystemExit(q.audio(args[1], invoke))
        scenes.main()
    except dialogue.Failure as exc:
        raise SystemExit("stopped: " + str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        raise SystemExit("stopped: " + type(exc).__name__) from None


def job(args, log):
    parent, child = socket.socketpair()
    with (
        parent,
        child,
        subprocess.Popen(
            [
                "/usr/bin/python3",
                "-I",
                "-B",
                "-u",
                str(ROOT / "control.py"),
                "worker",
                *args,
            ],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            user="cs-lab",
            group="cs-lab",
            extra_groups=[],
            pass_fds=(child.fileno(),),
            env={
                "PATH": "/usr/bin:/bin",
                "HOME": "/nonexistent",
                "LAB_FD": str(child.fileno()),
            },
        ) as proc,
    ):
        child.close()
        parent.settimeout(600)
        try:
            with parent.makefile("rwb") as stream:
                count = 0
                while packet := read(stream):
                    count += 1
                    if count > 18:
                        raise ValueError
                    name, data = packet.split(b"\n", 1)
                    send(stream, media(name, data))
            return proc.wait(timeout=10)
        finally:
            if proc.poll() is None:
                proc.kill()


def reply(text):
    sys.stdout.buffer.write(text.encode() + b"\x00")
    sys.stdout.flush()


def serve():
    os.umask(0o077)
    try:
        with socket.socket(fileno=os.dup(0)) as client:
            client.settimeout(3)
            raw = client.makefile("rb").readline(100)
        if not raw.endswith(b"\n"):
            raise ValueError
        args = parse(raw[:-1].decode("ascii"))
    except (ValueError, OSError):
        reply("denied")
        return
    revision = (ROOT / "revision").read_text().strip()
    result = STATE / "last"
    with (STATE / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            reply("busy " + revision)
            return
        if args == ["status"]:
            mem = next(
                line.split()[1]
                for line in Path("/proc/meminfo").read_text().splitlines()
                if line.startswith("MemAvailable:")
            )
            reply(f"idle revision={revision} available_mib={int(mem) // 1024}")
            return
        if args == ["result"]:
            reply(result.read_text()[-4096:] if result.exists() else "no result")
            return
        with result.open("w") as log:
            print(
                "revision=" + revision,
                "job=" + " ".join(args),
                "utc_epoch=" + str(int(time.time())),
                file=log,
                flush=True,
            )
            reply("started " + " ".join(args))
            try:
                code = job(args, log)
                print("exit=" + str(code), file=log)
            except Exception as exc:  # noqa: BLE001
                print("broker stopped", type(exc).__name__, "exit=1", file=log)


def health():
    # Runs in the calling account, never the privileged socket handler.
    gpu = ollama = "unavailable"
    try:
        value = subprocess.check_output(
            [
                "/usr/bin/nvidia-smi",
                "--query-gpu=utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            timeout=2,
            text=True,
        ).strip()
        if re.fullmatch("[0-9]{1,3}", value) and int(value) <= 100:
            gpu = value
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    conn = HTTPConnection("127.0.0.1", 11434, timeout=2)
    try:
        conn.request("GET", "/api/ps")
        response = conn.getresponse()
        if response.status == 200:
            payload = json.loads(response.read(65536))
            if isinstance(payload, dict) and isinstance(payload.get("models"), list):
                ollama = "busy" if payload["models"] else "idle"
    except (OSError, ValueError, HTTPException):
        pass
    finally:
        conn.close()
    return f"gpu_percent={gpu} ollama={ollama}"


def client_main(args):
    try:
        parse(" ".join(args))
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(8)
            conn.connect(SOCKET)
            conn.sendall((" ".join(args) + "\n").encode())
            buf = b""
            while b"\x00" not in buf and len(buf) < 8192:
                chunk = conn.recv(8192)
                if not chunk:
                    raise OSError
                buf += chunk
            if not buf.endswith(b"\x00"):
                raise OSError
            print(buf[:-1].decode())
        if args == ["status"]:
            print(health())
    except ValueError:
        sys.exit(
            "usage: cs-lab status|result|qualify [qwen25|qwen4|mistral]|audio it|audio ru|calibrate|trial LANG SEED [CHANNEL]|scene ROLE CHANNEL SEED"
        )
    except OSError:
        sys.exit("controller unavailable")


if __name__ == "__main__":
    if sys.argv[1:] == ["serve"] and os.getuid() == 0:
        serve()
    elif sys.argv[1:2] == ["worker"] and "LAB_FD" in os.environ:
        worker(sys.argv[2:])
    elif sys.argv[1:2] == ["cli"]:
        client_main(sys.argv[2:])
