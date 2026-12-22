import os, subprocess, sys, shutil
from pathlib import Path

if sys.argv[1:] not in [["pilot-language"],["pilot-live"],["pilot-realtime"],["duplex-live"],["duplex-realtime"],["gpt-live-1.1"],["gpt-live-1.2"],["gpt-realtime-2.1"],["gpt-realtime-2.1-mini"],["paired"],["quality"],["sip"],["identity"], ["full"], ["faults"], ["quick"], ["browser"], ["limits"], ["mcp"]]:
    sys.exit("unknown offline suite")
D = Path(os.environ["LAB_CACHE"]).resolve()
for name in ["api", "voice"]:
    p = (
        Path(os.environ.get("CARGO_TARGET_DIR", "target"))
        / "x86_64-unknown-linux-musl/debug"
        / name
    )
    dest = D / "target/x86_64-unknown-linux-musl/debug" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if p.resolve() != dest:
        shutil.copyfile(p, dest)
subprocess.run([sys.executable, "offline/vm/pack.py", sys.argv[1]], check=True)
args = [
    os.getenv("QEMU", "qemu-system-x86_64"),
    "-accel",
    os.getenv("ACCEL", "tcg"),
    "-nic",
    "none",
    "-m",
    "4096",
    "-smp",
    "2",
    "-kernel",
    str(D / "kernel"),
    "-initrd",
    str(D / ("ram-" + sys.argv[1])),
    "-append",
    "console=ttyS0 quiet panic=-1",
    "-no-reboot",
    "-display",
    "none",
    "-serial",
    "stdio",
    "-monitor",
    "none",
]
r = subprocess.run(args, capture_output=True, timeout=600)
log = r.stdout.decode(errors="replace")
for line in log.splitlines():
    if line.startswith(
        (
            "VQ ",
            "PASS ",
            "FAIL ",
            "triples ",
            "return time",
            "LAB PASS",
            "Asterisk 2",
            " SIPp v",
            "postgres (PostgreSQL)",
        )
    ):
        print(line)
if os.getenv("LAB_DIAGNOSTICS") == "1":
    print(log[-1600:])
if r.returncode or "LAB PASS" not in log:
    print("VM check failed", r.returncode)
    for line in log.splitlines():
        if line.startswith('  File "/checks/') or "Error:" in line and len(line) < 120:
            print(line.split(", in")[0].split("Error:")[0])
    sys.exit(1)
