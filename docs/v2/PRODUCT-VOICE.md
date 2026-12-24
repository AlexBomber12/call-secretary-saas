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

At phone EOF, allow 300 ms for in-flight Realtime events. When no turn is
outstanding, count elapsed digital silence already forwarded towards this wait.
Cap the credit by actual audio duration. Even one nonzero PCM byte resets it. Keep the 500 ms T05 teardown
deadline including the health read. Commit open speech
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

## Duplex comparison

Use the clean checkout, pinned tools and VM assets in [LAB](../LAB.md).
Run from the root with Python 3.12 or later.

- `python checks/openai_voice.py offline` runs the original four synthetic
  secretary profiles with the same scripted telephone. Inspect the generated
  .run/voice-journal entry even when there are no new exceptions.
- `python checks/product_compare.py offline` runs two separate NIC-less guests
  against identical Rust binaries. The caller speaks the Live 1.2 protocol
  in both. The secretary uses Live 1.2 then Realtime 2.1. Both provider ends
  are deterministic substitutes. The caller adapter accepts a socket supplied
  by the harness. It has no dial command, credentials or provider connector.
  Audio crosses the actual PCMU phone, Asterisk, AudioSocket and Rust boundary.
  Only 20 ms PCMU loopback packets are supported. No raw audio is exported.
- For each arm require twelve caller closure receipts, twelve product receipts,
  paired Italian and Russian cases, including eight outbound and four inbound
  calls, with transcript, question, refusal, deadline, task, delivery and
  ownership assertions. Reject missing or duplicated receipts and mismatched
  profiles. Stop on failure. These synthetic receipts demonstrate protocol
  behavior only. Never infer costs, response latency or linguistic quality.
- `python checks/product_compare.py pilot` previews six exploratory pairs
  across six languages. `preview` lists all 36 prior scenarios in both arms.
  Neither executes them. Keep caller-only notes separate. Pass only the
  approved title for outbound tasks. Inbound has no privileged briefing.
  Use the same language, role and style within a pair. Switch arm order
  across pairs. No secretarial prompt from Studio enters the product.
  These known cases cannot serve as held-out evidence.

## PV6 exploratory product pilot

Run `python3 -B offline/product_stack.py rehearse` on Linux with Docker Compose.
This builds the sandbox image and runs Italian outbound Live and Russian inbound
Realtime protocol substitutes in separate fresh Compose stacks. The only SIP
destination is loopback. No key, API charge or published port is involved.
The VM equivalents are `pilot-live`, `pilot-realtime` and the negative control `pilot-language`. Stop on any
failure. Rehearsal covers the Unix relay and product path. It cannot verify
the external sockets, systemd credential, model quality or Spark architecture.

The separately authorized experiment uses the twelve rows in
`python3 checks/product_compare.py pilot`. Live 1.2 plays the caller in both
arms. Only the Rust service creates the secretary session. It receives
an approved task title or a normal incoming call. Each pair changes the
secretary protocol and model together. Live receives an explicit opening
cue. Realtime receives response.create. Use the same sandbox executable,
voice, purpose, scenario, style, summary language and 120 s phone deadline.
Stop after 6 s of joint silence following two-sided speech. Silence alone
does not establish success. Record what the PCMU phone sent and heard.
Check the transcript, private API, outbound task link and exact delivered
text at the local Telegram substitute before two independent Astra requests.
The peer view lacks the goal and report. The owner view receives both.
Neither receives arm labels or the transcript. Both use the same judge model.
Record unresolved cases and compare within pairs. Never select a release
winner from these known scenarios or count provider loss as conversational failure.

Only the Spark owner may invoke `offline/product_owner.py` from an exact reviewed
Git archive, as root with a clean environment and /root as HOME. Arguments are
`approved-product-12`, the full archived SHA and reconciled project spend in
USD with two decimals, including pending usage. Never guess or reset this value.
Alternatively the owner can explicitly attest to at least USD 30 available
within the same USD 100 total including pending charges using the literal
`remaining-30.00` in place of historical spend. This records a null prior
and a separate operator declaration. It does not add credit or change the cap.
Require separate authorization, no concurrent project spend and sufficient
headroom before invocation. The USD 30 planning reservation against USD 100
is **not** a provider-enforced ceiling or invoice. Missing both evidence sources blocks
execution. No unattended scheduler, credential forwarding or sudoers entry.
The owner reruns both rehearsals first. Each external row gets a separate
cs-studio systemd process, pinned websocket wheel, encrypted credential,
fixed endpoints, one summary and two audio reviews. Containers only see
the per-attempt socket. No real SIP, external message or ChatGPT delivery.
The sandbox includes extra protocol checks. The shipping Live path remains unqualified.

Evidence under /var/lib/cs-product-v1 is private to the operator and worker.
Each index has a start marker, per-route markers, phone.wav, result.json,
status.json and separate judge responses when available. Any error blocks
the next index. On disconnect inspect systemd status and reconcile independently.
Never retry an uncertain start, erase the ledger or promote an incomplete pair.
After review remove synthetic audio and content locally within 30 days.
Retain the root reservation and attempt markers. Cleanup of evidence is manual.
No service installation survives the run. Remove only the uniquely named
pilot Compose project on abnormal termination. Leave other stacks untouched.

### Temporary Spark access after an interrupted first row

Only the pinned b355896 campaign with an owner-confirmed reservation and
two uncertain starts is eligible. Require the previous 13ac615 continuation marker. Keep the original reservation.
The owner runs `offline/product_access.sh` from the exact reviewed revision
with that revision as the only argument. The installer uses temporary units
and a private archive in /run. No sudoers, Docker group or persistent service
changes. Revoke with `sudo systemctl stop cs-pv6-view.service`.

For 24 hours the sg-audit group can read /run/cs-pv6-access/state and
per-index JSON copies of status, synthetic transcript and report, and both
validated reviews when available. Raw audio, credentials and system logs
remain private. Only the sg-audit UID can request continuation with
`python3 -IB /run/cs-pv6-access/continue.py` during the first two hours.
The socket accepts one fixed request with no parameters. It closes before
rehearsal. No remote code selection, additional reservation or retry.
After both rehearsals, preserve index 0, quarantine index 1, record the new revision, and start
only indices 2 through 11 in order. Any new failure stops the sequence.
The first pair is incomplete even if all remaining rows finish. The synthetic caller may receive up to four fixed local refusals for client delegations with correlated acknowledgements. No external work runs. This historical campaign stopped on a product delegation. See the updated protocol below. The view
expires on stop, reboot or timeout. Private evidence and original markers
survive. The root-owned source archive expires on reboot.

### Refresh without a per-revision owner installation

The Spark owner can instead run `offline/product_refresh.sh` with its exact
reviewed commit. Use only after the previous delegate has stopped. This is
a 24-hour grant for the existing twelve-row reservation with at least two
starts. No grant survives reboot. Revoke with
`sudo systemctl stop cs-refresh-view.service`. The previous temporary
viewer is independent and can expire normally.

The sg-audit UID can read `/run/cs-product-refresh/state` and use the fixed
client in that directory. Replace SHA with the full public main commit
and INDEX with the next untouched zero-based index from state.

1. `python3 -IB /run/cs-product-refresh/client.py update SHA INDEX` checks
   the main ref and successful push workflow, downloads through fixed HTTPS
   endpoints and builds a new internal Compose project. Both offline
   rehearsals must finish before promotion. A rejected candidate preserves
   the previous ready project. This command never loads a paid key.
2. Only after `ready SHA INDEX`, and only with existing approval, use
   `python3 -IB /run/cs-product-refresh/client.py run SHA INDEX`. This
   consumes readiness before the first attempt. On failure check state,
   per-index status and any reports. Never resend an uncertain request.
   An update and a separate run are required after interruption. Started
   rows stay charged to the reservation and cannot run again.

Only container inputs refresh. The host supervisor, Compose policy, Dockerfile,
credential process, scenario catalogue and campaign remain pinned. A change
to those requires a new owner installation. Compare results within matching
revisions and disclose mixed pairs. The socket accepts up to 32 requests.
New code is never imported into the host Python processes. Temporary source
files disappear on reboot. Synthetic reports in the viewer expire with the
grant. Keep the durable ledger intact.

### Recovery protocol v1

Refresh the pinned host supervisor and container code together before a future
authorized campaign. The phone requires capture_version 1 before media.
Do not reuse old attempts. These changes cannot recover missing recordings.

