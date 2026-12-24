"""Run the product lab in the dedicated WSL distro. Never import Spark holds."""

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from product_stack import Stack, MODELS
from product_broker import PREPARE, PREPARE_RUNS, needs_plan, OBSERVE, BLIND, BLIND_RUNS, CONFIRM, require, save, reserve, reservation
from product_provider import CONTEXT, ROOT, WHEEL, admit, schedule
from product_recovery import resume, series
from product_diagnostics import export, bundle

BASE = Path("/var/lib/cs-wsl-lab")
URL = "https://files.pythonhosted.org/packages/fa/a8/5b41e0da817d64113292ab1f8247140aac61cbf6cfd085d6a0fa77f4984f/websockets-15.0.1-py3-none-any.whl"


def key_line(data):
    require(re.fullmatch(rb"sk-[A-Za-z0-9_-]{16,512}", data.strip()))
    return data.strip() + b"\n"


def prepare(root, sha, first):
    require(re.fullmatch("[a-f0-9]{40}", sha))
    if first == 0:
        root.mkdir(mode=0o700)
        reserve(root, CONFIRM)
        save(root / "revision", sha.encode())
        save(root / "recovery-base", sha.encode())
    else:
        require((root / "revision").read_text() == sha)
        resume(root, first)


def claim(root, i):
    out = root / str(i)
    out.mkdir(mode=0o700)
    (out / "socket").mkdir(mode=0o755)
    row = admit(root, i, after_uncertain=i > 0)
    return row


def worker_command(image, root, i, network, name, *, review=False):
    require(
        network in ("none", "bridge")
        and re.fullmatch("csp[0-9a-f]{16}-acceptance", image)
    )
    out = root / str(i)
    mode = os.getenv("CS_LIVE_AB")
    require(mode in (None, "1", "goals", "sufficiency", "native", "turns", "timing", *CONTEXT))
    extra = ["-e", f"CS_LIVE_AB={mode}"] if mode else []
    if review:
        require(
            json.loads((root / "reserved.json").read_bytes()) == reservation(CONFIRM)
        )
        marker = root / f"{i}.uncertain"
        require(
            marker.read_text()
            == (root / f"{i}.started").read_text()
            == schedule()[i]["id"]
        )
        require(not (root / f"{i}.complete").exists())
        extra += ["-v", f"{marker}:{ROOT}/{i}.uncertain:ro"]
    return [
        "docker",
        "--context",
        "default",
        "run",
        "-i",
        "--rm",
        "--pull",
        "never",
        "--name",
        name,
        "--network",
        network,
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user",
        "65534:65534",
        "--pids-limit=32",
        "--memory=512m",
        "--ulimit",
        "core=0",
        "--tmpfs",
        "/keys:rw,noexec,nosuid,nodev,size=4096,uid=65534,gid=65534,mode=0700",
        "-e",
        "CREDENTIALS_DIRECTORY=/keys",
        "-v",
        f"{HERE.parent}:/lab:ro",
        "-v",
        f"{out}:{ROOT / str(i)}:rw",
        "-v",
        f"{root}/{i}.started:{ROOT}/{i}.started:ro",
        *extra,
        "--entrypoint",
        "sh",
        image,
        "-ec",
        'umask 077; read -r key; printf %s "$key" > /keys/cs-lab-openai; unset key; '
        f"exec timeout -k 5 420 python3 -IB /lab/offline/product_provider.py {i}"
        + (" audio-review" if review else ""),
    ]


def review_failed(stack, root, i, key, probe=False):
    # Reuse the two unused judge slots. Never open a new media or summary route.
    marker = root / f"{i}.uncertain"
    marker.chmod(0o644)
    image = stack.cmd[stack.cmd.index("-p") + 1] + "-acceptance"
    name = "cs-review-" + secrets.token_hex(8)
    cmd = worker_command(
        image, root, i, "none" if probe else "bridge", name, review=True
    )
    subprocess.run(cmd, env=stack.env, input=key_line(key), check=True, timeout=440)


