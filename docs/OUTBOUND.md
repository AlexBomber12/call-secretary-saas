# Outbound questions and chat feedback

Scope extension to the offline family beta. One question, one explicit owner approval, one call to a synthetic answering endpoint. No PSTN, carrier registration, scheduled redial, paid model, public webhook or hosted-chat activation. No money, booking, voicemail detection, contact lookup or actions on the called party's behalf.

## Member and chat

1. Save a question under Tasks or use create_task in the [MCP client](MCP.md). Both accept title and a UUID idempotency_key. Retry a lost create response with the same key. The AI may edit or cancel a draft. Only the authenticated website member can confirm the current version. An active line and enabled assistant are required.
2. Check the exact question, select Call 700 and confirm. Only the synthetic extension is accepted. Its [opening language](LANGUAGE.md) uses a simulated Geneva destination. A stale version, concurrent call or lost race requires refreshing the list. Never treat a network timeout as permission to place a second call.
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

Migration 014 preserves drafts and denies voice direct task access. A scoped view exposes only current approved questions for a short window. The API commits the attempt before a signed, bounded PBX request. A gateway receipt precedes originate. Only a fixed numeric line selector and generated UUID reach the CLI. The synthetic dialplan calls PJSIP on loopback and returns a 2 kHz tone. Signed AGI admission rechecks current assignment, version, workspace, attempt and deadline before opening AudioSocket. The question stays out of dial strings and is passed in memory to a tool-free session. Ordinary admission, budgets, fencing, summary and delivery apply. The test target can ring before voice admission. This ordering is unsuitable for a carrier. A live design must reserve capacity and cost before dialing, validate destinations and consent, and independently bound provider spend.

The observer reconciles each workspace separately. It never submits a gateway command. A missing summary becomes partial after two minutes or an unknown job. Summary publication and deletion bump the task version in the same transaction. Suspending a member invalidates unadmitted attempts. Revoking AI access removes subscriptions without cancelling a separately owner-approved call. Restore blocks outstanding attempts. To roll back, isolate the lab, drain media and stop dispatch. Recreate a disposable lab from the prior revision. Never run old clients against new task states or replay old requests. Keep backups isolated. Task text retention, real conversation quality and production consent remain pilot decisions.

## Reproduction

Follow [lab preparation](LAB.md). Run `python3 offline/vm/run.py quick` with the sandbox musl binaries and `cd web && node sql.mjs`. Compose runs O01–O03 after its independent 100-call journey. Run `python3 offline/vm/run.py mcp` for revocation, retries and grant lifecycle, and `npm run build && npx --no-install playwright test` from web for mobile and desktop.

| ID | Independent check |
| --- | --- |
| O01 | Two sessions race. Exactly one wins, foreign grants, operator, mutation, extra routes and stale confirmation denied |
| O02 | Synthetic peer checks the approved question, disclosure prompt and no tools. The loopback signal yields marker 80, owner desk 1, one scoped transcript and one private report. Task event versions 1 to 3 contain metadata only |
| O03 | Delete the call. Verify version 4, missing transcript and no cached answer |
| O04 | Inject a committed attempt without submission. Expiry and suspension followed by reactivation must not create another slot |
| O05 | Restricted roles see only the approved question. A late summary after partial advances the version |

A fresh-context review identified the admission timeout race, stale authorization after suspension and delayed summary publication. The observer now shares the admission lock only for pending work, suspension invalidates unanswered approvals, and a database trigger publishes late results. The lab tests use synthetic identities and content only.

## Load-test incident

The first Compose run on f646307 failed on positive inbound marker 75 before O01. The independent caller measured 52 crossings instead of 190. A deliberately denied leg with the same fixture in the isolated VM reproduced 52 crossings from gateway fallback. The original trace lacked admission counters, so the exact reason for the initial rejection remains unproven. The harness previously began the next triple immediately after transmitting BYE without checking for released reservations. It now requires zero active and blocked slots within 500 ms between batches and rejects gateway failures. It still checks the exact same PCM marker, all 100 positives, simultaneous triples and swapped-stream controls, with no excluded or retried failures. A separate denied-leg fixture rejects fallback speech. Future mismatches include timing and sample counts without audio or private content.