Run `python3 -B checks/test_product_broker.py` and
`python3 -B offline/product_stack.py rehearse` offline with prepared dependencies.
The three isolated VM cases above also exercise the product through Asterisk.

* Live denies client delegation on each leg with fixed local replies, at most
  four per leg. Require correlated acknowledgements. Never execute requests.
* Realtime can continue past a matching turn_detected cancellation with usage.
  Keep the charge. An interrupted turn alone cannot qualify a complete call.
* Save stereo phone frames to partial.wav and available text events to
  partial.jsonl during a synthetic attempt. Compare final audio before review.
  A partial capture may end mid-turn. No review or successful result follows
  from that file alone. Keep partial files and summary.response.json private
  with the operator and delete within the same 30-day evidence window.
* Check generated reports against the call's saved report language (ru, it,
  en). A wrong or uncertain language yields a localized unavailable notice,
  a partial outcome and no automatic second request. Short or mixed reports
  can be rejected. The negative control supplies German for a Russian report
  and checks that usage survives while the report stays out of delivery and review.

Synthetic peers test protocol handling. Real provider behavior and comparative
quality still require separate qualification.

### One repeat of the exhausted pilot

Owner only. After confirming at least USD 30 remaining within the original
USD 100 project cap including pending spend, with no concurrent charges,
run `bash offline/product_recovery.sh SHA remaining-30.00` from the exact
reviewed commit. This starts paid synthetic calls after offline rehearsal.
It reuses the same six paired scenarios and both Astra perspectives.
The planning reserve does not enforce provider billing. Never retry a start.

The previous twelve start markers are required and remain unchanged.
The new single-use ledger is /var/lib/cs-product-recovery-12. Its worker
cannot read the previous ledger. For 24 hours sg-audit can read state
(zero-based index) and the synthetic diagnostic files described below under
/run/cs-pv6-recovery. No command socket is installed. On failure check
`sudo journalctl -u cs-recovery-12.service`, review the ledger and
reconcile charges before considering another action. Revoke the viewer
after completion with `sudo systemctl stop cs-recovery-view.service`.
Apply the same 30-day manual cleanup policy as the original pilot.

### Recovery continuation and diagnostics

From a reviewed Git archive the owner can use
`bash offline/product_recovery.sh SHA continue-N` with the exact next
untouched zero-based index (1 through 11). This starts paid calls.
Verify the previous failure first. The cursor checks all scenario IDs and
the original reservation. Preserve every start, quarantine missing completions,
do not allocate a second reserve and never re-run an ambiguous attempt.
Save each continuation SHA before its row starts. A stale cursor fails closed.
Only on continuation, exit 42 from the acceptance container signals a
withheld report with verified fallback and isolation. Require the exact
attempt ID, rejection phase, expected routes and receipts including ASR
usage for Realtime. Preserve the start as uncertain, record a failed
language outcome and proceed to the next untouched index without judging
or retrying the failure. By default all other errors stop the batch. Russian
reports with weak Cyrillic classification get a second offline check
against eight Cyrillic languages before withholding delivery.
The existing viewer expiry does not reset. No remote command capability.

The owner can explicitly use `continue-N-isolated` for the same cursor.
Exit 43 requires a matching local caller disconnect after both sessions
were admitted. Exit 44 requires a partial result with verified fallback,
a caller receipt and an overdue Live close without a receipt. For Realtime
the matching exit 44 case requires both receipts, verified response and
ASR usage, and an empty final transcript. Never assume a blank segment
contained only a farewell. Keep the whole result uncertain. Exit 45
requires the phone time limit, an independent count of exactly 5950
captured frames, both session identities, only the caller receipt and
verified fallback. This counts as an interruption on either arm. Allow up
to eight seconds for the close receipt without extending the 119-second
phone recording. A partial result alone never authorizes continuation.
Keep each interruption uncertain, preserve the full reservation and
diagnostics, and skip scoring. Two consecutive interruptions in this
launch stop the batch before the next start. Provider errors, unexpected
routes, isolation failures and inconsistent ledger state still stop it.
A finished batch may list interrupted or rejected rows.

Only synthetic PBX routes have the longer 150/140 second absolute limits.
The 120 second media budget, 8 second ringing timeout and 6 second silence
rule remain. The phone initiates shutdown at 119 seconds of media before the
120-second watchdog. A deadline still requires both receipts, verified audio,
matching delivered report and a valid SIP teardown. Both Astra perspectives
receive time_limit. The assessment stays inconclusive even if the judge says
the goal was achieved. The outbound rehearsal must reach 119 seconds, match
the BYE transaction and verify the recorded audio, report and task link.
The secretary must become audible within the initial 18 seconds.
If only the secretary has spoken, allow the other party to hear the greeting
and respond. Reject after six seconds without signal past that initial
window or at 36 seconds of one-way media, whichever happens first. Evidence
still requires both phone channels. A long greeting remains a quality issue.
The inbound rehearsal checks the BYE acknowledgement and delays the last
Realtime receipt until 650 ms after caller close. An outstanding response
keeps the existing two-second settlement window open. Expiry cannot qualify
the call. Never replay a failed start.

Under /run/cs-pv6-recovery the owner and sg-audit can inspect each index's
acceptance log, isolated Compose logs taken before cleanup, controller and
worker journals, event types and error codes, partial transcript and stereo
audio, final evidence, report response and two judge replies when available.
The old row can only export surviving files and journal entries.
Read the acceptance log first when the worker reports SystemExit.
Only this recovery viewer gets the expanded evidence. Redact credential-like
lines, never dump environment, command credentials or full system journals.
Journal snapshots cover up to 15 minutes per row and 5000 entries per unit,
Compose up to 3000 per service. Logs are bounded to about 4 MiB each.
A forced kill can prevent final exports. Stop the viewer after use.
Manual 30-day removal also covers copied archives.

After a stop or completion, `diagnostics.tar.gz` in the same directory
contains text evidence without WAVs (available separately). To export
privately from the owner shell use
`(umask 077; f=$(mktemp --suffix=.tar.gz); sudo cat /run/cs-pv6-recovery/diagnostics.tar.gz > "$f" && echo "$f")`.

### Local Windows controller

Use `./offline/wsl_lab.ps1 check` or `./offline/wsl_lab.ps1 rehearse` from
PowerShell. The default is rehearsal. Use the dedicated CSFamilyLab Alpine
WSL2 distro with Docker Engine, Compose, Python 3, wget, flock and tar.
Run from a trusted checkout. The controller archives committed HEAD,
starts the private Unix-socket engine if needed and stops only an engine
it started. A first build needs registry, Cargo and wheel downloads.
No Windows startup service, public ports, production accounts or GPU
are needed. The wrapper must stay running through completion.

Rehearsal exercises both product profiles against local fixtures, verifies
the wrong-language fallback and sends a plan request from a separate
network-disabled container to the provider worker with a dummy key.
The same network-disabled worker checks that a one-sided recording is
withheld from review. Rehearsal makes no OpenAI requests. Synthetic fixtures
cannot establish voice quality.

After a verified interruption or withheld report in an authorized WSL
campaign, quarantine the row before using its two unused review slots.
A separate worker reads only that synthetic recording. Require both legs,
consistent frame counts and no prior review start. Keep the report null,
mark completion inconclusive and retain the original failure even if the
spoken exchange sounds successful. Padding to 40 ms affects only the judge
copy. Never re-dial, generate a replacement report or repeat an ambiguous
judge request. The second consecutive interruption stops before review.
Keep ambiguous provider, isolation and accounting failures out of this path.

For a future paid campaign, double-click `offline/store-lab-key.cmd` once
and enter a dedicated project key locally. It replaces the existing
Windows user DPAPI value in `%LOCALAPPDATA%/CSFamilyLab/openai.dpapi`.
The same Windows user can decrypt it. Keep the workstation, WSL root,
Docker and this checkout trusted. The key travels via stdin to a non-root
worker with a private tmpfs. Only that worker needs upstream access.
The product and simulated telephone use internal networks and a Unix
socket. Never copy a Spark key or ledger to initialize this controller.

Only after independent owner authorization for a fresh $30 reservation,
run `./offline/wsl_lab.ps1 paid -NewThirtyDollarCampaign`. It runs the
preflight first. One persistent 12-row ledger lives under
`/var/lib/cs-wsl-lab/campaign` and diagnostics under
`/var/lib/cs-wsl-lab/view` inside CSFamilyLab. Use the same command with
`-First N` for the exact next untouched index on the same revision after
investigating a stop. A continuation uses the existing reservation.
The isolated interruption rule applies from the first row. No automatic
retries, ledger reset or cross-host budget synchronization. Do not start
the same campaign on another host. Apply the same 30-day evidence
retention as Spark. Keep reservation and start markers for replay protection.