def variant(row):
    if row.get("experiment") in PREPARE_RUNS:
        return "A"
    if row.get("experiment") in BLIND_RUNS:
        return "quiet-low"
    for mode in CONTEXT:
        if row.get("experiment") == mode + "-v1":
            return {"A": "instruction-", "B": "quiet-"}[row["arm"]] + mode.split("-")[1]
    if row.get("experiment") == "timing-v1":
        return {"A": "M", "B": "Q"}[row["arm"]]
    if row.get("experiment") == "turns-v1":
        return {"A":"A", "B":"Q", "C":"S"}[row["arm"]]
    if row.get("experiment") == "native-v1":
        return {"A": "S", "B": "N"}[row["arm"]]
    if row.get("experiment") == "sufficiency-v1" and row["arm"] == "B":
        return "S"
    return (
        "G" if row.get("experiment") == "goals-v1" and row["arm"] == "B" else row["arm"]
    )


def attempt(stack, root, i, key, probe=False):
    row = claim(root, i)
    if probe or not needs_plan(row):
        return run_claimed(stack, root, i, key, row, probe)

    from preparation import generate

    folder = root / str(i)
    generate(folder, row["product"]["title"], key.decode().strip())
    with mounted_plan(stack, folder):
        run_claimed(stack, root, i, key, row, probe)


@contextmanager
def mounted_plan(stack, folder):
    # One disposable stack per call. Mount only the bound notes, never the ledger.
    voice = stack.config["services"]["voice"]
    source = folder / "preparation.json"
    os.chown(source, 65534, 65534)
    source.chmod(0o400)
    mount = dict(type="bind", source=str(source), target="/run/preparation.json", read_only=True)
    voice.setdefault("volumes", []).append(mount)
    voice["environment"]["CS_PRECALL_PROBE"] = "1"
    try:
        yield
    finally:
        voice["volumes"].remove(mount)
        del voice["environment"]["CS_PRECALL_PROBE"]


def run_claimed(stack, root, i, key, row, probe):
    out = root / str(i)
    for p in (out, out / "socket"):
        os.chown(p, 65534, 65534)
    (out / "socket").chmod(0o755)
    marker = root / f"{i}.started"
    marker.chmod(0o644)
    name = "cs-wsl-" + secrets.token_hex(8)
    image = stack.cmd[stack.cmd.index("-p") + 1] + "-acceptance"
    cmd = worker_command(image, root, i, "none" if probe else "bridge", name)
    print(f"{i + 1}/12 {row['scenario']} {row['profile']} probe={probe}", flush=True)
    stack.configure(row["profile"], out / "socket")
    if "arm" in row:
        stack.config["services"]["voice"]["environment"]["CS_INITIATIVE"] = variant(row)
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, env=stack.env) as proc:
        try:
            proc.stdin.write(key_line(key))
            proc.stdin.close()
            for _ in range(150):
                require(proc.poll() is None)
                if (out / "socket/attempt.sock").is_socket():
                    break
                time.sleep(0.1)
            else:
                raise TimeoutError("worker startup")
            if probe:
                reply = subprocess.check_output(
                    [
                        "docker",
                        "--context",
                        "default",
                        "run",
                        "--rm",
                        "--network",
                        "none",
                        "--read-only",
                        "--pull",
                        "never",
                        "-v",
                        f"{out}/socket:/run/cs-product:ro",
                        "--entrypoint",
                        "python3",
                        image,
                        "-B",
                        "-c",
                        "import socket; s=socket.socket(socket.AF_UNIX); s.settimeout(4); "
                        "s.connect('/run/cs-product/attempt.sock'); s.sendall(b'plan\\n{}\\n'); "
                        "print(s.makefile().readline())",
                    ],
                    env=stack.env,
                    timeout=15,
                )
                require(json.loads(reply)["id"] == row["id"])
                print("Offline provider socket ready", flush=True)
                return
            stack.call(rehearsal=False)
            require(proc.wait(timeout=160) == 0)
        finally:
            if proc.poll() is None:
                subprocess.run(
                    ["docker", "--context", "default", "stop", "-t", "5", name],
                    timeout=20,
                    check=True,
                )
    save(root / f"{i}.complete", row["id"].encode())


