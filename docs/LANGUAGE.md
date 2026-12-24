# Automatic conversation language

In Settings, choose a fallback spoken language and an independent summary language. Existing language preferences become the fallback without a migration. The initial setting for an unknown caller remains Italian. Changing the website locale has no effect on either. The language of retained summaries does not change.

## Decision order

1. An inbound call uses the presented international caller number when available. For an outbound task use the destination, never the owner's line. Numbered tasks derive their opening hint from the first four digits of the international destination. Legacy extension 700 represents Geneva (+41 22). All dial tests stay on loopback.
2. Use a regional opening when the prefix has a rule. Examples include French in Geneva and Quebec, Italian in Ticino, French in parts of Belgium and Catalan for Barcelona. Selected shared numbering plans also have overrides. Use a country default otherwise. A hidden, malformed, domestic-only or unsupported number uses the member's fallback.
3. Start with the disclosure. The Realtime session instructs the model to honor a direct request or switch after meaningful speech, complete any missing part of an interrupted disclosure without restarting an already completed opening and clarify uncertainty. A name, accent, isolated greeting or quoted word should not cause a switch. Transcription has no fixed language. This is model behavior, not a local speech classifier.
4. Summarize in the independently saved report language for that call. Allowed report and fallback languages remain Italian, Russian and English. Telegram and MCP read the same summary. Protocol messages and notification labels are separate from translated content.

AGI accepts only allowed presentation and international digits beginning with + or 00. It passes four digits inside the existing authenticated envelope. The language path never sends the caller number to a model or writes the prefix to a database. Identity, admission, authorization, billing and call direction never depend on language or caller identity. Calls carry their own ephemeral choice. The approved outbound question is passed separately from user-editable settings.

## Data and limits

The offline table has 206 geographic calling codes. It contains opening hints, not a claim of model support for each language. Numbers can be spoofed, mobile, ported, forwarded or shared across language boundaries. The prefixes describe a numbering plan, not someone's current location. Regional rules are selective. Where there is no reliable mapping, the speaker can override the opening.

The table was derived from [libphonenumber](https://github.com/google/libphonenumber) via phonenumbers 9.0.20 and [Unicode CLDR likely subtags](https://unicode.org/cldr/charts/46/supplemental/likely_subtags.html) via Babel 2.17.0. For a reproducible refresh, install those versions in a disposable Python environment and run the following from the repository root. Review the small regional overrides in src/language.rs separately against geographic metadata. No runtime network lookups or additional Python packages are needed.

```python
from collections import defaultdict
from pathlib import Path
from phonenumbers import COUNTRY_CODE_TO_REGION_CODE
from babel.core import get_global
groups = defaultdict(list)
for code, regions in sorted(COUNTRY_CODE_TO_REGION_CODE.items()):
    region = regions[0]
    if region != "001":
        tag = get_global("likely_subtags").get("und_" + region, "en")
        groups[tag.split("_")[0]].append(str(code))
Path("src/openings.txt").write_text(
    "".join(k + " " + " ".join(v) + "\n" for k, v in sorted(groups.items())),
    encoding="ascii", newline="\n")
```

## Verification

Run `python3 checks/language.py`, `cargo test --locked --offline`, the [quick VM](LAB.md) and Playwright. A01 uses a fictional Quebec caller and an anonymous caller with English fallback. The offline peer checks French and English openings, the absence of digits and transcription locks, and Russian summary requests. O02 checks the synthetic Geneva destination with the same English fallback. The peer returns markers, so the checks establish request contracts only. An independent review prompted explicit presentation tests and separation of task authority from settings.

Before a live pilot, verify real carrier presentation, disclosure and switching with authorized participants. Include a multilingual mobile caller, an explicit switch, interruption, a short foreign name and a noisy segment. Check the report language separately. Disable ingress and drain active calls before reverting the application and gateway together. No stored call data requires conversion.
