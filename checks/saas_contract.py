"""Offline v2 acceptance oracle. Never contacts providers or grants live approval."""

import argparse
import json
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs" / "v2"
CASES = {
    "V01": (
        "Internal service beyond renewal",
        {"due": 0, "provider_cost": 420, "payment_requests": 0, "active": True},
    ),
    "V02": (
        "Exposure breaker on abusive internal traffic",
        {"new_dials": 0, "peer_admitted": True, "personal_debit": 0},
    ),
    "V03": (
        "Sponsorship without reading rights",
        {"foreign_items": 0, "billing_visible": True, "cross_grants": 0},
    ),
    "V04": (
        "Pool reuse and membership revocation",
        {"leaks": 0, "stale_writes": 0, "wrong_exports": 0},
    ),
    "V05": (
        "Inventory independent of cohort",
        {"sizes": [3, 10, 100, 1000], "distinct_routes": 1000, "foreign_routes": 0},
    ),
    "V06": (
        "Independent admission with reserved capacity",
        {"peer_success": 100, "overbooked": 0, "double_returns": 0},
    ),
    "V07": (
        "Late traffic after reassignment",
        {"old_dials": 0, "new_owner_old_items": 0, "stale_finalizations": 0},
    ),
    "V08": (
        "Renewal replay and out of order cancellation",
        {"renewals": 1, "active_after_end": False, "duplicate_entries": 0},
    ),
    "V09": (
        "Paid plan with allowance and overage",
        {"base": 900, "extra": 20, "due": 920, "provider_cost": 140},
    ),
    "V10": (
        "Atomic bundle spend and release",
        {"winners": 1, "reserved": 0, "consumed": 25, "available": 35},
    ),
    "V11": (
        "Uncertain provider receipt",
        {
            "retries": 0,
            "blocked_seconds": 60,
            "peer_calls": 1,
            "open_after_reconcile": 0,
        },
    ),
    "V12": (
        "Refund replay and tariff change",
        {"credit": 20, "original_due": 920, "net": 900, "imbalance": 0},
    ),
    "V13": (
        "Expiry during a call and web outage",
        {"completed": 1, "new_paid_sessions": 0, "number_reassigned": False},
    ),
    "V14": (
        "One authorized task with a lost wake-up",
        {
            "dials": 1,
            "results": 1,
            "foreign_events": 0,
            "pull_visible": True,
            "unrelated_history_reads": 0,
            "duplicate_dials_after_restart": 0,
        },
    ),
    "V15": (
        "Untrusted instructions and revoked permission",
        {
            "forbidden_dials": 0,
            "paid_requests": 0,
            "child_tasks": 0,
            "unauthorized_disclosures": 0,
            "retained_task_secrets": 0,
        },
    ),
    "V16": (
        "Ambiguous Telegram acceptance",
        {"sends": 1, "state": "unknown", "inbox_items": 1},
    ),
    "V17": (
        "Expand migrate rollback with a live lease",
        {"lost_calls": 0, "replayed_sends": 0, "resurrected_grants": 0},
    ),
    "V18": (
        "Gateway loss and isolated restore",
        {"unverified_reuse": 0, "external_sends": 0, "reopened_before_check": 0},
    ),
    "V19": (
        "WhatsApp capability boundary",
        {"unconsented_calls": 0, "pstn_bridges": 0, "external_requests": 0},
    ),
    "V20": (
        "Paid onboarding with unavailable inventory",
        {
            "captures_before_ready": 0,
            "renewals_before_ready": 0,
            "unassigned_charges": 0,
            "orphan_claims": 0,
            "duplicate_subscriptions": 0,
        },
    ),
}


def validate():
    spec = (DOCS / "ACCEPTANCE.md").read_text(encoding="utf-8")
    keys = [
        line.split("|")[1].strip()
        for line in spec.splitlines()
        if line.startswith("| V")
    ]
    if keys != list(CASES):
        raise ValueError("matrix rows differ from oracle")


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def compare(actual):
    if not isinstance(actual, dict) or set(actual) - CASES.keys():
        raise ValueError("unknown scenario")
    return {
        key: "BLOCKED"
        if key not in actual
        else "PASS"
        if json.dumps(actual[key], sort_keys=True)
        == json.dumps(expected, sort_keys=True)
        else "FAIL"
        for key, (_, expected) in CASES.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed", type=Path)
    args = parser.parse_args()
    validate()
    if args.observed is None:
        for key, (title, expected) in CASES.items():
            print(key, title, json.dumps(expected))
    else:
        results = compare(
            json.loads(
                args.observed.read_text(encoding="utf-8"), object_pairs_hook=unique
            )
        )
        for key, status in results.items():
            print(key, status)
        raise SystemExit(
            1
            if "FAIL" in results.values()
            else 2
            if "BLOCKED" in results.values()
            else 0
        )
