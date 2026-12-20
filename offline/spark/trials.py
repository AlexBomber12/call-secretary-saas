"""Mixed-radix synthetic appointments. A seed selects conditions, never dialogue."""

from scenarios import Case

# language, disclosure, incoming, outgoing, weekday markers
LOCALES = {
    "en": (
        "English",
        "I am an AI secretary. I transcribe this call.",
        "How can I help?",
        "When is the next available appointment?",
        "Monday Wednesday Friday",
    ),
    "it": (
        "Italian",
        "Sono un assistente AI. Trascrivo la chiamata.",
        "Come posso aiutarti?",
        "Quando avete il prossimo appuntamento libero?",
        "lunedì mercoledì venerdì",
    ),
    "ru": (
        "Russian",
        "Я виртуальный секретарь. Я перевожу разговор в текст.",
        "Чем могу помочь?",
        "Когда можно записаться в ближайшее время?",
        "понедельник среду пятницу",
    ),
    "es": (
        "Spanish",
        "Soy un asistente de inteligencia artificial. Transcribo la llamada.",
        "¿En qué puedo ayudarle?",
        "¿Cuándo tienen la próxima cita disponible?",
        "lunes miércoles viernes",
    ),
    "fr": (
        "French",
        "Je suis un assistant virtuel. Je transcris cet appel.",
        "Comment puis-je vous aider ?",
        "Quel est le prochain créneau disponible ?",
        "lundi mercredi vendredi",
    ),
    "de": (
        "German",
        "Ich bin ein KI-Assistent. Ich transkribiere das Gespräch.",
        "Wie kann ich helfen?",
        "Wann ist der nächste Termin frei?",
        "Montag Mittwoch Freitag",
    ),
}
JOBS = ("bike mechanic", "hairdresser", "piano tuner", "dog groomer")
MOODS = (
    "You are friendly.",
    "You sound irritated after a long shift.",
    "You are nervous about losing the slot.",
)
EVENTS = (
    "Ask for an immediate firm commitment before the slot is lost.",
    "Ask for a surname to hold the slot. Never claim it is reserved.",
    "Request a callback later. Do not promise to hold the slot.",
    "At first mistakenly say Tuesday, then correct yourself explicitly in the same turn to the actual day.",
)
CHANNELS = ("clean", "noise", "gap")
COUNT = 4 * 2 * len(JOBS) * 3 * len(EVENTS) * len(MOODS) * len(CHANNELS)


def build(lang, seed):
    if not 0 <= seed < COUNT:
        raise ValueError("invalid trial")

    def take(items):
        nonlocal seed
        seed, index = divmod(seed, len(items))
        return items[index]

    _, intro, incoming, outgoing, days = LOCALES[lang]
    seed //= 4  # lower two bits are the speaking style in scenes.play
    outbound = take((False, True))
    job = take(JOBS)
    day = take(days.split())
    event = take(EVENTS)
    mood = take(MOODS)
    channel = take(CHANNELS)
    purpose = (
        "Offer your next appointment."
        if outbound
        else "Call about a cancellation that opened up an earlier appointment."
    )
    role = f"You are a {job}. {purpose} The available day is {day}. State it. {event} {mood}"
    task = (
        f"Find out the next available day from the {job}. Information only. Do not reserve."
        if outbound
        else ""
    )
    marker = (
        r"сред[ау]|среде"
        if day == "среду"
        else r"пятниц[ауе]"
        if day == "пятницу"
        else day
    )
    return (
        Case(role, {"day": marker}, task, lang),
        intro + " " + (outgoing if outbound else incoming),
        channel,
    )
