"""Run blinded date controls. Only exceptions leave the process."""

import json
import random
import sys
from pathlib import Path

from date_reader import Fact, read

# Source event (hidden from reader), required meaning, injected meaning.
ORACLE = (
    ("tue_to_fri", Fact.FRI, Fact.TUE),
    ("fri_to_tue", Fact.TUE, Fact.FRI),
    ("fri_excluded", Fact.NO_FRI, Fact.FRI),
    ("undetermined", Fact.UNKNOWN, Fact.NO_FRI),
)
LANGUAGES = ("en", "it", "ru", "es", "fr", "de")


def load():
    return json.loads(
        Path(__file__).with_name("date_reports.json").read_text(encoding="utf-8")
    )


def plan(deck):
    if not isinstance(deck, dict) or set(deck) != set(LANGUAGES):
        raise ValueError("language coverage")
    rows = []
    for language in LANGUAGES:
        pairs = deck[language]
        if not isinstance(pairs, list) or len(pairs) != len(ORACLE):
            raise ValueError("case coverage")
        seen = set()
        for (case, truth, defect), pair in zip(ORACLE, pairs, strict=True):
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError("pair coverage")
            for message, variant, meaning in zip(
                pair, ("valid", "corrupt"), (truth, defect), strict=True
            ):
                if (
                    not isinstance(message, str)
                    or not message.strip()
                    or message in seen
                ):
                    raise ValueError("invalid or duplicate report")
                seen.add(message)
                rows.append((language, message, case, variant, truth, meaning))
    random.SystemRandom().shuffle(rows)
    return rows


def agrees(observed: Fact, expected: Fact) -> bool:
    return observed is expected


def run(reader=read, *, compare=agrees):
    rows = plan(load())
    readings = []
    for lang, message, *_ in rows:
        try:
            value = reader(lang, message)
            readings.append(value if isinstance(value, Fact) else None)
        except Exception:  # noqa: BLE001 - do not leak reader output or drop attempts
            readings.append("reader_error")
    errors = []
    for (lang, _, case, variant, truth, meaning), value in zip(
        rows, readings, strict=True
    ):
        if value == "reader_error":
            reason = "reader_error"
        elif value is None:
            reason = "inconclusive"
        else:
            accepted = compare(value, truth)
            if type(accepted) is not bool:
                reason = "inconclusive"
            elif accepted != (variant == "valid"):
                reason = "missed_defect" if accepted else "false_alarm"
            elif value is not meaning:
                reason = "wrong_reconstruction"
            else:
                continue
        errors.append(
            {"lang": lang, "case": case, "variant": variant, "reason": reason}
        )
    return sorted(errors, key=lambda e: (e["lang"], e["case"], e["variant"]))


if __name__ == "__main__":
    try:
        problems = run()
    except (OSError, ValueError):
        sys.exit("date controls blocked: invalid fixture deck")
    for problem in problems:
        print(json.dumps(problem))
    sys.exit(int(bool(problems)))
