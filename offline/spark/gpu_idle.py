"""Bounded read-only admission check for the shared Spark GPU."""

import re
import subprocess
import time


def wait():
    consecutive = peak = 0
    for attempt in range(30):
        if attempt:
            time.sleep(1)
        try:
            raw = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=utilization.gpu",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                timeout=2,
                stderr=subprocess.DEVNULL,
            ).strip()
        except (OSError, subprocess.SubprocessError, UnicodeError):
            raise SystemExit(
                "GPU utilization unavailable (nvidia-smi failed or timed out)."
            ) from None
        if not re.fullmatch(r"[0-9]{1,3}", raw) or int(raw) > 100:
            raise SystemExit(
                "GPU utilization unavailable (expected one numeric percentage)."
            )
        busy = int(raw)
        peak = max(peak, busy)
        consecutive = consecutive + 1 if busy <= 10 else 0
        if consecutive == 3:
            return
    raise SystemExit(
        f"GPU busy: no three consecutive readings <=10% in 30 samples (peak {peak}%, last {busy}%). Defer the probe."
    )


if __name__ == "__main__":
    wait()
