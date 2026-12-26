# Outbound questions and chat feedback

Scope extension to the offline family beta. One question, individual approval or a bounded personal delegation, one call to a synthetic answering endpoint. No PSTN, carrier registration, scheduled redial, paid model, public webhook or hosted-chat activation. No money, unrestricted booking, voicemail detection, contact lookup or actions on the called party's behalf.

## Member and chat

1. Save a question under Tasks or use create_task in the [MCP client](MCP.md). Both accept title and a UUID idempotency_key. Retry a lost create response with the same key. The AI may edit or cancel a draft. The member can approve manually or enable [delegated questions](MCP.md) for a trusted client. An active line and enabled assistant are required.
2. For example, ask in a test chat, “Ask +15145550123 when the office opens and tell me here.” Provide a fictional number in international format, plus and 7–15 ASCII digits with a recognized prefix. This checks syntax only. A numbered MCP draft needs an active [task.result subscription](MCP.md) from its creating grant. With delegation, the client can immediately start that exact question in chat. Otherwise review and confirm in Tasks. The website polls the subscription while the draft is open. Changing a destination requires a new draft. The [opening language](LANGUAGE.md) follows the number. Omitting destination keeps the old 700 test path. A stale version, concurrent call or lost race requires refreshing the list. Never treat a network timeout as permission to place a second call.
3. Read the reply on the task. The website and get_task return the same private state, result and call_id. Use get_message with call_id for the retained transcript. Deleting the call removes the reply and transcript, retaining the original question and the removed status. A verified Telegram binding receives the existing notification policy. Full text subscribers see a short task reference and reply or partial report. Other subscribers get a neutral alert. Ambiguous acknowledgements stay unknown without an automatic retry.
4. An authorized client can refresh a task after a signed metadata event. The client must remember which conversation created each ID, recheck consent and treat result text as untrusted. A grant covers the workspace, not a single thread. No callback contains the question or reply. The service cannot force a hosted chat to wake up or post text.

| State | Meaning |
| --- | --- |
| draft / cancelled | Editable before approval / permanently cancelled |
| calling | One attempt authorized, waiting for admission, media or summary |
| completed | Clean closure and nonempty summary. No proof of real-world fulfillment |
| partial | Incomplete media, empty result or summary unavailable. A delayed summary publishes a new version |
| unknown | No admission evidence within ten seconds, or approval invalidated. No resend |
| removed | Answer and call deleted, draft text retained |

## Boundaries and recovery

Migrations 014 through 016 preserve existing drafts and subscriptions. The API commits one approved version and destination. Before submitting to the PBX it requests a signed voice reservation for the assignment, capacity and synthetic cost, then checks the authorization again. A refusal or ambiguous response does not trigger a retry. The gateway writes a one-shot receipt with a number digest and language prefix. Treat these as sensitive. The CLI receives only a generated attempt ID and line selector. AGI consumes the short-lived route from volatile storage. On answer, signed admission rechecks the commitment, deadline and assignment and consumes the waiting slot once. The approved question enters a tool-free session. Missing media can leave a hold for reconciliation.

