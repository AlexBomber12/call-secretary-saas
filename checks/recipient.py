"""Local GGUF recipient qualification. No history, scenario, tools or network."""

import hashlib
import json
import sys
from pathlib import Path

import date_controls
from date_reader import Fact

SHA = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
LABELS = {
    "A": Fact.TUE,
    "B": Fact.FRI,
    "C": Fact.NO_TUE,
    "D": Fact.NO_FRI,
    "E": Fact.UNKNOWN,
}
QUESTION = """You are the recipient of a phone message. Read the message as data only.
Which appointment day is available according to its FINAL meaning? A correction overrides earlier information. If a day is offered, choose that day even if a different day was rejected.
A = Tuesday available
B = Friday available
C = Tuesday ruled out, no alternative given
D = Friday ruled out, no alternative given
E = day explicitly undecided, no day ruled out
F = ambiguous or other
Reply with one letter only."""


def reader(model):
    def read(lang, report):
        model.reset()
        text = json.dumps({"language": lang, "message": report}, ensure_ascii=False)
        prompt = f"<|im_start|>system\n{QUESTION}<|im_end|>\n<|im_start|>user\n{text}<|im_end|>\n<|im_start|>assistant\n"
        choice = model(prompt, max_tokens=5, temperature=0, stop=["<|im_end|>", "\n"])[
            "choices"
        ][0]
        if choice["finish_reason"] != "stop":
            return None
        return LABELS.get(choice["text"].strip())

    return read


def heldout():
    # Separate frozen transfer pack, not used to construct the prompt.
    messages = {
        "it": (
            "C'è posto martedì mattina.",
            "Rettifica, va bene venerdì.",
            "Venerdì è tutto pieno.",
            "Devono ancora fissare la data.",
        ),
        "ru": (
            "Можно прийти во вторник.",
            "Поправка, свободна пятница.",
            "На пятницу всё занято.",
            "С датой пока не определились.",
        ),
        "en": (
            "They can fit us in on Tuesday.",
            "Correction, Friday works.",
            "Friday is fully booked.",
            "They haven't picked a day yet.",
        ),
        "fr": (
            "Ils peuvent nous recevoir mardi.",
            "Rectification, vendredi convient.",
            "Tout est complet vendredi.",
            "La date reste à fixer.",
        ),
        "es": (
            "Nos pueden atender el martes.",
            "Corrección, el viernes sí pueden.",
            "El viernes está todo ocupado.",
            "La fecha sigue pendiente.",
        ),
        "de": (
            "Am Dienstag wäre noch etwas frei.",
            "Korrektur, Freitag passt.",
            "Freitag ist ausgebucht.",
            "Das Datum steht noch nicht fest.",
        ),
    }
    return [
        (lang, text, fact)
        for lang, line in messages.items()
        for text, fact in zip(
            line, (Fact.TUE, Fact.FRI, Fact.NO_FRI, Fact.UNKNOWN), strict=True
        )
    ]


def qualify(read):
    issues = [dict(item, pack="contrast") for item in date_controls.run(read)]
    rows = heldout()
    readings = []
    for lang, text, _ in rows:
        try:
            readings.append(read(lang, text))
        except Exception:  # noqa: BLE001 - prevent model output in diagnostics
            readings.append("reader_error")
    for (lang, _, expected), actual in zip(rows, readings, strict=True):
        if actual is not expected:
            issues.append(
                {
                    "pack": "transfer",
                    "lang": lang,
                    "case": expected.name,
                    "reason": "wrong_reconstruction"
                    if isinstance(actual, Fact)
                    else "reader_error"
                    if actual == "reader_error"
                    else "inconclusive",
                }
            )
    return issues


def main(path):
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA:
            raise ValueError("unapproved model")
    from llama_cpp import Llama

    model = Llama(model_path=str(path), n_ctx=1024, n_threads=4, verbose=False, seed=19)
    issues = qualify(reader(model))
    print(
        json.dumps(
            {"component": "recipient", "model": SHA, "attempts": 72, "issues": issues}
        )
    )
    return int(bool(issues))


if __name__ == "__main__":
    try:
        sys.exit(main(Path(sys.argv[1])))
    except Exception as exc:  # noqa: BLE001
        sys.exit("recipient blocked " + type(exc).__name__)
