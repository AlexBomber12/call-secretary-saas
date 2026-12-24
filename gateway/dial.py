"""Compile a single PJSIP channel. Carrier mode is never selected by the lab."""

import base64
import hashlib
import re


def target(number, line, *, carrier_routes=None):
    if not isinstance(line, str) or not re.fullmatch(r"[a-z0-9_-]{1,48}", line):
        raise ValueError()
    if carrier_routes is None and line not in ("line1", "line2", "line3"):
        raise ValueError()
    if number != "700" and not re.fullmatch(r"[+][1-9][0-9]{6,14}", number):
        raise ValueError()
    if carrier_routes is None:
        # All three lab endpoints have only a static loopback contact.
        return f"PJSIP/{number}@lab-{line}"
    # Exact per-line destination permissions must come from the deployment,
    # never from a task, model or request body.
    permitted = carrier_routes.get(line)
    if (
        number == "700"
        or not isinstance(permitted, frozenset)
        or number not in permitted
    ):
        raise ValueError()
    return f"PJSIP/{number}@out-{line}"


def receipt(number):
    digest = (
        base64.urlsafe_b64encode(hashlib.sha256(number.encode()).digest())
        .decode()
        .rstrip("=")
    )
    return dict(
        target_hash=digest, language_prefix="4122" if number == "700" else number[1:5]
    )


def dispatch_valid(q, now):
    return 0 < q["dispatch_until"] / 1000 - now <= 2.1 and 0 < q["deadline"] - now <= 11
