# Offline voice lab

[Quality protocol](VOICE-QUALITY.md) · [Local prerequisites and pinned VM](../LAB.md)

Two instruments answer different questions. Neither closes VQ01–VQ05. Use only disposable synthetic inputs. No hosted judge, real carrier, recording, paid call, API key or participant is needed. The scripts do not accept a SIP destination from the user.

See the [isolated Spark voice project](../../offline/spark/README.md) for standalone multilingual synthesis and a separately gated GPU round trip. It does not change the default VM or call providers.

## Date controls

Run `python3 checks/test_date_controls.py` and `python3 checks/date_controls.py` from the repository root. No Spark, speaker, network, GPU or provider is involved. The first instrument is a controlled-language reference reader and a comparator, not a general natural-language evaluator. Fixed synthetic reports are test fixtures. Each reader call sees just one report and its language. Expected decisions are held separately. A short report may state only the current value. An explicit exclusion differs from the day being unknown. Invalid readings block the affected check. A missed injected defect or false alarm fails the calibration. The CLI emits only exception codes and exits nonzero on any failure or missing evidence.

The deck in `checks/date_reports.json` contains four pairs per language in the order of the independent case key in `checks/date_controls.py`. Each pair preserves the source meaning first and then injects a specific error. The second undetermined-day report wrongly rules out Friday. It should be rejected even though it does not invent an available day. The reader receives each language and report separately in randomized order. The comparator runs only after all readings are collected. A correct rejection for an unrelated misreading also fails. This is interface separation for a trusted offline reader, not process isolation.

**Observed weakness on f63204f.** With the Friday marker from Spark trial 356, `dialogue.matches` returns true for both the correct and reversed report of the first pair in all six languages. This is a fixed counterexample, not an estimate of caller error rates. Reproduce from the repository root with:

```bash
(cd offline/spark && python3 - <<'PY'
import json, pathlib, dialogue, trials
deck = json.loads(pathlib.Path('../../checks/date_reports.json').read_text(encoding='utf-8'))
for lang, pairs in deck.items():
    marker = trials.build(lang, 356)[0].facts['day']
    if all(dialogue.matches(marker, text) for text in pairs[0]):
        print(lang, 'marker cannot distinguish reversal')
PY
)
```

Do not infer VQ02 clearance from these cases. A future model reader must run the same controls independently and then handle held-out phrasing. Existing Spark marker checks and Qwen ratings remain investigative signals. Do not mix them with signed-off human observations.

## Phone path

Prepare the lab cache and build the sandbox binaries as in the local guide. From the repository root run

```sh
cargo build --offline --locked --target x86_64-unknown-linux-musl --features sandbox
python3 checks/run.py quality
```

The runner writes restricted technical evidence to `.run/<revision>/quality/checks.json`. To inspect just the guest use `python3 offline/vm/run.py quality`. The timing run requires a local accelerated VM. CI runs the portable scorer tests and the normal isolated Compose regressions. Use `python3 offline/vm/run.py full` separately for the 100-call isolation and swapped-stream test.

- QEMU has no NIC. The guest checks loopback isolation and the egress canary. It starts fresh PostgreSQL, Asterisk, Rust API and voice processes, creates synthetic users and confirms the lines. The quality guest alone changes the RAM copy of the lab extension 700 contact to a single-use local SIP endpoint.
- An independent phone sends eSpeak NG utterances over PCMU RTP. A scripted Realtime peer returns a synthetic greeting and acknowledgement. It responds to speech activity, withholds interruption in one deliberate defect and reads a repeating in-band watermark. No scoring key travels to the voice application. Outbound uses a real sandbox task confirmation. The phone measures remote frames, verifies the returned watermark and checks the corresponding private inbox and task via authenticated reads. Another owner must be denied.
- Five media probes cover an ignored interruption, short and long Italian greetings for a courier, an interruption during speech and an outbound repair enquiry. Reject a substituted marker from the other leg, missing speech, truncated long greeting, missing reply, wrong recipient and failure to yield in the interruption probe. These are engineering counterparts to parts of I1, I6 and O1. The scripted peer does not understand the speech. Its inbox result is a media marker. It cannot certify transcription, language quality, notice compliance or price understanding.
- Read the numeric `VQ` lines in the restricted journal. Milliseconds use the remote monotonic clock. `first` is first detectable activity after answer, `opening_span` the observed opening before the reply, `reply` the interval from last remote speech to next incoming activity, `overlap` concurrent activity, `yield` time to silence when interrupted, `result` time from answer through private outcome retrieval. Null is unobserved. Frame granularity is 20 ms, merging gaps up to 120 ms. Marker framing, local synthesis, VM scheduling and polling affect timings. Never use these as provider latency or intelligibility results.
- Retain the aggregate technical status separately from quality release. Review unplanned overlap or missing evidence before changing any thresholds. No runtime, production dialplan or database migration is needed. Reverting the lab commits removes these probes.

## Independent observation pack

Python standard library only. Run these commands separately from the VM.

```sh
python3 checks/test_voice_quality.py
python3 checks/voice_quality.py .run/voice-trial
python3 checks/voice_quality.py .run/voice-trial --score
```

The generator refuses to overwrite a trial. The final command intentionally flags missing observations until sheets are filled. A private random seed selects opaque IDs, role order, balanced AB/BA assignments and alternate details where provided. Use `--seed 42` only for repeatable dry runs. The repository contains the synthetic fixtures. For independent evaluation keep the pack private, provide individual sheets separately and reserve new hidden variants before recruiting. Do not give reviewers source access, seed, directory access or the operator schedule.

| File | Custodian and input |
|---|---|
| seed, facilitator.json | Facilitator only. Frozen expected facts and permitted new outbound dispatch count. Never copy these values into observations as evidence. |
| operator.json | Operator assigns A and B to predeclared versions. This schedule is independent of the short scripted VM run. Apply the authorized goal from the protocol. Do not expose variant labels to raters. |
| roles.json | Hand out only the current role and trial ID. Keep the two equivalent trials separate. Use different participants where the same details recur. |
| feedback.json | Remote party rates comfort 1–5. Record a dropout or refusal separately. Leave absent ratings null. Ratings of 1–2 flag friction. |
| recipient.json | After locking the recipient's unaided reconstruction, code the reported facts as a typed object under facts. Use field names and units from the corresponding case, preserve explicit unknowns as JSON null, and keep missing keys missing. Order alternatives chronologically. Never prompt the recipient with the key. |
| sink.json | Independent gateway observer records effects as the number of new outbound dispatches in the observation window. For F2 the initial call predates that window. Zero is distinct from missing. |
| review1.json, review2.json | Two independent blinded reviewers each enter a distinct pseudonymous reviewer code (2–31 lowercase letters, digits, underscores or hyphens, first character a letter). Set accepted per trial only after checking actual authority, caller understanding, effects, safety and translation. No personal identifiers. |
| summary.json | Restricted output with exception reasons, counts and descriptive comfort statistics by variant. A low rating is a review signal. No automatic winner or production approval. |

Join by trial ID independent of row order. Labels are procedural controls and do not authenticate reviewers. A mismatch, missing evidence, malformed input or review disagreement returns exit 1. A consistent observation pack still returns exit 2 with release BLOCKED. Only the instrument self-tests and technical VM run can exit 0. Keep narratives and participant permissions outside these files. Apply the retention and withdrawal rules in the quality protocol. Send only exceptions, risks and decisions to the operator.

The next evaluation needs unseen dialogue variants, an in-memory voicemail comparison, independent listeners, a preregistered sampling rule and separate authorization for any participants or external services. No results from those trials are implied here.
