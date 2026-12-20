"""Finite reference grammar for single-day synthetic availability answers only."""

import unicodedata
from enum import Enum, auto


class Fact(Enum):
    TUE = auto()
    FRI = auto()
    NO_TUE = auto()
    NO_FRI = auto()
    UNKNOWN = auto()


# A lexicon of atomic clauses. Compose clauses rather than matching entire controls.
# Position of the date token, not its spelling, conveys polarity.
LEXICON = {
    "en": (
        ("tuesday", "friday"),
        "{} is available",
        "{} is unavailable",
        "no slots on {}",
        "not {}",
        "but {}",
        "the day is unknown",
    ),
    "it": (
        ("martedì", "venerdì"),
        "{} è disponibile",
        "{} non è disponibile",
        "non ci sono posti per {}",
        "non {}",
        "ma {}",
        "il giorno non è ancora deciso",
    ),
    "ru": (
        ("во вторник", "в пятницу"),
        "есть место {}",
        "{} мест нет",
        "на {} нет мест",
        "не {}",
        "а {}",
        "день пока неизвестен",
    ),
    "es": (
        ("el martes", "el viernes"),
        "{} está disponible",
        "{} no está disponible",
        "no hay citas para {}",
        "no {}",
        "sino {}",
        "aún no se sabe el día",
    ),
    "fr": (
        ("mardi", "vendredi"),
        "{} est disponible",
        "{} est indisponible",
        "aucun créneau {}",
        "pas {}",
        "mais {}",
        "le jour reste à déterminer",
    ),
    "de": (
        ("dienstag", "freitag"),
        "{} ist verfügbar",
        "{} ist nicht verfügbar",
        "keine termine am {}",
        "nicht am {}",
        "sondern am {}",
        "der tag steht noch nicht fest",
    ),
}


def read(language, report):
    if language not in LEXICON or not isinstance(report, str) or len(report) > 256:
        return None
    text = " ".join(
        unicodedata.normalize("NFC", report).casefold().split()
    ).removesuffix(".")
    days, yes, no, none, first, last, unknown = LEXICON[language]
    if text == unknown:
        return Fact.UNKNOWN
    clauses = text.split(", ")
    for i, day in enumerate(days):
        positive = (Fact.TUE, Fact.FRI)[i]
        negative = (Fact.NO_TUE, Fact.NO_FRI)[i]
        other = days[1 - i]
        if text == yes.format(day):
            return positive
        bare = day.split()[-1] if language == "ru" else day
        if text in (no.format(day), none.format(bare)):
            return negative
        if clauses == [first.format(other), last.format(day)]:
            return positive
        second = "есть {}" if language == "ru" else yes
        if clauses == [no.format(other), second.format(day)]:
            return positive
    return None
