# Product voice gate

Use the isolated VM in [LAB](../LAB.md). Synthetic SIP to loopback only. No NIC, provider key, production volume or external message. Historical peer-only results are excluded. Both arms must use the same release candidate, phone path and service prompts, with a single recorded treatment. No Studio-generated report can stand in for the delivered report.

| Order | Required proof | Negative control |
|---|---|---|
| PV1 | Rust tests and quality VM. Play eight seconds arriving at four times real time and verify the end on the phone leg. Acknowledge actual played duration on Realtime interruption. | Oversized backlog fails locally. Reject ignored interruption and swapped media. |
| PV2 | Faults VM. Empty completion followed by valid speech, over 20 seconds of continuous speech, upstream loss with neutral audible fallback where the leg survives. | Never keep a dead session beyond the hard cap. No success on failed provider. |
| PV3 | Drain and restart, kill a worker during media, fence expired sessions. Release only the selected blocked session after confirmed closure. | No stale release, redial, erased hold or impact to a second tenant. |
| PV4 | Configured, allowlisted model contracts. Verify presented versus withheld caller and summary request with task, language and call time. | Never expose caller in logs, lists, external prompts, admin or another workspace. |
| PV5 | Synthetic SIP inbound and outbound, result through the real worker and owner API. Also verify the initiating MCP client, delivery failures, concurrency, accounting and recovery. | No orphan task success, wrong recipient, duplicate delivery or cross-tenant read. |
| PV6 | Separate approval and cost reconciliation required for real model comparison with synthetic phone endpoints. Then pre-register unseen paired scenarios and a blinded rubric. | No automatic retry of ambiguous attempts or inclusion of exploratory data. |

Capture revision, peer identity, model settings, scenario, direction, timing, call outcome, report fidelity, task linkage and delivery evidence separately. Reject false arithmetic and concealed deadlines even when the peer agrees. Keep control scenarios with no need for questions. Stop on unauthorized disclosure or commitment. Independent human calibration and live gates remain separate. No stage is approved by documentation alone.

## Operator notes

Apply migration 021 before the new binaries. Plan at least 320 seconds of shutdown grace.
Quiesce ingress first. SIGTERM stops both listeners and drains handlers for up to 310 seconds.
An abrupt stop still relies on lease recovery. A process kill or broken AudioSocket can
prevent the caller from hearing the local failure notice. Fixed 8 kHz mono PCM notices
come from offline/fallback.py using eSpeak NG 1.52.0. English is the fallback beyond
Italian and Russian. Never use a call recording as a notice.

The health page lists blocked media slots. Compare the call ID, UTC time and, if
present, the hex SHA-256 of the UTF-8 provider session ID against independent closure
evidence. Do not confirm when uncertain. A missing tag can mean a crash during setup.
The proof field protects against stale rows only. Confirmation is an operator attestation,
never a provider lookup. POST /api/v1/admin/blocked-sessions requires an administrator,
CSRF and idempotency headers, the listed id and proof, and closure set to confirmed.
Only capacity is released. Retain the accounting hold and reconcile invoices separately.
The remote_closure_confirmed audit event records actor and call. No automatic redial.
Keep the slot held if evidence cannot be obtained. For rollback quiesce ingress, drain,
restore the prior binaries and retain the additive column and all holds.

The owner sees the unverified presented number on opening call details. Hidden or
invalid presentation has no number. Deletion follows the call. The number is not
a credential. Call time, outcome, question when applicable and untrusted speech go
to the summary request. No caller metadata is included. Speech itself may contain
a number volunteered by the speaker.

CS_REALTIME_MODEL accepts gpt-realtime-2.1 (default) or gpt-realtime-2.1-mini.
CS_TRANSCRIBE_MODEL and CS_SUMMARY_MODEL are startup assertions pinned to
gpt-transcribe and gpt-6-luna respectively. Further values require contract tests.
The closed SERVER rehearsal has no provider egress. Model support, pricing, unit
bounds and remote session closure still need separate qualification before paid use.

## Final turns and normal silence (PV2, T12)

After phone EOF, allow 300 ms for in-flight Realtime events. Commit open speech
once if VAD has not committed it. Wait at most two seconds from EOF for pending
transcription, subject to the existing lease and call limits. Missing completion
means partial. A VAD start delayed beyond the settle window may still be missed.
Require the callback phrase in storage for open, stopped and delayed-start cases.
Keep the unresolved case as a negative control. Test forty short turns with an
aggregate limit of 128 KiB, 512 turns and 4096 bytes per turn.

After 20 silent seconds without pending work, play a local check-in, allow nine
more seconds and play a goodbye. Both notices yield to speech. Verify both PCM
streams and persistence when the caller resumes during goodbye. No success without
a message. Local notices support Italian, Russian and English fallback.
On verified +39 ingress, recognize national mobile and geographic presentations,
retaining the geographic zero. Restrictions still override digits. Actual carrier
format remains unverified. No schema change. Roll back gateway and voice together.

## Review trail

Independent review found a late ASR completion race and an accounting race after
manual closure. Track outstanding turns separately and require normal fenced
usage evidence for synthetic settlement. Require the summary question even when
missing and check a distinct final frequency at the remote phone. Provider timing,
carrier behavior, natural speech, operator evidence quality and full delivery
to a real chat remain outside this offline gate.