def review_probe(stack, trial):
    # A one-sided capture must finish without a provider request or a voice retry.
    from product_broker import Partial

    i = 1
    save(trial / "0.uncertain", (trial / "0.started").read_bytes())
    row = claim(trial, i)
    out = trial / str(i)
    os.chown(out, 65534, 65534)
    (trial / "1.started").chmod(0o644)
    save(trial / "1.uncertain", row["id"].encode())
    partial = Partial(out)
    try:
        for _ in range(51):
            partial.frame(bytes([0, 0, 0, 0, 0, 8, 0, 0]) * 240)
    finally:
        partial.close()
    save(
        out / "status.json",
        json.dumps(dict(failure="MediaInterrupted", partial_ms=1020)).encode(),
    )
    for name in ("status.json", "partial.wav"):
        (out / name).chmod(0o644)
    review_failed(stack, trial, i, b"sk-" + b"0" * 20, probe=True)
    require(json.loads((out / "audio-review.json").read_bytes())["usable"] is False)
    require(not list(out.glob("*.started")) and not (out / "result.json").exists())
    print("Offline one-sided audio withheld", flush=True)


def usable(samples):
    from sufficiency import GAPS, MAX_AGE, MAX

    valid = [
        d
        for d in samples
        if d.get("gap") in (*GAPS, "none")
        and d.get("usage")
        and 0 <= d["ms"] <= MAX_AGE
    ]
    return (
        len(samples) <= 12 * MAX
        and len({(d["i"], d["n"]) for d in samples}) == len(samples)
        and {d["i"] for d in valid} == set(range(12))
        and any(d["gap"] in GAPS for d in valid)
    )


def observer_budget(root, i, enabled, *, plans=0):
    # Upper bounds including write rate, framing and full output, even for Astra.
    # A missing receipt never releases a reservation.
    from report_matrix import cost

    summary, check = 160_000_000, 120_000_000
    reserved = summary + (4 * check if enabled else 0) + plans * 100_000_000
    for k in range(i):
        d = root / str(k)
        for marker in [*d.glob("check-*.started"), *d.glob("summary.started")]:
            report = marker.name == "summary.started"
            path = marker.with_suffix(".response.json" if report else ".json")
            data = json.loads(path.read_bytes()) if path.exists() else {}
            reserved += (cost(data) if data.get("usage", {}).get("input_tokens_details")
                         else summary if report else check)
    require(reserved <= 2_000_000_000)


def native_budget(root, i, *, quarantine=False):
    # Nanodollars. Reserve all observer requests, plus four native responses
    # and one in flight at disconnect at full context before admitting another.
    # Luna long standard $0.20/M input, conservatively $1/M output.
    reserve = 36 * (12000 * 200 + 96 * 1000) + 5 * (1050000 * 200 + 96 * 1000)
    for j in range(i):
        if j % 4 not in (1, 2):
            continue
        p = root / str(j)
        closed = p / "native-closed.json"
        if quarantine and not closed.exists():
            from product_provider import native_overflow

            require((root / f"{j}.uncertain").read_text() == schedule()[j]["id"])
            require(
                native_overflow(
                    p, schedule()[j], json.loads((p / "status.json").read_bytes())
                )
            )
            reserve += 1050000 * 200 + 96 * 1000
            count = 4
        else:
            require(closed.is_file())
            count = json.loads(closed.read_bytes())["count"]
        require(
            type(count) is int
            and 0 <= count <= 4
            and len(list(p.glob("native-*.started"))) == count
        )
        for n in range(1, count + 1):
            receipt = json.loads((p / f"native-{n}.json").read_bytes())
            a, b = receipt["input_tokens"], receipt["output_tokens"]
            require(
                type(a) is int and type(b) is int and 0 < a <= 64000 and 0 <= b <= 96
            )
            reserve += a * 200 + b * 1000
    require(reserve <= 2000000000)