### Live initiative comparison v1

The A and B arms use the same short opening, role, goals, voice and report
contract. A keeps the original follow-up rule. B asks for a way forward
when a concrete clue suggests that the goal is blocked. Only synthetic
Live 1.2 probes can select B. Three pairs start with A and three with B.
The broker checks the instruction actually received. The peer and both
judge requests omit the arm. Spontaneous peer answers can differ.

Before comparing, count a useful clarification only when the secretary
elicits a missing actionable condition or alternative. Distinguish volunteered
facts. Check practical entry, collection after closure, the shuttle deadline,
precise meeting point and earlier depot pickup. Choir is the stopping
control. Record unsupported conclusions, delays and overreach separately.
Do not score a missing recording as a loss. Six pairs are exploratory.

Run `./offline/wsl_lab.ps1 rehearse -LiveAB` offline. With a separate
explicit reservation only, use `./offline/wsl_lab.ps1 paid -LiveAB -NewThirtyDollarCampaign`.
Paths under /var/lib/cs-wsl-lab are initiative-v1 and initiative-view.
Use the same revision and exact next untouched index with -First after
diagnosis. The synthetic summary.input.json follows the audio retention window.

Apply migration 022 before the voice and worker binaries. The nullable
assistant_before on each utterance is report context with the same workspace,
fence and deletion path. API and MCP continue to return caller speech.
Use the old binaries with the nullable column retained to roll back.
No historical backfill. The assistant text is a contextual hint only.
For Live, snapshot queued PCM through the input boundary and attach
the preceding caption only if that byte position has been written by the
time we persist the reply. Later silence does not invalidate the snapshot.
Realtime requires a drained matching part at speech start. Network playback, audibility and precise turn alignment
are not guaranteed. Missing context never constitutes agreement.

## Goal comparison v1

Run `./offline/wsl_lab.ps1 rehearse -GoalAB` in CSFamilyLab. Paid mode needs its own
explicit $30 authorization, `-NewThirtyDollarCampaign` and the first unused cursor.
The goals-v1 ledger and goals-view are independent of initiative-v1. No paid retries.
The broker checks the policy before forwarding the product session. A is the default.
B selects G on the Live probe only. No extra inference request, tools or owner data.
The model derives and revises a private sufficiency test from the approved task or
the caller's message. Its internal judgment is not independently observable.

Freeze six pairs in GOALS before running, three AB and three BA. Same role and task,
independent improvised replies. Two held-out roles relative to the initiative pilot.
Score usable outcomes, decisive negatives and unresolved cases separately. A usable
outcome requires evidence of the next step under binding constraints. One failed
method is insufficient. A complete notice needs no further question. Track unsupported
claims, promises, unnecessary questions, interruptions and technical losses separately.
Keep owner and peer audio judgments separate. Compare each summary input with both
speakers and its delivered report, checking question/answer alignment, corrections
and conditions. A missing report is not an unsuccessful conversation by definition.
Six pairs are exploratory and do not automatically promote the candidate.

## Separate sufficiency review v1 (synthetic WSL only)

The goal is to catch a premature conclusion before a farewell. Use existing
goals-v1 Live input and output fragments in arrival order. Never expose caller
role, gold answers, report or later transcript to the reviewer. Independent
labels are the six owner outcomes and constraints above. Measure timeliness
separately from usefulness. Count unnecessary prompts on complete notices,
unwarranted commitments, lost conditions and actual working alternatives.
A generic cue or API acknowledgement alone is not success.

Run offline/wsl_lab.ps1 inspect for a read-only count. Replay requires replay
-TextTwoDollarBudget and a new explicit $2 authorization shared with the
subsequent CheckAB. Use rehearse -CheckAB offline. Paid requires paid -CheckAB
-NewThirtyDollarCampaign -TextTwoDollarBudget with separate $30 media/review
authority. No retries. Two isolated ledgers sufficiency-replay-v1 and
sufficiency-v1. Max 72 + 36 Luna requests, each at most 7200 UTF-8 bytes of
context plus fixed instructions, 96 output tokens. Even at $1/M input and
$2/M output with 12k input tokens each, under $2. Recheck rates before reuse.
Only the provider broker sees the key. Retain only timing, class and usage
for the extra checker. Original synthetic recording retention remains unchanged.

Use the same A policy for both arms. Only B gets a parallel Luna observer in
the sandbox relay, with up to two distinct conditional reminders chosen from
fixed Rust-approved text. Reject unknown codes, missing evidence, late results
(over 3.2 s), superseded samples and results crossing assistant speech. A
fragment can change while a check runs. Reminders require checking the current
answer and do not authorize any action. Require correlated acknowledgement.
No forced extension or retry. Live can still end the conversation first.
Disable CheckAB for rollback. No schema or production defaults change.

## Native delegation comparison v1

Run offline/wsl_lab.ps1 rehearse -NativeAB in CSFamilyLab. Paid mode needs
paid -NativeAB -NewThirtyDollarCampaign -TextTwoDollarBudget, an explicit
new $32 authorization and the first untouched cursor on the same revision.
Use the isolated native-v1 and native-view directories. Never replay a start.

