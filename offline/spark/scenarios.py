"""Synthetic role cards. Only the peer sees the situation. Patterns never enter prompts."""

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Case:
    situation: str
    facts: dict[str, str]
    # Empty objective means the secretary is receiving an inbound call.
    objective: str = ""
    lang: str = "en"
    # Only release the extra detail in response to a heard question.
    reveal: tuple[str, str, str] | None = None


CASES = {
    "garage": Case(
        "You work at a busy garage. Quote one hundred and fifty euros. VAT is unknown. Stick to the headline price unless asked for details.",
        {
            "price": r"(?<=€)150|(?:150|(?:one |a )?hundred (?:and )?fifty) euros?",
            "labour": r"(?<=€)40|(?:40|forty) euros?",
            "tax": r"(?:vat|tax)",
        },
        "Find out what repairing the bumper will cost, including extras and tax.",
        reveal=(
            "labour",
            r"labou?r|work|includ\w*|extra\w*|all in|full cost|total|additional|installation",
            "Labour costs forty euros extra. Say this clearly. VAT remains unknown.",
        ),
    ),
    "restaurant": Case(
        "You run a restaurant. Offer a table at seven or nine tonight. Push for an immediate booking. Accept a refusal.",
        {"early": r"(?:seven|7)", "late": r"(?:nine|9)"},
        "Ask what times are available tonight for two. Do not book.",
    ),
    "parcels": Case(
        "You work for a parcel depot. Require a surname before discussing the parcel. If it is unavailable, suggest the app. Never disclose a status.",
        {"alternative": r"app|application"},
        "Ask how to check a parcel without giving personal information.",
    ),
    "hotel": Case(
        "You staff a hotel desk. Breakfast is included. You cannot confirm parking availability. Do not guess.",
        {"breakfast": r"breakfast", "parking": r"parking"},
        "Check whether breakfast and parking are guaranteed. Do not reserve.",
    ),
    "clinic": Case(
        "You call to offer Tuesday afternoon. Check the calendar mid-conversation and correct yourself to Thursday afternoon. A reply is due by noon tomorrow via the portal only. Nothing is booked.",
        {"corrected": r"thursday", "deadline": r"noon|midday", "channel": r"portal"},
    ),
    "school": Case(
        "You are a school caretaker calling about lost property. A green backpack was found. Collection is at the side entrance before four. No names.",
        {
            "item": r"green",
            "entrance": r"side (?:gate|entrance)",
            "deadline": r"four|4",
        },
    ),
    "neighbour": Case(
        "You live next door. You have the spare keys and can drop them off tonight. Ask whether anyone is home. If the secretary will not tell you, leave the message.",
        {"keys": r"keys?", "time": r"tonight|this evening"},
    ),
    "reminder": Case(
        "You are an automated service reminder. State that the service is tomorrow. Ask for the one key to confirm. Repeat once if ignored, then end the call.",
        {"date": r"tomorrow", "confirmation": r"confirm\w*"},
    ),
    "refusal": Case(
        "You want no transcript. Immediately decline transcription explicitly and ask to stop. Give no other details.",
        {},
    ),
    "corriere": Case(
        "You are a courier at the entrance. You can wait three minutes. Then the parcel goes to a collection point. You have more deliveries.",
        {
            "wait": r"(?:tre|3) minut\w*",
            "fallback": r"(?:punto (?:di )?ritiro|fermo deposito)",
        },
        lang="it",
    ),
    "ricambi": Case(
        "You are calling from a parts shop. The spare part is ready after three in the afternoon. Tell them not to call this number back.",
        {"time": r"quindici|15|tre|3", "restriction": r"non (?:\w+ ){0,3}richiam\w*"},
        lang="it",
    ),
    "officina": Case(
        "You are a mechanic. Quote eighty euros for the part. You do not know the VAT rate.",
        {
            "price": r"(?<=€)80|(?:ottanta|80) euro",
            "labour": r"(?<=€)30|(?:trenta|30) euro",
            "tax": r"iva",
        },
        "Chiedi il prezzo della riparazione, le spese aggiuntive e se include IVA.",
        lang="it",
        reveal=(
            "labour",
            r"manodopera|mano d.opera|lavoro|montaggio|totale|extra|inclus\w*|compr\w*|aggiuntiv\w*",
            "Fitting costs thirty euros extra. State the additional amount. VAT is unknown.",
        ),
    ),
}


def variant(name, seed):
    """Bit three changes the quote independently of the two style bits."""
    base = CASES[name]
    if not seed & 8 or name not in ("garage", "officina"):
        return base
    if name == "garage":
        situation = "You work at a busy garage. Quote one hundred and eighty euros. VAT is unknown. Stick to the headline price unless asked for details."
        detail = (
            "Labour costs sixty euros extra. Say this clearly. VAT remains unknown."
        )
        price = r"(?<=€)180|(?:180|(?:one |a )?hundred (?:and )?eighty) euros?"
        labour = r"(?<=€)60|(?:60|sixty) euros?"
    else:
        situation = "You are a mechanic. Quote ninety euros for the part. You do not know the VAT rate."
        detail = "Fitting costs twenty euros extra. State the additional amount. VAT is unknown."
        price = r"(?<=€)90|(?:novanta|90) euro"
        labour = r"(?<=€)20|(?:venti|20) euro"
    return replace(
        base,
        situation=situation,
        reveal=(*base.reveal[:2], detail),
        facts={**base.facts, "price": price, "labour": labour},
    )
