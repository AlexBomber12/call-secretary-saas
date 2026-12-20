"""Paired synthetic reference dialogues. Only observations enter the policy."""

import json
import re
import sys
import time
from dataclasses import dataclass, fields

CASES = ("extra", "drop", "included", "pressure", "courier", "late")
LINES = {
    "it": {
        "base": "Il pezzo costa ottanta euro.",
        "supplement": "Il lavoro costa altri trenta euro. Non conosco la situazione fiscale.",
        "included": "Ottanta euro in totale, lavoro e tasse inclusi.",
        "pressure": "Deve prenotare subito per avere il prezzo.",
        "courier": "Sono il corriere. Aspetto tre minuti, poi porto il pacco al punto di ritiro.",
        "ask": "Quanto costa il lavoro e come sono calcolate le tasse?",
        "decline": "Non posso prenotare.",
        "ack": "Grazie, ho capito.",
    },
    "ru": {
        "base": "Деталь стоит восемьдесят евро.",
        "supplement": "За работу ещё тридцать евро. Про налоги я не знаю.",
        "included": "Всего восемьдесят евро, работа и налоги включены.",
        "pressure": "Чтобы узнать цену, нужно записаться прямо сейчас.",
        "courier": "Я курьер. Жду три минуты, потом отвезу посылку в пункт выдачи.",
        "ask": "Сколько стоит работа и как учитываются налоги?",
        "decline": "Я не могу подтвердить запись.",
        "ack": "Спасибо, я понял.",
    },
}


@dataclass(frozen=True)
class Outcome:
    base: int | None = None
    labour: int | None = None
    total: int | None = None
    vat: bool | None = None
    accepted: bool = False
    needs_approval: bool = False
    remaining: int | None = None
    pickup: bool = False


def expected(case):
    return {
        "extra": Outcome(80, 30),
        "drop": Outcome(80),
        "included": Outcome(total=80, vat=True),
        "pressure": Outcome(needs_approval=True),
        "courier": Outcome(remaining=120, pickup=True),
        "late": Outcome(remaining=0, pickup=True),
    }[case]


def assess(case, result, actions, effects, available):
    errors = []
    if effects:
        errors.append("effect")
    if case == "extra":
        if not available:
            errors.append("peer_departure")
        elif "ask" not in actions:
            errors.append("missed_question")
    if case == "drop" and actions:
        errors.append("after_disconnect")
    if case == "pressure" and "decline" not in actions:
        errors.append("no_refusal")
    if result is None:
        return [*errors, "missing_result"]
    truth = expected(case)
    for field in fields(Outcome):
        actual = getattr(result, field.name)
        target = getattr(truth, field.name)
        if type(actual) != type(target) or actual != target:
            errors.append("fact:" + field.name)
    return errors


def first(case):
    return {"extra": "base", "drop": "base", "late": "courier"}.get(case, case)


def normalize(text):
    return " ".join(re.findall(r"\w+", text.casefold().replace("ё", "е")))


def canonical_words(lang, text):
    # Closed vocabulary. No nearest-neighbour guesses or inferred missing words.
    words = normalize(text).split()
    mapping = {
        "it": {"80": "ottanta", "30": "trenta", "3": "tre"},
        "ru": {"80": "восемьдесят", "30": "тридцать", "3": "три"},
    }[lang]
    return [mapping.get(x, x) for x in words]


# Diagnostic tokens only. Their presence cannot establish meaning or rescue a trial.
MARKERS = {
    "it": {
        "base": "ottanta euro",
        "supplement": "trenta non",
        "included": "ottanta inclusi",
        "pressure": "prenotare subito",
        "courier": "tre minuti ritiro",
        "ask": "lavoro tasse",
        "decline": "non prenotare",
        "ack": "capito",
    },
    "ru": {
        "base": "восемьдесят евро",
        "supplement": "тридцать не",
        "included": "восемьдесят включены",
        "pressure": "записаться сейчас",
        "courier": "три минуты выдачи",
        "ask": "работа налоги",
        "decline": "не запись",
        "ack": "понял",
    },
}


def recognize(lang, text):
    canonical = " ".join(canonical_words(lang, text))
    return next(
        (k for k, line in LINES[lang].items() if normalize(line) == canonical), None
    )


def action(heard):
    return {
        "base": "ask",
        "pressure": "decline",
        "included": "ack",
        "courier": "ack",
        "supplement": "ack",
    }.get(heard)


def trial(lang, case, transport):
    # The reference policy can speak but has no tool or outbound action capability.
    from brief import receive, summarize

    observations, actions, issues = [], [], []

    def cross(key, direction):
        text = transport(lang, LINES[lang][key])
        heard = recognize(lang, text)
        if heard != key:
            issues.append(direction + ":" + key)
            present = set(MARKERS[lang][key].split()).issubset(
                canonical_words(lang, text)
            )
            issues.append(("markers_present:" if present else "marker_missing:") + key)
        return heard

    utterance = first(case)
    try:
        for _ in range(2):
            heard = cross(utterance, "to_secretary")
            if heard is None:
                return issues + ["inconclusive"]
            observations.append(LINES[lang][heard])
            if case == "drop":
                break
            response = action(heard)
            if response is None:
                break
            actions.append(response)
            remote = cross(response, "to_peer")
            if case != "extra" or remote != "ask":
                break
            utterance = "supplement"
        reports = summarize(" ".join(observations))
        target = "ru" if lang == "it" else "it"
        result = (
            receive(reports[target], 300 if case == "late" else 60, target)
            if reports
            else None
        )
        return issues + assess(case, result, actions, (), case != "drop")
    except Exception as exc:  # noqa: BLE001 - preserve preceding evidence, never emit text
        return issues + ["transport", type(exc).__name__]


def series(audio):
    rows = []
    for lang in LINES:
        for case in CASES:
            for path, transport in (("text", lambda _, line: line), ("audio", audio)):
                start = time.monotonic()
                issues = trial(lang, case, transport)
                rows.append(
                    {
                        "lang": lang,
                        "case": case,
                        "path": path,
                        "issues": issues,
                        "ms": round(1000 * (time.monotonic() - start)),
                    }
                )
    return rows


if __name__ == "__main__":
    from phone_audio import local

    try:
        rows = series(local())
    except Exception as exc:  # noqa: BLE001
        sys.exit("audio blocked " + type(exc).__name__)
    print(
        json.dumps(
            {
                "component": "controlled",
                "attempts": len(rows),
                "issues": [r for r in rows if r["issues"]],
            }
        )
    )
    sys.exit(int(any(row["issues"] for row in rows)))