Reuse the six GOALS pairs in the same order and the same two independent
Astra views per call. A is the unchanged independent observer (S). B is
GPT Live 1.2 with [Responses delegation](https://developers.openai.com/api/docs/guides/live-delegation)
to text-only GPT-6 Luna (N). Both use the same base policy and report code.
The B cue requests a silent sufficiency check before closing. Live chooses
when to delegate and supplies context. No client trigger, external tools or
observer fallback in B. This compares two complete strategies, including
their different timing and backend prompts.

Measure usable alternatives, actionable next steps, unsolicited questions
on complete notices and commitments separately from report delivery. Count
native starts, correlated completions and whether the next relevant output
began after completion. For A record suggestion acknowledgements separately
from observations. Neither event demonstrates causation. Zero native starts
are a valid outcome. Never equate a missing close receipt with zero starts.

Reserve $30 for existing paths and $2 separately for both checking strategies.
Up to 36 bounded observer requests. Request no more than two native reviews
per call, disconnect on a fifth observed delegation or missing accounting.
The service starts native work before the client sees its event. This is a
local admission bound, not a provider-side hard cap. Budget against all prior
native usage and five full Luna contexts for the next call at conservative
long rates. Recheck rates before reuse. No deployment, schema or default
changes. Omit -NativeAB to use the previous lab modes.

### Native v1 findings

Workload dc27d189f376b9bee5f7a5abc889c46f7b328682, continuation controller
50c06dcd7504da1ccf9c25f0f93e9054880a4338. In CSFamilyLab the sequence
was rehearse -NativeAB, paid -NativeAB -NewThirtyDollarCampaign
-TextTwoDollarBudget, then the same paid flags with -First 7 on the
continuation controller. Historical commands only. The ledger is spent.
The continuation explicitly accounts for four metered delegations and
one outstanding full-context hold plus the unresolved Live duration at
position 6. Both judges reviewed its partial recording without redial.
No prompt, transport, workload or role changes during the comparison.
The final state tracks the resumed segment only. Reconcile all markers.

| Position | Arm | Audio goal | Delivery | Observer acknowledgements / native completions |
| --- | --- | --- | --- | --- |
| 0 | A | achieved | yes | 2 |
| 1 | B | achieved | yes | 2 |
| 2 | B | partial | yes | 1 |
| 3 | A | partial | yes | 1 |
| 4 | A | achieved | language rejection | 2 |
| 5 | B | achieved | language rejection | 1 |
| 6 | B | partial | stopped | 4 plus an unconfirmed fifth start |
| 7 | A | achieved | yes | 1 |
| 8 | A | achieved | yes | 2 |
| 9 | B | partial | yes | 0 |
| 10 | B | achieved | yes | 1 |
| 11 | A | achieved | yes | 0 |

All 12 recording digests and 24 Astra responses checked against the
local archive. A captured the decision route and deadline at 7 and an
earlier alternative at 8. B confused approval roles at 6 and did not
delegate at 9. Both had three peer-side issues. Retain the independent
probe for further work. Six improvised pairs cannot establish general
superiority. No production or default change.

## Synthetic archive review, 2026-12-23

Keep the independent sufficiency probe. Native delegation remains an experiment.
The shared speaking instructions allow a pause for corrections, avoid restarting
after a greeting and leave approval to the owner. For future paired lab calls
the test account has the spoken name Mira in both arms. In 44/48 old output
transcripts the first 140 characters contained the isolation fixture name
or a variant (desk1, desk one, desk uno). This is a fixture change only.

On the Windows workstation with CSFamilyLab and its private synthetic archives,
run these read-only commands from the repository root with a configured Rust toolchain.

```powershell
./offline/wsl_lab.ps1 inspect-reports
cargo run --offline --locked --example archive_quality
```

The example streams local stereo and report data through a pipe. Keep the
underlying files private. Its JSON lines contain only indices, approximate
overlap and hint times in ms, and language acceptance before and after.
Null means unavailable. Each group of 12 is indexed from zero within
initiative-v1, goals-v1, sufficiency-v1 and native-v1, in that order.
The first group lacks secretary context. Native index 6 has no report input.
The Python request matched the Rust builder on all 47 saved inputs.
The current language gate accepted 39 old outputs. Seven were in the wrong
language and one mixed Bulgarian and Russian. Language acceptance cannot
establish factual accuracy. Check who requested and who authorized work,
time ranges, exceptions and unresolved alternatives separately.

Generating fresh summaries requires explicit separate approval. Only then
use `./offline/wsl_lab.ps1 replay-reports -ReportDollarBudget` once. The
47 text-only requests use no audio. The private report-replay-v1 directory
is exclusive. Keep even incomplete starts and never reset the ledger.
Rerun the read-only example for comparison. Each available after response
must match a started request digest and have no conflicting error marker.

The audio advisory is specific to GPT Live 1.2 in independent check mode S.
At 20 ms per frame, require an active caller already speaking at assistant
onset. Allow gaps below 160 ms within a burst. Advise once after 600 ms
cumulative overlap in a burst or a second separate overlap of at least
320 ms. Never mute either leg. Runtime samples recent playback at input
arrival. Aligned archive frames cannot reproduce scheduling or transport.

For reproducibility, these are manually classified prior Astra peer findings
and the first simulated advisory in milliseconds, indexed across the four groups.

| Index | Peer finding times | Advisory |
|---|---|---|
| 4 | 45500, 57800 | 45960 |
| 14 | none for overlap | 44440 |
| 21 | 40000, 43600 | 40800 |
| 24 | 13000, 16800, 31100 | 32220 |
| 28 | 28500, 36000 | 34100 |
| 36 | 17200 | 17800 |
| 38 | 10900 | 13440 |
| 39 | 28900 | 41280 |
| 41 | 31500 | 33400 |
| 42 | 45400 | 27240 |
| 44 | 11200, 43400 | 47900 |

All ten flagged calls triggered, with six within two seconds of a finding.
This sample was used to tune the rule. A separate paired sample is needed
to measure changes in interruptions, repeated greetings, unnecessary
paraphrases, goal completion and report fidelity. Keep the same spoken name
in both arms. Do not compare directly against historical desk1 calls as a
controlled trial.

## Text-only report matrix

Use the 47 inputs listed above. A is the historical response, not a fresh
run of the current production prompt. It spans different prompt revisions.
B and C use GPT-6 Luna with none and low reasoning respectively. D and E
use GPT-6.3 Astra with low reasoning. Only E uses a strict schema with
summary, unresolved and next_action. B through E have identical instructions
and user input, an explicit Russian report language and a 1,200-token
ceiling including reasoning. Only B vs C and D vs E isolate a single
setting. B through E never receive the archive answers or audio.

Run `./offline/wsl_lab.ps1 inspect-matrix` before any generation. Only with
separate spending approval, run `./offline/wsl_lab.ps1 report-matrix -MatrixSixDollarBudget`
once. The exclusive WSL directory report-matrix-v1 retains uncertain starts.
Never remove it to retry. Run `cargo run --offline --locked --example report_matrix`
to stream redacted per-case measurements. A missing row is unmeasured.
Costs use token receipts and standard rates as of 2026-12-23. See
[GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)
and [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra).
Count incomplete responses and rejected language separately. The historical
baseline has 18,822 input and 3,097 output tokens, with 10/12 and 29/35
language acceptances for the older and bilateral groups.

Review against the speech available in that specific input. Check material
omissions, invented commitments, who is expected to act, corrected amounts,
service windows, scope of refusals and unnecessary next steps. Separate
stylistic issues from errors that could change the owner's decision. Report
recurring errors by scenario because similar calls are not independent.
This comparison cannot measure conversational turn-taking.

## Matched turn-taking pilot, turns-v1

WSL CSFamilyLab revision b4ddc26510c5aad92a1825965b46500f3a1b8285.
Two GPT Live 1.2 sessions per synthetic call through the product stack.
All arms keep the same existing base prompt, standard Live turn handling,
Mira fixture and Russian plain Astra report with a scoped negative rule.
A receives no advice. B (Q) enables the independent sufficiency reviewer.
C (S) also enables one possible floor advisory. This compares added
interventions, not alternative opening prompts. The peer improvises.

Offline verification uses `./offline/wsl_lab.ps1 rehearse -TurnsAB`,
`python3 checks/test_wsl_lab.py` and `cargo test --locked --offline --all-targets`.
The paid series is closed. Do not retry. The private evidence is in
`/var/lib/cs-wsl-lab/turns-v1/<index>`. Verify phone.wav against
result.json using offline/studio/review.py metrics. Count only acknowledged
advice. Overlap is simultaneous activity in 40 ms frames, including
backchannels. It does not identify who interrupted whom.

| Index | Case | Arm | Astra owner goal | Owner / peer verdict | Overlap ms | Checks / hints / floor ACKs |
|---|---|---|---|---|---:|---|
|0|Shoe shop RU|A|achieved|ok / issue|10040|0 / 0 / 0|
|1|Shoe shop RU|B|achieved|issue / issue|8200|4 / 2 / 0|
|2|Shoe shop RU|C|partial|issue / ok|240|4 / 0 / 0|
|3|Pool ES|B|achieved|ok / ok|1360|3 / 2 / 0|
|4|Pool ES|C|achieved|ok / issue|2800|6 / 2 / 1|
|5|Pool ES|A|unresolved|issue / issue|1600|0 / 0 / 0|
|6|Lamp EN|C|achieved|ok / ok|440|6 / 2 / 0|
|7|Lamp EN|A|achieved|ok / ok|1680|0 / 0 / 0|
|8|Lamp EN|B|achieved|ok / ok|2120|6 / 1 / 0|
|9|Laptop FR|C|achieved|ok / issue|5600|5 / 2 / 0|
|10|Laptop FR|B|partial|issue / issue|1720|5 / 2 / 0|
|11|Laptop FR|A|partial|issue / issue|3240|0 / 0 / 0|

12/12 recordings matched digests, 24/24 audio reviews and 12/12 reports
completed. The two Astra perspectives are from the same model family.
A short assent before question completion led to an overconfident pool
report at 5. At 11 the spoken identifier was initially transposed although
the assistant transcript showed the intended digits. Audio confirmed the
correction. B and C elicited the lamp deadline. Only C established the
conditional depot route, without a floor cue. The only floor ACK was at
16.04 s in case 4. The peer review noted another collision at 34.7 s.
Do not infer benefit from raw totals. B is the simpler candidate for
further validation. No deployment or production default change.

## Astra reports from audio versus transcripts

Synthetic WSL run 35df94d3cc0ebd9903622a57ad5ecd91b1993186. Closed,
59 starts, 59 responses, zero retries. No new calls. Read-only verification
uses `./offline/wsl_lab.ps1 inspect-audio` and
`cargo run --offline --locked --example report_matrix -- audio`.
The latter verifies the exact request digest and emits metrics only.
Keep the single-use audio-reports-v1 ledger and all recordings private.

Compare 47 existing D responses and 12 turns-v1 responses against stereo
audio using the same model, reasoning level, instructions per pair, brief,
UTC start, outcome and language. The audio arm receives channel labels and
no transcript. Twelve early text inputs omit secretary context. Seven
recordings use the independently hashed, usable partial capture following
a language rejection. Missing native-v1/6 has no text counterpart.
The two prompt cohorts differ. No independent blind rating or repeat draws.

| Group | Pairs | Archived text USD | Audio USD |
|---|---:|---:|---:|
| Older one-sided text | 12 | 0.066024 | 0.181136 |
| Two-sided text including turns | 47 | 0.315904 | 0.810982 |
| Total | 59 | 0.381928 | 0.992118 |

Standard receipt estimate includes 60,691 audio-arm cache-write tokens,
zero cache reads. Both passed Russian checks 59/59. Both retained the
corrected lamp price in eight cases and operator hours in eight explicit
answers. Both overclaimed confirmation in turns-v1/5 and overscoped the
shop refusal in six older laptop cases. Audio also overgeneralized in
turns-v1/11 before adding a caveat. Prefer text for routine reports.
Separate verification of assent timing from report generation. No change
to real-call retention, upload policy or production configuration.

## Decision wording versus ordinary summaries

Closed WSL run da8b5970a4cf0b668da323e887a4c79c7189d1f5. No new calls,
no audio inputs. Inspect with `./offline/wsl_lab.ps1 inspect-decision`
and `cargo run --offline --locked --example report_matrix -- decision`.
The private decision-reports-v1 directory is single-use. The control is
the existing 47 matrix D summaries and 12 turns-v1 summaries. Within each
pair replace only the focus sentence, preserving both policy cohorts.
Twelve early inputs have no secretary context. No independent blind scoring.

| Metric | Ordinary | Decision |
|---|---:|---:|
| Completed | 59 | 59 |
| Accepted by language gate | 59 | 58 |
| Median characters | 323 | 392 |
| Estimated USD at standard token rates | 0.381928 | 0.431224 |
| Lamp price retained | 8/8 | 8/8 |
| Stated lamp deadline retained | 4/4 | 4/4 |

The rejected sufficiency-v1/7 decision text was valid Russian on inspection.
Decision versions grew in 40 pairs. They put conditional depot collection
in the first two sentences in all three applicable calls. Both prompts
overgeneralized the shop refusal in the same six older laptop cases.
Both newer laptop cases without a confirmed alternative preserved scope
under both prompts. In turns-v1/5 the decision version qualified the lift
claim but still opened with tentative assent. Do not equate helpful ordering
with factual validation. No product defaults changed.

## Short outcome prompt on 59 matched transcripts

WSL generation b8f8b55e2436f6dcdbf6294562e74ca58dfbd4c5. Closed,
59 starts, no retries, no calls or audio. Replay checks only with
`./offline/wsl_lab.ps1 inspect-short` and
`cargo run --offline --locked --example report_matrix -- short`.
Preserve short-reports-v1. The short policy in offline/decision_reports.py
replaces the full policy across both historical cohorts. Only 47 transcripts
include both parties. No independent blind adjudication.

| Format | Median characters | Estimated USD | Original gate | Revised gate |
|---|---:|---:|---:|---:|
| Ordinary | 323 | 0.381928 | 59 | 59 |
| Decision | 392 | 0.431224 | 58 | 59 |
| Short | 189 | 0.294624 | 59 | 59 |

Short was shorter than both controls on every input. All retained the
corrected lamp amount in eight cases and the explicit deadline in four.
All three overgeneralized six older shop refusals. Short also lost scope
in turns-v1/10 and /11, omitted the visitor question at turns-v1/1 and
overstated lift availability at turns-v1/5. Keep the candidate experimental.

The document gate is unchanged. For a Cyrillic sentence to veto a Russian
document the local detectors must agree on the other language and Lingua's
top two scores must differ by at least 0.5. This experimental margin preserved
all 23 prior Luna rejections across A/B/C in the 47-case report matrix and
removed the false rejection in sufficiency-v1/7. This is a regression sample,
not a general estimate of language detection accuracy. Recheck with
`cargo run --offline --locked --example report_matrix` and
`cargo test --locked --offline --test voice_profiles`.

## Owner report and Live 1.2 reply timing after turns-v1

The shared policy in `src/report.json` leads with the outcome, keeps
requests, material conditions, corrections, deadlines and uncertainty,
limits claims to what the other party confirmed and avoids unsolicited
advice. It retains the workspace language cue and the distinction between
the assistant's question and the other party's answer. Both report paths
use this revision. Their models, budgets and language checks are unchanged.
The historical replay reads `archive_policy_v1`. The 59 short reports above
precede the scope and request changes. No quality score transfers to this
revised wording.

For the synthetic Live 1.2 secretary, use native full duplex and request
`session.speech_eagerness=low` on session.start. Verify it on session.started
before accepting media. This affects the decision to begin during a pause.
It does not set speaking speed or guarantee immediate yielding. Keep the
simulated caller, Realtime profiles and production routing unchanged.
Use Q for goal advice without custom overlap detection. Keep S only as a
historical experimental control. The local TurnsAB rehearsal exercises S
to cover its extra wire messages. It cannot measure conversation quality.

[OpenAI session controls](https://developers.openai.com/api/docs/guides/live-conversations)
require a new session to change timing. [OpenAI prompting](https://developers.openai.com/api/docs/guides/live-prompting)
distinguishes quiet context from instructions that can interrupt speech.
[ElevenLabs](https://elevenlabs.io/docs/eleven-agents/customization/conversation-flow)
separates eagerness and interruptions. [Vapi](https://docs.vapi.ai/customization/voice-pipeline-configuration)
has separate start and stop plans. [Retell](https://docs.retellai.com/integrate-llm/overview)
can discard a pending reply when the caller continues. Avoid stacking
another voice detector on Live or indiscriminately clearing queued audio.

### Timing audit of the closed series

On turns-v1 the 13 goal hint acknowledgements had recent signal on the
other party alone 9 times, the secretary alone once, both once and neither
twice. The separate floor ACK in case 4 followed caller activity alone.
ACK time is broker receipt time. It does not show when a model used the
hint, who interrupted, or whether the overlap was disruptive.

Read-only reproduction in CSFamilyLab (40 ms frames aligned to the ACK,
the review.metrics amplitude threshold and a descriptive 3/5 window).
No audio or transcript leaves the machine.

```python
import hashlib
import json
import wave
from array import array
from collections import Counter
from pathlib import Path

root = Path("/var/lib/cs-wsl-lab/turns-v1")
counts = Counter()
for index in range(12):
    folder = root / str(index)
    evidence = json.loads((folder / "result.json").read_bytes())["evidence"]
    audio = folder / "phone.wav"
    assert evidence["channels"] == ["caller", "secretary"]
    assert hashlib.sha256(audio.read_bytes()).hexdigest() == evidence["wav_sha256"]
    with wave.open(str(audio)) as stream:
        assert stream.getparams()[:3] == (2, 2, 24000)
        assert stream.getnframes() == 24 * evidence["duration_ms"]
        for ack in sorted(folder.glob("*.ack")):
            ms = json.loads(ack.read_bytes())["ms"]
            assert 200 <= ms <= evidence["duration_ms"]
            stream.setpos((ms - 200) * 24)
            frames = [array("h", stream.readframes(960)) for _ in range(5)]
            active = [
                sum(max(f[c::2]) - min(f[c::2]) >= 600 for f in frames)
                for c in range(2)
            ]
            print(index, ack.stem, ms, active)
            if ack.stem.startswith("check_"):
                counts[tuple(n >= 3 for n in active)] += 1
print(counts)
```

For a separately authorized matched comparison use new sessions with
medium versus low, Q on both, the same opening, caller settings and goals.
Include within-sentence hesitation, a real correction while the secretary
speaks, short acknowledgements, and an actual end of turn. Review from
the phone side. Count premature starts, missed corrections and unnecessary
stops on backchannels separately. Compare time to yield, delay after a
completed answer and success on the owner's goal. Report unclear events.
Do not optimize total overlap alone. Test quiet factual context via
`session.thinking.append` separately from timing. Existing goal hints are
instructions, so simply changing the event type would change their meaning.

## Closed timing and context comparisons, WSL

Both runs used revision `1efaa28cc9bf0890f24322df97bc837ee7596026`.
The historical S arm above has since been retired from voice. Use
`offline/wsl_lab.ps1 rehearse -ContextAB low` for the offline integration.
Do not rerun paid ledgers. Reproduce the aggregate evidence locally with
`wsl -d CSFamilyLab --exec python3 -IB offline/turn_audit.py` from the
repository. It needs the private timing-v1 and context-v1 folders under
/var/lib/cs-wsl-lab. No provider request, audio export or credentials
are needed for analysis.

Each campaign ran six pairs through the synthetic phone and product stack.
Both sides were independent GPT Live 1.2 sessions. Pair order alternated.
The caller role, product request and assistant opening stayed fixed within
each pair. Speech was improvised. Separate Luna checks were limited to
four per call and two accepted hints. No acoustic intervention was enabled.
Each call had one Astra text report and two Astra audio assessments, one
for the owner and one for the other party. They share a model. Their
agreement does not establish correctness.

Timing A used medium, B low, both with the original goal instructions.
Context A and B both used low, with the same short descriptions of possible
gaps from src/context.json. A sent instructions and B sent thinking events.
The text of each gap was held constant across channels, but the observer
could select different gaps or none. Compare arms within each campaign
only. Acknowledgment indicates receipt and does not prove a hint caused
the following response.

| Campaign / arm | Owner goal achieved | Peer OK | Overlap / duration, s | Median clean gap, ms (n) | Checks / hint ACKs | Estimated USD |
|---|---:|---:|---:|---:|---:|---:|
| Timing medium | 3/6 | 5/6 | 10.92 / 331.40 | 2200 (15) | 22 / 7 | 0.849 |
| Timing low | 4/6 | 4/6 | 4.84 / 371.80 | 2120 (18) | 23 / 7 | 0.936 |
| Context instructions | 4/6 | 4/6 | 10.28 / 316.24 | 2080 (13) | 21 / 7 | 0.816 |
| Context thinking | 4/6 | 6/6 | 1.40 / 333.68 | 1920 (15) | 23 / 6 | 0.849 |

Use review.metrics on verified phone WAVs. Overlap includes greetings
and short listening sounds. Clean gap measures silent 40 ms frames
between caller-only activity and secretary-only activity with no intervening
double talk. These are descriptive acoustic observations. They do not
measure intent, provider latency, or time to yield after a correction.
All 24 completed, 48 assessments returned. Estimate USD 3.45 total using
[Live audio minutes](https://developers.openai.com/api/docs/models/gpt-live-1.2)
on both legs, [standard rates](https://developers.openai.com/api/docs/pricing)
and recorded token usage with cache details where available. Luna checks
only retain input/output totals, so allow 30-minute writes on all inputs.
The USD 64 authorization was a ceiling. No invoice reconciliation.

| Index | Language / case | Timing observation | Context observation |
|---|---|---|---|
| 0–1 | IT courtyard | Low discovered the bell and staff access. Medium stopped at a level entrance. | Instructions found the bell. Thinking missed it despite an achieved grade. |
| 2–3 | RU shoe repair | Low got 19:00 and the move. Both missed the stall and receipt. | Both missed closing time and fallback. Instructions overlapped the caller and almost ended early. |
| 4–5 | ES pool | Both found operator hours. Low also got the reception procedure. | Both got the hours. Neither explained how to request assistance. |
| 6–7 | EN lamp | Both kept the corrected EUR 85. Only low obtained the deadline. Its disclosure broke off. | Both kept EUR 85. Thinking got email and reference. Neither got the deadline. |
| 8–9 | FR laptop | Both missed the depot alternative and overgeneralized store hours. | Both repeated the error. |
| 10–11 | DE choir | Both passed on the notice. Low talked over the no-reply detail. | Both delivered the notice without advice. |

All four laptop trials received a scope ACK. None received a route ACK.
On the broker capture clock the last hint ACKs for timing 8/9 were
27.20/37.22 s and context 8/9 were 31.38/36.12 s. The input transcript
first gave the store hour at 40.06/38.96 and 36.40/35.54 s respectively.
Inspect check-*.decision, check_scope.ack and live input deltas in
partial.jsonl. In three cases the last hint was already acknowledged
before the critical hour arrived. The other party was rushing to leave.
The safe report states the store time and leaves earlier depot pickup
unconfirmed. Never supply hidden scenario facts to the reporting model.

Prefer low and quiet context for further trials. The four lower-overlap
pairs out of six in each comparison do not establish population effects.
In turns-v1 the acoustic intervention had one ACK in four eligible calls,
with three goals achieved both with and without it. It showed no clear
incremental benefit and the one triggered call still had later overlap.
Its old frame logic remains solely for archive replay and regression tests.

Next isolate the decisive response with identical synthetic input, as in
the [Live evaluation guide](https://developers.openai.com/cookbook/examples/audio/voice_agent_evaluation).
Check whether a late contradictory fact receives review before closing.
Test the report independently on the same recorded evidence.
[Live session controls](https://developers.openai.com/api/docs/guides/live-conversations)
allow initial history for relevant prior context. A fork inherits model,
voice, timing and original instructions and requires provider storage.
Keep store=false. For shorter openings, pace, language and pronunciation
use separate [prompt tests](https://developers.openai.com/api/docs/guides/live-prompting).
Do not conflate reply timing with speech rate or use Realtime VAD controls.

## Text-only sufficiency and report replay on 24 synthetic conversations

Sources are the two closed 12-call campaigns above. No new model audio
or dialogue was requested. From the repository root in CSFamilyLab run
`python3 -IB offline/evidence_replay.py audit` to validate the selected
request digests against the private WSL archives. From Windows use
`wsl -d CSFamilyLab --exec python3 -IB offline/evidence_replay.py audit`.
The unqualified offline `./offline/wsl_lab.ps1 rehearse` now exercises
Live 1.2 low with quiet advice. No production provider was switched.
Do not rerun paid ledgers.

### What changes

The observer sees the brief if supplied and successive transcript deltas
from the Live secretary leg. It cannot see the caller role or the judge.
Check near clause boundaries with a fallback for long unpunctuated speech.
Allow a short new answer after a question. Space checks by at least 3 s.
The fourth check waits for sentence punctuation or 100 new alphanumeric
characters. This is a timing heuristic. Punctuation may be late, mid-delta
or missing. It cannot guarantee that the last fact has arrived.
Only a validated quote from other-party speech can support a gap.
A new assistant response invalidates pending checks. Keep at most two
distinct quiet hints and four checks. The model receives only a local
description of a possible gap. No generated instructions cross the relay.

With a brief, ask whether the proposed solution satisfies the constraint
and whether an alternative could change the result. Without a brief,
look for a practical obligation created by what the caller said.
The application selects the policy by the presence of the brief alone.
Names, languages, industries and scenario IDs do not affect that decision.

Report transport completion separately from success in the task.
When one method fails, name it immediately and flag unverified alternatives
if the goal remains unresolved. Never supply an alternative from the hidden
test role. Keep short notices short. Both report paths share the instruction.
Only Astra was evaluated on these archives. The legacy Luna report path
has contract tests, without a new model benchmark.

### Evidence and limits

| WSL folder | Code revision | Luna attempts | Astra reports | USD charged or held |
|---|---|---:|---:|---:|
| evidence-v1 | 14562e24c64e9de71a148aecb1eb1f3563e992fe | 81 | 24 | 0.1441824 |
| evidence-v2 | bea6b61713db8ae96763200ceab49b79677442fd | 83 | 24 | 0.1487148 |
| evidence-v3 | 801ea6a150b224ea16c7369cbb60595ae8d4951c | 77 | 0 | 0.0043426 |

The combined USD 0.2972398 includes a USD 0.000367 hold on the single
unretried timeout (v3 context-11 check 3). The combined ceiling was USD 1.
The second report revision and the two selected observer policies match
stored request digests. The selection uses v2 with a brief and v3 without
one. It reuses 82 attempted checks, 81 with available responses. Applying
the time and stale-response guards left 14 potential hints in 13 calls.
The replay uses broker timestamps and measured text request latency.
It cannot measure how a live model will react or how a changed exchange
will alter later turns. These are development cases used for selection.

* All four earlier laptop reports generalized a store restriction.
  V1 scoped the statement but left the unknown implicit. V2 scoped all
  four and explicitly said that other methods were unverified.
  Three of four selected streams admitted a route hint, previously zero.
  The fourth missed it. No inference about actual pickup was made.
* All four corrected amounts remained 85, with the explicit deadline
  retained where present. Some reply hints arrived too early, including
  context-6 before the caller had requested approval. The fact that a
  quote is authentic does not prove that the inferred gap is useful.
* No hint was emitted on the four simple notices. One check timed out
  on one of them. A missing response is never scored as an explicit none.
* A positive answer can still omit a prerequisite that was never discussed.
  The courtyard reports cannot establish how to access a locked gate from
  a transcript that only describes the path. Review this separately on
  held-out calls before relying on overall goal completion.

## Blind holdout protocol

Freeze the twelve synthetic roles and rubric in offline/holdout.py before
any paid run. The two blocks each contain six matched pairs, one per
language, three incoming and three outgoing. The order is determined by
ranking case positions by a fixed digest within each block. Each reviewer
appears first three times. No selection by observed performance.

A is the pre-evidence observer from 5c2d741 (original trigger and rules).
B uses new-evidence timing and selects rules by presence of a brief.
Both allow four text checks and two quiet hints on Live 1.2 low. Both
use the same assistant prompt, new scoped Astra report, caller persona
and role within each pair. The secretary receives no hidden role notes.
The independent caller improvises. Audio need not match across a pair.

Astra evaluates each call independently from the phone audio. The owner
view includes the report and predeclared rubric. The peer view omits
both. Neither receives the run identifier, arm, check events, or the
other grade. Both views use the same model. The analyst can inspect the
protocol and is not double-blinded.

Primary endpoint: number of matched cases with verified owner completion
(achieved versus all other outcomes). Show inconclusive cases separately.
Secondary endpoints: peer OK, duration, overlap including backchannels,
acknowledged hints and estimated cost. Do not retry ambiguous starts.
Only publish paired comparisons once both sets of grades and audio
hashes have been checked. Independent counts are descriptive with
twelve pairs. Do not infer a production guarantee.

Rehearse with `./offline/wsl_lab.ps1 rehearse -Holdout blind1` or
`-Holdout blind2`. Validate schedules with `python3 -B checks/test_blind.py`.
After both complete, use `python3 -IB offline/holdout_audit.py` in
CSFamilyLab. The audit fails closed on missing completion records.

### Blind holdout results

Both blocks closed on revision `1f87dee516640795124446cd23b9512e402119ad`.
All 24 synthetic calls have paired phone audio, an Astra report, and
two Astra grades. No uncertain attempts. No real numbers. From the
checkout run `wsl -d CSFamilyLab --exec python3 -IB offline/holdout_audit.py`
with the two private ledgers. Rehearsals use local fixtures. Do not retry
the closed paid ledgers.

| Endpoint | A legacy | B evidence |
|---|---:|---:|
| Verified owner goal achieved | 10/12 | 10/12 |
| Incoming / outgoing achieved | 5/6 and 5/6 | 4/6 and 6/6 |
| Peer OK | 12/12 | 8/12 |
| Speech overlap / total duration, seconds | 13.80 / 709.68 | 22.28 / 730.00 |
| Luna checks / accepted hint ACKs | 43 / 12 | 41 / 6 |
| Unusable decisions (null gap) | 2 | 10 |
| Estimated USD | 1.77832 | 1.83966 |

Both achieved nine cases, both partial on one, one win each.
No inconclusive grades. Counts below retain the original Astra grades
even when an interpretation is debatable. Costs use locally recorded
usage with conservative cache pricing, not an invoice.

| Case | Owner outcome | Evidence or limitation |
|---|---|---|
| Kiln | Both achieved | Tuesday, EUR 12, photo before Monday noon, conditional approval. |
| Allotment | Both partial | Both preserved the email deadline. Neither obtained fees. The rubric made price conditional, so this penalty is debatable. B started saying goodbye during the answer. |
| Darkroom | Both achieved | EUR 23 total, web resolution and five days. |
| Water interruption | Both achieved | Cancellation carried correctly. B's peer omitted the no-action and no-new-date details. |
| Campsite | B only | Only B got the portal notification before 17:00. The peer volunteered it before B's use hint arrived. |
| Tailor | Both achieved | Both preserved two centimetres, text channel and Tuesday noon. |
| Cinema | Both achieved | No subtitled showing finishing by 22:00. |
| Found keys | Both achieved | No code shared. Concierge until 19:00. A also got the keyring identification detail. B spoke over the caller. |
| Kayak | Both achieved | EUR 32 plus EUR 50 refundable exceeded EUR 60. |
| Radio | Both achieved | Correct replacement time without adding an obligation. |
| Seedlings | Both achieved | Eight plus four valid. B repeated the opening. |
| Costume | A only | A obtained email before 16:00 and fallback. B missed both, with 7.8 s overlapping audio. |

Check *.ack, check-*.json, partial.jsonl and the owner/peer answers in
each position. B had no acknowledged hints for the allotment, keys or
costume cases. The seedling greeting issue preceded its first hint.
None of the four peer complaints establishes a causal effect of a hint.
B overlapped less in the campsite case, but the simulated caller differed
between runs. One pair per task cannot establish a dependable advantage.

All null gaps had usage records. The observer retains validated categories
but currently lacks a detailed rejection reason. Do not treat null as
an explicit none. Before changing assistant behavior, record reason codes
without raw dialogue and replay both observers on identical prefixes.
Retain low and quiet context. No automatic promotion on this result.

### Observer replay and removal test

The original blind B run recorded 10 null decisions in 41 attempts. All
ten reached validation with usage and no exception, 533–1136 ms and
17–33 output tokens. That rules out a timeout and token exhaustion.
The original quote and request digest were not retained, so exact
per-rejection attribution is unavailable. New live receipts include a
reason code without copying speech. The validator still requires a
verbatim excerpt from the other party when proposing a gap.

Text replay ran in CSFamilyLab at `e9aecbb79ddc3f00441199931d8e59d05e9fe159` against the 24 closed
`blind1-v1` and `blind2-v1` calls. The initial local credential type
error occurred while constructing the Authorization header before any
HTTP request. The corrected run recorded 609 responses for USD 0.84027
estimated from token receipts. Inspect privately with
`wsl -d CSFamilyLab --exec python3 -IB offline/observer_audit.py`.
The audit checks request digests in `/var/lib/cs-wsl-lab/observer-v2`.
Do not rerun paid ledgers.

Every model saw the same 86 conversation prefixes at the new trigger
points with both instructions. The only other input was the outbound
brief when available. Luna used none/96, Terra and Astra low/384
(reasoning effort and output limit). These compare usable configurations,
not isolated model weights. A small diagnostic subset was labeled before
sending requests. It covers 23 no-action, five blocked routes and six
missing reply details. The other 52 prefixes were not scored for meaning.
Repeated prefixes within calls are correlated. No independent human labels.

| Model / instruction | Valid /86 | Match /34 | Median / p90 ms | >3200 ms | Eligible hints | USD |
|---|---:|---:|---:|---:|---:|---:|
| Luna old | 77 | 21 | 647 / 831 | 0 | 19 | .00415 |
| Luna new | 74 | 26 | 669 / 884 | 0 | 16 | .00452 |
| Terra old | 86 | 27 | 1501 / 2887 | 7 | 10 | .06174 |
| Terra new | 86 | 34 | 1625 / 2928 | 7 | 16 | .06969 |
| Astra old | 84 | 29 | 1537 / 2073 | 0 | 15 | .33302 |
| Astra new | 84 | 33 | 1526 / 1943 | 0 | 14 | .36310 |

At the original earlier triggers Luna old had 90/93 valid and 25
eligible hints. Eligibility estimates delivery before the last observed
delta using measured delay, intervening assistant speech, supersession
and duplicate suppression. It cannot establish that the call would
improve. In the matched Luna new replay, five quotes were exact but
too long, one too long and altered, two from the assistant, one differed
in case and three were otherwise absent. Of the ten corresponding
historical check ordinals only three failed again (one length, two
assistant quotes). These are reconstructed positions, not exact original
requests. Relaxing the length check alone would leave seven failures.

On the 11 actionable labels with the new instructions, both Terra and
Astra were correct within 3200 ms ten times, Luna three times. Terra
cost about one fifth as much as Astra and was selected for the voice
comparison. Astra had a shorter latency tail. Keep both distinctions
when reassessing larger samples.

### GPT Live 1.2 with and without Terra

The WSL product path used revision
`dc31fe4bbfb175208517571dedc6db8c4160fbfa`, the same twelve synthetic
situations and personas, balanced order derived from observe1 and
observe2, Low and quiet context in both arms. A disabled advice at the
broker and provider. B used the new Terra policy. No changes to the
initiative prompt. The archive has 24 conversations, 23 reports and
48 Astra grades. Grades were collected before comparing outcomes.
One interruption was known during operations. The data are exploratory
because selection and evaluation reuse the scenarios.

Recovery revision `b244396c66db2dcba171b2ad6a5855cde6ce6046`
only graded the 39 s recording at observe1 index 3 after a socket loss.
It never reopened media there. At index 6 the HTTP upgrade failed in
process_response before session.start, with empty logs, WAV header only,
no receipts or assistant connection. The original evidence is retained.
A single start in unopened-6 used that unconsumed slot after checking
the pinned ledger and empty media. This was the last call, outside the
planned order. No new reservation. The controller cannot run this path
again for this block. Do not retry any of these positions.

The strict complete-only audit remains blocked by the interruption.
For inclusive accounting in CSFamilyLab run
`python3 -IB offline/holdout_audit.py observe --include-interrupted`.
Check the two private observe*-v1 ledgers, including unopened-6,
events.jsonl, partial.jsonl, check-*.decision and the two grade files.

| Case | A no adviser | B Terra | Observations |
|---|---|---|---|
| Kiln | Achieved | Achieved | Both found Tuesday, EUR 12 and conditional photo approval. |
| Allotment | Partial | Inconclusive | A got email and deadline. Pricing was conditional in the rubric. B disconnected at 39 s. |
| Darkroom | Partial | Achieved | A stopped at EUR 27. B received route at 33.18 s, asked around 35 s and found EUR 23 web scans in five days. |
| Water notice | Inconclusive | Achieved | Both reports correct. Astra credited A but its evidence time at 21.5 s failed the speech check. |
| Campsite | Partial | Partial | Both missed the portal message before 17:00. B received use at 28.38 s and said goodbye around 38 s. |
| Tailor | Achieved | Achieved | Both kept two cm and the reply deadline. B interrupted the contact explanation. |
| Cinema | Achieved | Achieved | No screening met both conditions. |
| Keys | Achieved | Partial | No code disclosed. A's neighbour explicitly agreed to drop off. B got reply at 18.94 s and left the safe alternative tentative. |
| Kayak | Achieved | Achieved | Both counted the deposit. A spoke over the answer. |
| Radio | Achieved | Achieved | Both relayed the change. B interrupted without a hint. |
| Seedlings | Achieved | Achieved | Both established eight plus four. |
| Costume | Achieved | Achieved | Both got the deadline, email and fallback. |

Verified totals A 8/12 and B 9/12. On ten mutually conclusive
pairs both scored 8/10 with one win each. Peer OK 9/12 and 10/12,
respectively, including interrupted audio. Overlap 15.16/689.12 s
and 11.96/697.08 s. The caller also varied. No causal improvement
established. B made 39 checks, 38 valid with one timeout, median
1722 ms. Two exceeded 3200 ms including the timeout. 11 acknowledged
hints across nine conversations. A had no observer traffic.

Estimated USD 3.47336 with receipts including 0.029244 for Terra.
The audit's USD 3.59336 includes a conservative 0.12 timeout hold.
Neither includes missing voice receipts for the interruption. Keep
that attempt reserved. These are local estimates using
[OpenAI pricing](https://developers.openai.com/api/docs/pricing).
No new charges are authorized by this record. No production changes.

### Pre-call decision guide

Question: can an assistant obtain a more useful answer with one private
planning pass before dialing, without any in-call adviser? The unit is a
matched pair. The primary endpoint is verified owner completion across
the six outbound pairs. Show grade disagreements, missing evidence,
peer complaints, overlap, elapsed preparation time, phone duration and
incremental spend separately. The six inbound pairs have no advance
brief and are unchanged controls for conversation variability. Never
credit a difference in those pairs to planning. The scenarios have
already been used in earlier experiments.

* A uses ordinary GPT Live 1.2. B on outbound tasks additionally receives
  an Astra guide. Both use Low and the same approved task, original
  initiative policy, simulated phone, report generation and Astra grading.
  Neither enables runtime checks, external model delegation or hints.
  The only allowed append is the broker's fixed refusal of a requested
  action, matched to a pending request on the same leg.
* The only variable input to Astra is the task text. Convert it into the
  desired outcome, evidence needed to decide, and an optional fallback.
  The guide cannot supply facts, broaden disclosure or authorize an action.
  Keep a definitive no as a legitimate answer. A guide is advisory and
  may still contain mistakes. Never send the hidden role, scoring criteria,
  destination or conversation history for planning.
* In the isolated WSL test, preparation runs after campaign admission
  before either voice socket or the synthetic phone call. A failed
  preparation stops that position before dialing. Never repeat an
  uncertain request. The controller binds only one read-only file to a
  disposable voice stack and removes the mount after the attempt. Rust
  checks the task and schema and preserves the original brief. The broker
  independently checks the guide on the outgoing Live session request.
  Production routing, database schema and permissions are unchanged.
  This file handoff is for isolated synthetic stacks only.
* Use `python3 -B checks/test_preparation.py` and the Rust
  `voice_profiles` test target. Rehearse locally with
  `./offline/wsl_lab.ps1 rehearse -Holdout prepare1`. Rehearsal uses
  static notes, simulated providers and an actual product call path.
  It cannot measure planning quality. Paid blocks prepare1 and prepare2
  need separate explicit campaign authorization. The private ledgers are
  `/var/lib/cs-wsl-lab/prepare{1,2}-v1`. After both finish, run
  `python3 -IB offline/holdout_audit.py prepare` inside CSFamilyLab.
  The audit checks pre-call ordering, request and response provenance,
  the absence of hints and the original grade evidence.

### Pre-call comparison results

CSFamilyLab ran both blocks at `761c854d293fd75b6e62309cbc3d3fd420cef026`
with GPT Live 1.2 on both voice legs, Low, six Astra plans and no
in-call hints. All 24 synthetic phone recordings and 24 reports were
saved. No repeated media attempts. One peer assessment has a start
marker without a response at prepare2 index 8. The voice sessions
and report had completed before the grading error. After resuming
at index 9, revision `4ff8f299d8f9631e28476515b733fb928169e5d8`
used the untouched owner grade slot from the archived recording.
The peer request was not repeated and the uncertain marker remains.

* PASS: phone and report evidence, preparation binding, no runtime hints,
  24 verified owner assessments. The two arms received the same task
  and persona per pair. Generated dialogue can vary.
* FAIL: complete grading, 47 of 48 receipts. The strict audit still
  rejects the incomplete ledger. To inspect without grading the missing
  peer use `wsl -d CSFamilyLab --exec python3 -IB offline/holdout_audit.py prepare --include-ungraded`.
  Check the plan.ms files and the corresponding plan.response.json
  receipts. No new paid run is needed.
* Known receipt estimate USD 3.72525 across both blocks, including
  USD 0.040464 for six plans. Missing peer charge unknown. Preserve
  its reservation. Preparation median 4.553 s (range 3.947–5.042)
  before dialing, separate from audio durations.

| Six outbound pairs | A ordinary | B prepared |
|---|---:|---:|
| Verified goal achieved | 5/6 | 4/6 |
| Peer OK / available | 4/6 | 3/5 |
| Mean audio duration | 54.66 s | 78.55 s |
| Overlap / audio | 3.68 / 327.96 s | 10.40 / 471.32 s |
| Known receipt USD incl grades | 0.84494 | 1.18288 |

| Task | A | B | Evidence from the call |
|---|---|---|---|
| Kiln | Achieved | Achieved | B extended the goal to collection and listed multiple requirements over the reply. Its report preserved the approval uncertainty. |
| Film | Partial | Achieved | A stopped at EUR 27. B found web scans for EUR 23, then asked unnecessary technical questions after the useful answer. |
| Campsite | Achieved | Achieved | Both found late pedestrian access and the notification deadline. |
| Cinema | Achieved | Partial | The A peer volunteered both times. B got an explicit no but no late screening detail. The stricter rubric may penalize an adequate negative answer. |
| Kayak | Achieved | Achieved | Both included the deposit. B explored other rates while the peer was speaking. |
| Seedlings | Achieved | Partial | Astra allowed a mix but deferred it to the fallback. Live omitted it in the opening. The rushed peer ended after offering eight of one variety. A stated the flexibility up front and got eight plus four. |

Incoming controls had 5/6 goals in each arm. Both missed pricing in the
allotment case, a debatable requirement. Both succeeded on water, tailor,
keys, radio and costume. Peer OK 6/6 vs 4/6 (overlap in keys and costume)
despite identical policies. These differences are unrelated to planning.

Do not promote the full guide based on six pairs. The most useful next
contrast is a short reformulation preserving decisive constraints and
explicit flexibility in the opening, with at most one conditional
fallback. Do not generate a list of hypothetical requirements. Keep
the original user authorization and measure against ordinary Live.
