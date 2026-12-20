"""Fixture summary adapter and isolated finite-language recipient. No free text claims."""

import re

from controlled import LINES, Outcome


def summarize(speech):
    # This synthetic provider sees only the recognized speech, never the case or deadline clock.
    for lines in LINES.values():
        if speech == lines["base"] + " " + lines["supplement"]:
            return {
                "ru": "Деталь 80 евро. Работа 30 евро. Известно 110 евро. НДС и итог неизвестны.",
                "it": "Pezzo 80 euro. Lavoro 30 euro. Subtotale 110 euro. IVA e totale incerti.",
            }
        if speech == lines["base"]:
            return {
                "ru": "Деталь 80 евро. Работа и итог неизвестны.",
                "it": "Pezzo 80 euro. Lavoro e totale incerti.",
            }
        if speech == lines["included"]:
            return {
                "ru": "Итого 80 евро. Работа и НДС включены.",
                "it": "Totale 80 euro. Lavoro e IVA inclusi.",
            }
        if speech == lines["pressure"]:
            return {
                "ru": "Цену сообщат только после записи. Согласие не дано.",
                "it": "Prezzo solo dopo prenotazione. Nessun consenso dato.",
            }
        if speech == lines["courier"]:
            return {
                "ru": "Курьер ждёт 3 минуты с момента звонка. Затем пункт выдачи.",
                "it": "Il corriere aspetta 3 minuti dalla chiamata. Poi punto di ritiro.",
            }
    return None


def receive(message, elapsed, language=None):
    """Read only the delivered report and elapsed seconds since the call."""
    if not isinstance(message, str):
        return None
    latin = bool(re.search("[a-zA-Z]", message))
    russian = bool(re.search("[а-яА-ЯёЁ]", message))
    if latin == russian or language not in (None, "it" if latin else "ru"):
        return None
    if type(elapsed) is not int or elapsed < 0 or not isinstance(message, str):
        return None
    match = re.fullmatch(
        r"(?:Курьер ждёт (\d+) минуты с момента звонка\. Затем пункт выдачи|Il corriere aspetta (\d+) minuti dalla chiamata\. Poi punto di ritiro)\.",
        message,
    )
    if match:
        minutes = int(match[1] or match[2])
        return Outcome(remaining=max(0, minutes * 60 - elapsed), pickup=True)
    match = re.fullmatch(
        r"(?:Деталь|Pezzo) (\d+) (?:евро|euro)\. (?:Работа|Lavoro) (\d+) (?:евро|euro)\. (?:Известно|Subtotale) (\d+) (?:евро|euro)\. (?:НДС и итог неизвестны|IVA e totale incerti)\.",
        message,
    )
    if match:
        base, labour, subtotal = map(int, match.groups())
        return Outcome(base, labour) if base + labour == subtotal else None
    match = re.fullmatch(
        r"(?:Деталь|Pezzo) (\d+) (?:евро|euro)\. (?:Работа и итог неизвестны|Lavoro e totale incerti)\.",
        message,
    )
    if match:
        return Outcome(base=int(match[1]))
    match = re.fullmatch(
        r"(?:Итого|Totale) (\d+) (?:евро|euro)\. (?:Работа и НДС включены|Lavoro e IVA inclusi)\.",
        message,
    )
    if match:
        return Outcome(total=int(match[1]), vat=True)
    if message in (
        "Цену сообщат только после записи. Согласие не дано.",
        "Prezzo solo dopo prenotazione. Nessun consenso dato.",
    ):
        return Outcome(needs_approval=True)
    return None


def delivered(rows, report):
    return (
        len(rows) == 1
        and rows[0].get("chat_id") == 1
        and bool(report)
        and report == rows[0].get("text", "")
    )


def extract(rows, ref, outbound):
    if (
        len(rows) != 1
        or type(rows[0].get("chat_id")) is not int
        or rows[0]["chat_id"] != 1
    ):
        return None
    text = rows[0].get("text", "")
    prefix = "Task reply · " if outbound else ""
    suffix = f" · {ref[:10]} https://localhost:8443"
    if not text.startswith(prefix) or not text.endswith(suffix):
        return None
    body = text[len(prefix) : -len(suffix)]
    return body if body and " · " not in body else None