def validate_launch(campaign, *, paid):
    # S identifies historic records only. Never relabel or replay those arms.
    if paid:
        require(campaign not in ("turns", "native", "sufficiency"))


OBSERVER_PIN = "dc31fe4bbfb175208517571dedc6db8c4160fbfa"


def refused_upgrade(d):
    # Direct.connect raised before entering the socket context. Consequently
    # the broker could not send session.start on either leg.
    status = json.loads((d / "status.json").read_bytes())
    return (
        status.get("failure") == "InvalidStatus"
        and status.get("phase") == "caller"
        and status.get("routes") == ["caller", "plan"]
        and status.get("receipts") == status.get("recent_event_types") == {}
        and status.get("partial_ms") == 0
        and [x.split(":")[0] for x in status["location"]][-3:]
        == ["handshake", "parse", "process_response"]
        and {p.name for p in d.iterdir()} == {
            "claimed", "caller.started", "socket", "status.json",
            "partial.jsonl", "events.jsonl", "partial.wav"
        }
        and not any(p.is_symlink() for p in d.iterdir())
        and (d / "partial.wav").stat().st_size == 44
        and all((d / name).stat().st_size == 0 for name in ("partial.jsonl", "events.jsonl"))
    )


def recover_observer(stack, mode, i, key, action, sha):
    from product_provider import disconnected
    from product_refresh import campaign_cursor

    if action == "grade-owner":
        from product_provider import missing_peer
        require(mode in PREPARE and os.environ["CS_LIVE_AB"] == mode)
        root = BASE / (mode + "-v1")
        pin = "761c854d293fd75b6e62309cbc3d3fd420cef026"
        require(campaign_cursor(root, pin, 12) == 12)
        require(missing_peer(root / str(i), schedule()[i]))
        require(not list((root / str(i)).glob("owner.*")))
        require((root / f"{i}.uncertain").read_text() == schedule()[i]["id"])
        stack.run("build", "acceptance")
        review_failed(stack, root, i, key)
        return
    require(mode in OBSERVE and os.environ["CS_LIVE_AB"] == mode)
    root = BASE / (mode + "-v1")
    require(campaign_cursor(root, OBSERVER_PIN, 12) == 12)
    d = root / str(i)
    if action == "start-unopened":
        require(refused_upgrade(d))
        row = schedule()[i]
        require((root / f"{i}.uncertain").read_text() == row["id"])
        require(not list(root.glob("unopened-*")))
        observer_budget(root, 12, row["arm"] == "B")
        stack.config["services"]["api"]["environment"]["CS_TURN_REPORT"] = "1"
        stack.run("build", timeout=2400)
        sub = root / f"unopened-{i}"
        sub.mkdir(mode=0o700)
        save(sub / "revision", sha.encode())
        (sub / str(i) / "socket").mkdir(parents=True, mode=0o755)
        save(sub / f"{i}.started", row["id"].encode())
        run_claimed(stack, sub, i, key, row, False)
        return
    require(action == "grade-disconnect")
    require(disconnected(schedule()[i], json.loads((d / "status.json").read_bytes())))
    require((root / f"{i}.uncertain").read_text() == schedule()[i]["id"])
    require(not any((d / name).exists() for name in (
        "summary.started", "owner.started", "peer.started", "result.json", "audio-review.json"
    )))
    stack.run("build", "acceptance")
    review_failed(stack, root, i, key)


def default_mode(mode):
    # The unqualified offline rehearsal exercises the selected Live policy.
    return "context-low-ab-rehearse" if mode == "rehearse" else mode


