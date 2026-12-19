"""Local-only monitor. Emit counts, never call IDs or payloads."""

from pathlib import Path
import json


def observe(health, usage, sink):
    flags = {
        "delivery": health["uncertain"] > 0,
        "blocked": health["blocked"] > 0,
        "hold": usage["held"] > 0 and health["active"] == 0,
    }
    if not sink.exists() or json.loads(sink.read_text().splitlines()[-1]) != flags:
        with sink.open("a") as f:
            f.write(json.dumps(flags) + "\n")
    return flags