The [PJSIP channel](https://docs.asterisk.org/Configuration/Channel-Drivers/SIP/Configuring-res_pjsip/Dialing-PJSIP-Channels/) carries the number to a static loopback contact on the assigned test line. The separate carrier channel compiler requires an exact per-line allowlist. It is disconnected from the lab dispatcher and AGI. No public trunk, subscriber validation, premium-rate screening, consent verification, provider billing limit or carrier answer timing is qualified. A ten-second admission deadline may expire before a human answers. Keep live dialing disabled until those controls, call dispositions and hosted reply delivery are independently tested.

Migration 016 starts every grant with delegation off. Migration 017 clears country-only permissions. Save the exact number and question together in Settings → My AI. Even spelling or Unicode differences require fresh manual approval. The PBX route expires within two seconds of starting submission, including lock waits. Select only lab routes in Italy (02, 06), Switzerland (22, 44, 91), France (1–5), Germany (30, 40, 89) or Canada (514 and 416 fictional 555-01xx). Other prefixes are denied for delegation. These synthetic rules cannot establish real costs or telephone ownership. Limits default to 3 attempts and €0.01 per UTC day, adjustable within 1–10 and €0.000001–0.20. No real money is used. Each accepted delegated attempt consumes one count and the larger of the initial quote and recorded budget, even on an uncertain outcome. Manual calls still use the ordinary workspace and shared ceilings. Revocation, deletion of a reply and replacement of a grant cannot replenish the daily delegation allowance. A changed policy, expired grant, missing subscription, UTC day change or changed hold before submission blocks the PBX handoff. Reservations without media expire into reconciliation. A voice session can only ask a question. Booking, purchasing and promises are outside this protocol.

The observer reconciles each workspace separately. It never submits a gateway command. A missing summary becomes partial after two minutes or an unknown job. Summary publication and deletion bump the task version in the same transaction. Suspending a member invalidates unadmitted attempts. Revoking AI access removes subscriptions without cancelling a separately owner-approved call. Restore blocks outstanding attempts. To roll back, isolate the lab, drain media and stop dispatch. Recreate a disposable lab from the prior revision. Never run old clients against new task states or replay old requests. Keep backups isolated. Task text retention, real conversation quality and production consent remain pilot decisions.

## Reproduction

Follow [lab preparation](LAB.md). Run `python3 offline/vm/run.py quick` with the sandbox musl binaries and `cd web && node sql.mjs`. Run `python checks/dial.py` for the offline carrier compiler contract. Compose runs O01–O03 and Q01–Q02 after its independent 100-call journey. Run `python3 offline/vm/run.py mcp` for revocation, retries and grant lifecycle, and `npm run build && npx --no-install playwright test` from web for mobile and desktop.

| ID | Independent check |
| --- | --- |
| O01 | Two sessions race. Exactly one wins, foreign grants, operator, mutation, extra routes and stale confirmation denied |
| O02 | Synthetic peer checks the approved question, disclosure prompt and no tools. The loopback signal yields marker 80, owner desk 1, one scoped transcript and one private report. Task event versions 1 to 3 contain metadata only |
| O03 | Delete the call. Verify version 4, missing transcript and no cached answer |
| O04 | Inject a committed attempt without submission. Expiry and suspension followed by reactivation must not create another slot |
| O05 | Restricted roles see only the approved question. A late summary after partial advances the version |
| Q01 | Two numbered drafts, private references, grant isolation, expiry, unsubscribe, no redirection and key rotation |
| Q02 | Two loopback SIP destinations, French and English openings, distinct signed result feeds, lost acknowledgement, no general-feed duplicate |
| Q03 | VM quick only. Exhaust the budget and verify no PBX receipt or additional slot |
| Q04 | Race two delegated starts. Exactly one new call and one scoped result. Reject disabled, foreign, modified, unsupported, stale and over-limit attempts |
| Q05 | Replace the grant. Delegation resets and previous daily usage remains |
| Q06 | VM quick only. Pause admission, revoke delegation after acceptance, release admission and check the waiting slot closes without a PBX receipt |

A fresh-context review identified the admission timeout race, stale authorization after suspension and delayed summary publication. The observer now shares the admission lock only for pending work, suspension invalidates unanswered approvals, and a database trigger publishes late results. The lab tests use synthetic identities and content only.

## Load-test incident

The first Compose run on f646307 failed on positive inbound marker 75 before O01. The independent caller measured 52 crossings instead of 190. A deliberately denied leg with the same fixture in the isolated VM reproduced 52 crossings from gateway fallback. The original trace lacked admission counters, so the exact reason for the initial rejection remains unproven. The harness previously began the next triple immediately after transmitting BYE without checking for released reservations. It now requires zero active and blocked slots within 500 ms between batches and rejects gateway failures. It still checks the exact same PCM marker, all 100 positives, simultaneous triples and swapped-stream controls, with no excluded or retried failures. A separate denied-leg fixture rejects fallback speech. Future mismatches include timing and sample counts without audio or private content.

[Run 50619017548](https://github.com/AlexBomber12/call-secretary-saas/actions/runs/50619017548) exceeded the 500 ms teardown deadline after at least 21 inbound triples, before numbered tasks. The previous CI run and isolated VM passed. No SIP acknowledgement or final slot counts were recorded on that failure, so its root cause remains open. Positive legs now require a matching SIP 200 for BYE. Measure the same 500 ms from the last BYE transmission in the group, including acknowledgement and health polling. Record maximum ACK and release times, plus poll count, slot counts and query latency on a missed deadline. Voice closes the fenced slot, ends the matching live call, records usage and enqueues the summary in one SQL statement inside the scoped transaction to reduce round trips. Missing live call evidence rolls the transaction back.

## Review regressions and recovery

After [lab preparation](LAB.md), use `python checks/matrix.py --extensions` to list the baseline and supplemental modes. Add `--run --legacy PATH` for execution with the read-only reference. For focused checks run `python checks/run.py quick faults browser mcp` and `python checks/dial.py`.

* R01 checks a missing AudioSocket, expiry without paid media and reuse of that line. A started stream still needs proof of termination.
* R02 replaces an expired, unconfirmed Telegram pairing. A confirmed destination must be revoked explicitly. An already claimed send may arrive after revocation. Never replay an unknown acknowledgement.
* R03 fails the summary adapter. The transcript survives and a verified recipient gets a neutral alert. Review unsettled holds against independent usage evidence before release. Never retry a potentially paid request automatically.
* R04 forces a ledger outage during grant removal. HTTP 503 means the receipt is unconfirmed. Refresh the account to see committed restrictions. Inspect the count and oldest created timestamp in pending_restrictions and the restriction_receipt_pending log. A single API writer retries separately from expiry. Repeated denial receipts are possible.
* R05 denies witness insertion after the file append. Startup must refuse a mismatched prefix. Stop writers and isolate both stores. Preserve copies and compare the last independently verified length and digest with the local prefix. Reconcile all later restrictions and deletions against independent records under operator review in an isolated restore. Keep logins and delivery disabled until verified. Never truncate the ledger or fabricate a witness to resume service.

For an offline upgrade stop admission, drain calls and stop both services before applying 017 then 018. Legacy slots conservatively assume media began. Restart matching binaries and gateway together. Before rollback stop writers, verify a matching independent receipt and an empty pending_restrictions table, disable all delegation and disconnect grants. Use an isolated pre-upgrade backup with the matching binaries and replay restrictions following the restore procedure. Never restore an older grant or run mixed versions. No live pilot step is authorized by these checks.

## One-use reservations

In the simulator, enter the fictional international number and a specific instruction such as “Book one free table for two on Friday at 19:00 only”. Tick the booking option. Saving creates a draft. The owner can run it once using the simulation button. The public pilot still saves drafts only.

For chat, enable the same option on the exact pair under My AI. Set `booking: true` at creation and start. Keep the existing private reference, subscription, generation, version, policy and spend checks. A match needs no additional website action. Starting consumes that permission atomically, even if dispatch later becomes uncertain. A fresh UUID cannot reuse it. Stale settings cannot silently restore it. Each new booking needs new authority. Old grants and tasks stay inquiry-only. Editing a booking through MCP is disabled.

The voice assistant must stay within the brief and seek verbal confirmation. Changed terms, unknown constraints, payment, deposits, penalties, changes and cancellations cannot be accepted. Speech and model interpretation remain probabilistic. A verbal report is no external booking receipt. Require a separate live quality review before enabling carrier traffic.

`completed` describes the reply. `resolution` distinguishes a verbal `confirmed` report, a `proposed` alternative and `unverified`. Confirmation requires an exact played request and last reply, complete transport and a positive model assessment of acceptance and matching terms without financial obligation. Missing or reordered evidence fails closed. Even a goodbye after confirmation may require manual verification. Do not retry on ambiguity.

Needs attention shows partial, unknown and unresolved booking replies in loaded pages. Load older pages with `X-Cursor`. Continue copies editable text only. Recheck uncertain outcomes before authorizing any action. `source_task` links a new owner draft to an unresolved task within its workspace. No automatic call, inherited number, chat subscription or permission.

Apply `028_booking.sql` after 027 before switching the API and voice binaries together. Existing installations require a coordinated upgrade. The earlier web-only replacement is insufficient. Stop dispatch, drain pending work and preserve the database before upgrades. On rollback keep starts disabled and restore a matching pre-upgrade snapshot in isolation. Reconcile all ambiguous attempts and consumed grants before reopening. Never run old dispatch code on new grants.

Run `python3 offline/compose.py test` for Q07–Q08 and the media isolation controls, `cargo test reservation_tests` for evidence rejection, the web Playwright suite for delegation and continuation, and `python3 checks/pilot_runtime.py --site` for the delayed-login case. Only synthetic peers exercise the booking path.