def main():
    require(
        os.getuid() == 0
        and os.getenv("WSL_DISTRO_NAME") == "CSFamilyLab"
        and "microsoft" in os.uname().release
    )
    mode, sha = sys.argv[1:]
    require(re.fullmatch("[a-f0-9]{40}", sha))
    mode = default_mode(mode)
    os.environ.pop("CS_LIVE_AB", None)
    goals = mode.startswith("goals-ab-")
    check = mode.startswith("check-ab-")
    timing = mode.startswith("timing-ab-")
    context = next((name for name in CONTEXT if mode.startswith(name + "-ab-")), None)
    turns = context is not None or timing or mode.startswith("turns-ab-")
    native = mode.startswith("native-ab-")
    ab = turns or native or check or goals or mode.startswith("live-ab-")
    if ab:
        os.environ["CS_LIVE_AB"] = (
            context if context else "timing" if timing else "turns" if turns else "native"
            if native
            else "sufficiency"
            if check
            else "goals"
            if goals
            else "1"
        )
        mode = mode.removeprefix(
            context + "-ab-" if context else "timing-ab-" if timing else "turns-ab-" if turns else "native-ab-"
            if native
            else "check-ab-"
            if check
            else "goals-ab-"
            if goals
            else "live-ab-"
        )
    paid = re.fullmatch("approved-new-30-(0|[1-9]|10|11)", mode)
    grade = re.fullmatch("(grade-owner|grade-disconnect|start-unopened)-(0|[1-9]|10|11)", mode)
    require(mode in ("rehearse", "check") or paid or grade)
    validate_launch(os.getenv("CS_LIVE_AB"), paid=bool(paid))
    os.umask(0o077)
    BASE.mkdir(mode=0o700, exist_ok=True)
    with (BASE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        key = key_line(sys.stdin.buffer.readline(520)) if paid or grade else None
        stack = Stack()
        if turns:
            stack.config["services"]["api"]["environment"]["CS_TURN_REPORT"] = "1"
        if mode == "check":
            for model in MODELS:
                stack.configure(model)
                stack.run("config", "--quiet")
            return
        wheel = BASE / "ws.whl"
        if not wheel.exists():
            data = subprocess.check_output(["wget", "-qO-", URL], timeout=45)
            require(hashlib.sha256(data).hexdigest() == WHEEL)
            save(wheel, data)
        require(hashlib.sha256(wheel.read_bytes()).hexdigest() == WHEEL)
        save(HERE / "ws.whl", wheel.read_bytes())
        (HERE / "ws.whl").chmod(0o644)
        if grade:
            return recover_observer(stack, context, int(grade[2]), key, grade[1], sha)
        with tempfile.TemporaryDirectory(dir=BASE) as folder:
            trial = Path(folder) / "trial"
            prepare(trial, sha, 0)
            for model in MODELS:
                stack.configure(model)
                if ab:
                    stack.config["services"]["voice"]["environment"][
                        "CS_INITIATIVE"
                    ] = (
                        (variant(dict(experiment=context + "-v1", arm="B")) if context else "M" if timing else "N" if native else "Q" if check or turns else "G" if goals else "B")
                        if model == MODELS[0]
                        else "A"
                    )
                if model == MODELS[0]:
                    stack.run("build", timeout=2400)
                if native and model == MODELS[0]:
                    stack.config["services"]["acceptance"]["environment"][
                        "NATIVE_FIXTURE"
                    ] = "1"
                if context:
                    stack.config["services"]["acceptance"]["environment"]["CONTEXT_FIXTURE"] = context
                if timing or context == "context-medium":
                    stack.config["services"]["acceptance"]["environment"]["TIMING_FIXTURE"] = "1"
                if turns:
                    stack.config["services"]["acceptance"]["environment"]["TURN_FIXTURE"] = "1"
                if (check or turns) and context not in PREPARE and model == MODELS[0]:
                    stack.config["services"]["acceptance"]["environment"][
                        "CHECK_FIXTURE"
                    ] = "1"
                if context in PREPARE and model == MODELS[0]:
                    fixture = dict(brief="Ask for the total. Do not book.", plan=dict(
                        outcome="Total price", evidence="What is included?", alternative=""))
                    save(trial / "preparation.json", json.dumps(fixture).encode())
                    with mounted_plan(stack, trial):
                        stack.call()
                else:
                    stack.call()
                stack.config["services"]["acceptance"]["environment"].pop(
                    "NATIVE_FIXTURE", None
                )
                stack.config["services"]["acceptance"]["environment"].pop(
                    "CHECK_FIXTURE", None
                )
            stack.config["services"]["acceptance"]["environment"]["WRONG_REPORT"] = "1"
            stack.call()
            del stack.config["services"]["acceptance"]["environment"]["WRONG_REPORT"]
            attempt(stack, trial, 0, b"sk-" + b"0" * 20, probe=True)
            review_probe(stack, trial)
        if paid:
            first = int(paid[1])
            if check:
                replay = BASE / "sufficiency-replay-v1"
                require(
                    json.loads((replay / "reserved.json").read_bytes())
                    == {"text_usd": 2, "replay_max": 72, "live_max": 36}
                )
                require(usable(json.loads((replay / "result.json").read_bytes())))
            root = BASE / (
                context + "-v1" if context in BLIND else "context-v1" if context else "timing-v1" if timing else "turns-v1" if turns else "native-v1"
                if native
                else "sufficiency-v1"
                if check
                else "goals-v1"
                if goals
                else "initiative-v1"
                if ab
                else "campaign"
            )
            view = BASE / (
                context + "-view" if context in BLIND else "context-view" if context else "timing-view" if timing else "turns-view" if turns else "native-view"
                if native
                else "sufficiency-view"
                if check
                else "goals-view"
                if goals
                else "initiative-view"
                if ab
                else "view"
            )
            view.mkdir(exist_ok=True)
            recovery = (
                native
                and first > 0
                and (root / "revision").read_text() != sha
                and os.getenv("NATIVE_BASE")
                == "dc27d189f376b9bee5f7a5abc889c46f7b328682"
            )
            prepare(root, os.environ["NATIVE_BASE"] if recovery else sha, first)
            if recovery:
                admission = root / f"controller-{first}-{sha}"
                if not admission.exists():
                    save(admission, b"quarantine; no retries")
                require(admission.read_bytes() == b"quarantine; no retries")
            if turns:
                text_hold = root / "text-reserved.json"
                limits = {"usd": 2, "observer_max": 48, "astra_reports": 12}
                if context:
                    limits["mode"] = context
                    if context in PREPARE:
                        limits.update(observer_max=0, preparations=3)
                    if context in OBSERVE:
                        limits["observer_max"] = 24
                if first == 0:
                    save(text_hold, json.dumps(limits).encode())
                require(json.loads(text_hold.read_bytes()) == limits)
            if native:
                text_hold = root / "text-reserved.json"
                limits = {
                    "usd": 2,
                    "observer_max": 36,
                    "native_sessions": 6,
                    "stop_after_per_session": 4,
                }
                if first == 0:
                    save(text_hold, json.dumps(limits).encode())
                require(json.loads(text_hold.read_bytes()) == limits)

            def run(i):
                if context in PREPARE:
                    # Each block admits only three plans. Charge past summaries and
                    # reserve a full report plus all plans even on unknown usage.
                    observer_budget(root, i, False, plans=3)
                if context in OBSERVE:
                    observer_budget(root, i, schedule()[i]["arm"] == "B")
                if native:
                    native_budget(root, i, quarantine=recovery)
                stack.diagnostics = (view, i)
                try:
                    attempt(stack, root, i, key)
                finally:
                    if (root / str(i)).is_dir():
                        export(root, view, i)

            try:

                def assess(i):
                    try:
                        review_failed(stack, root, i, key)
                    finally:
                        export(root, view, i)

                if recovery:
                    native_budget(root, first, quarantine=True)
                    previous = root / str(first - 1)
                    if (
                        not (previous / "native-closed.json").exists()
                        and variant(schedule()[first - 1]) == "N"
                        and not (previous / "audio-review.json").exists()
                    ):
                        require(not any(previous.glob("*.response.json")))
                        assess(first - 1)
                        from product_access import publish

                        publish(root, view, first - 1)
                series(root, view, run, first, skip_isolated=True, review_failed=assess)
            finally:
                bundle(view)


if __name__ == "__main__":
    main()
