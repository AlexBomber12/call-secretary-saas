# Call Secretary | Family beta implementation specification

Version 1.1 · 19 December 2026 · Proposed design for implementation, not a deployment report

## 1. Product decision

Deliver a real self-hosted application for 3 invited people in Italy. Each has a separate account, private workspace, assistant, provisioned geographic number (DID), inbox and optional Telegram destination. A fourth signup must never consume somebody else's line. Expanding the inventory to 10 later must require no schema change, code edit or hardcoded family identity. This is a capacity goal, not a verified carrier entitlement.

A successful user can accept an invitation on a phone, sign in, name their assistant, verify forwarding from their own mobile, receive a message, read the summary, change preferences and stop service without terminal access. The administrator prepares inventory and invitations, sees operational health and spend, and cannot read other people's conversations through the application.

Keep the site, registration and admin in scope. Ship a narrow end-to-end flow before expanding screens. No payments, public signup, automatic carrier orders, account sharing, outbound PSTN calls, MCP actions, native mobile apps, general workflow builder or persistent audio in this release. No CRM, address book import or calendar permissions. Never make a real person's name, number, language, chat ID or account a system default.

## 2. Source of truth and migration boundary

Reference repository [AlexBomber12/call-secretary at bdc88c7c](https://github.com/AlexBomber12/call-secretary/tree/bdc88c7ce877efe0338f5172b04ca7ec548becf2). This is a source snapshot, not evidence of the installed version on SERVER. Compare against current main read-only and record drift. Existing working service stays untouched.

| Baseline evidence | Preserve or change |
|---|---|
| src/call_secretary/sip.py | Single startup profile, process-wide busy lock and a short-lived AGI UUID-to-caller map. Move ownership to per-call admission. Missing caller must not imply missing owner. |
| src/call_secretary/runtime.py | Shared runtime.lock and recover_calls on call entry. Replace with scoped leases and fenced recovery. Removing the async lock alone is unsafe. |
| src/call_secretary/routing.py | Single vodafone-sip ingress. Preserve refusal of ambiguities. Use verified Ehiweb endpoint identity first. |
| src/call_secretary/sip_audio.py | Capture synthetic protocol fixtures for frame parsing, pacing, resampling, interruptions and hangup. |
| src/call_secretary/storage.py, telegram.py and docs/telegram-setup.md | Preserve durable jobs, delivery snapshots, revocation markers, retry delays and blocked states. Remove implicit fallback to a global owner. |
| README.md and docs/progress.md | A working dedicated line is not evidence for multiple Ehiweb accounts, parallel forwarding or cost. |

Work only in the private AlexBomber12/call-secretary-saas repository, base main. Verify the target before remote writes. Keep the reference repository read-only. Do not copy production SQLite, secrets, recordings, transcripts or bindings. Start with empty history. History import would need a separate approved mapping and rollback plan. The old Python service is a behavioral reference and rollback option. Do not create a second production registration or a dual-write bridge.

## 3. Architecture and boundaries

Rust stable with pinned toolchain and lockfiles, Tokio, Axum, SQLx, PostgreSQL. One Cargo workspace with shared domain contracts and 2 independently restartable binaries. SvelteKit with TypeScript, mobile-first UI, same-origin API. Prefer a static frontend build served by a thin web container with reverse proxy. Keep secrets and authorization exclusively server-side. Compose services are web, api, voice, postgres and asterisk. Workers initially run inside api using durable Postgres jobs. No dependency on an in-memory queue for durability.

| Component | Owns | Failure behaviour |
|---|---|---|
| web | Public landing, authenticated screens, same-origin /api proxy | Restart must not drop calls |
| api | OIDC, sessions, invitations, inventory, private UI endpoints, background summary and Telegram jobs | Existing voice sessions and new verified calls continue while DB and voice are healthy. Pending jobs resume on restart |
| voice | Trusted metadata admission, media, Realtime, usage, finalization | Bound deadlines. No dependency on web or synchronous API callbacks |
| asterisk | Endpoint identification, route validation, local failure playback and hangup | No AI credentials or access to transcripts |
| postgres | Ownership, leases, accounting, history, outbox, audit | Fail closed on new calls if ownership or budget cannot be proven. Never guess a default recipient |

Cloudflare Tunnel exposes HTTPS for the website and API only. Route admin through additional Access policy when configured, independently enforce application roles and protect the origin. No publicly reachable database, AudioSocket, AGI, admin backdoor, AMI or ARI. Carrier SIP/RTP terminates at Asterisk separately. Isolate synthetic Compose networking, volumes, ports, credentials and project name from live services. Use local Unix sockets with explicit permissions or a dedicated private media network and authenticated control channel. Check the actual Asterisk bridge topology before choosing transport.

## 4. Identity, permissions and privacy

- Use Google OIDC authorization code flow with PKCE, state and nonce via maintained libraries. Validate signature, issuer, audience, expiry and verified email. Use the validated issuer and subject as identity. The callback for a new identity creates only a short-lived pending_enrollment session bound to the invitation and browser. It permits claim and logout only. No durable user, workspace or authority until claim commits. Revalidate expiry, address, subject and unused invitation inside claim. Rotate session on success. An interrupted or expired flow must restart authentication. A known subject resumes its existing account without claiming again. Explicitly disabled accounts stay disabled. Match verified email against the invitation once. Never auto-link accounts by email. Allow login for existing accounts without an invite. No password database.
- Bootstrap the first operator through a documented local one-time administrative command bound to an explicit identity. No first-registrant promotion. Operator privilege confers no personal workspace, extra DID or content access. The same account can separately own one of the 3 workspaces.
- Store only hashes of high-entropy invite, link and opaque session tokens. Single use, expiry, replay protection, rotation on login, revocation on suspension and logout. HttpOnly, Secure, SameSite cookies, CSRF protection on mutations, origin checks, bounded rate limits and no open redirects. Strip tokens from logs, referrers and browser history. No third-party analytics on enrollment.
- Separate database owner/migrator and runtime roles. Runtime roles must be non-owner, non-superuser and lack BYPASSRLS. Enable and force RLS on private tables, including writes. Establish verified workspace context inside each transaction with parameterized set_config(..., true). All statements use that same transaction. Missing context denies access. Never derive authority from a request body, DID, caller ID, model output or user-supplied header.
- Narrow global operations to inventory, aggregate spend, status and job identifiers. Workers claim opaque jobs, then load data within scoped transactions. Before workspace resolution, split minimal identity, ingress, capacity and job-routing indices from private content. Use narrowly typed operations for identity resolution, atomic claim, resolve_ingress, admission, claim_next_job and recovery. Each returns only required opaque references, versions or status. Authorize the exact service caller. Recheck assignment and lease versions inside the scoped transaction. Use separate NOLOGIN function owners without BYPASSRLS and explicit operation-specific policies under FORCE RLS wherever required. For SECURITY DEFINER use qualified names, a trusted search_path ending in pg_temp, no arbitrary SQL, revoke PUBLIC execution in the same migration and grant only designated roles. No service may assume function-owner roles. RLS with a transaction variable assumes trusted application code and cannot defend against a compromised runtime setting another workspace. Test with actual app roles. An app admin has no impersonation, transcript export or arbitrary chat reassignment endpoint. Privileged server and database operators remain trusted. RLS does not protect against host compromise.
- Treat caller speech and model output as untrusted. A caller may dial the DID directly. No owner authentication via caller ID. No executable tools, owner secrets, prior conversations or private contacts in the voice prompt. Render message text safely and prevent notification markup injection.
- Introduce the assistant as AI before collecting the message. Explain processing, providers and deletion in the UI. No raw audio at rest, including debug dumps. Offer a decline/hangup path. Default proposal for beta is 30 days for content and 90 days for redacted operational events, configurable before live operation. Delete dependent jobs, drafts and searchable data on purge. Document backup expiry and third-party copies. Validate applicable privacy requirements and provider terms before live use. No automatic assumption of a household exemption.

## 5. Relational contract

Use UUID primary keys and UTC timestamps. Render local dates in the account timezone, initially Europe/Rome. Use integer micro-units and ISO currency for money, durations in milliseconds. Use migrations, foreign keys, CHECK constraints and partial unique indexes. Names below describe responsibilities. Combine tables only if invariants remain enforceable.

| Entity | Minimum fields and enforceable invariants |
|---|---|
| users, sessions, invitations | Unique issuer + subject, verified address, platform role, disabled_at. Token digest, expiry, consumed_at and revocation as appropriate |
| workspaces, assistants | At most one private workspace per owner and one assistant per workspace in beta. Versioned safe settings, language, greeting, voice, enabled state |
| lines, assignments | Unique canonical DID, provider, ingress key, credential reference, state, assignment version, workspace, start/end. At most one open assignment per line and workspace. Preserve Italian leading zero after +39 |
| line_challenges | Assignment ID and version, pending browser session, keyed code digest, expiry, attempts remaining, verified call UUID, consumption time. Only one live challenge per assignment |
| gateway_events | Gateway UUID, ingress reference, routing version if known, timestamps and reason. No caller content. Import idempotently and bind only to unambiguous historical routing |
| calls | Stable call ID, unique gateway UUID, workspace, assignment ID/version, assistant version, nullable caller, start/end, outcome, lease and fencing version. Ownership immutable. One active call per workspace |
| utterances, summaries | Workspace + call composite FK, sequence or provider event ID dedupe, final/partial status, bounded text and retention deadline |
| notification_bindings, jobs, outbox | Verified private destination version, revocation timestamp, immutable call/destination association, unique logical operation, state, lease token, attempts, next attempt, redacted error |
| budget_reservations, usage_events | Scoped reservation, cost cap, unique usage source event per call, model, units, rate version, currency, estimated vs settled |
| audit_events | Actor, action, target opaque ID, time, result. No text, full phone, invite URL, tokens or secrets |

A private child row must never refer to a parent in another workspace, even through a valid foreign UUID. Use composite foreign keys or equivalent database constraints. Keep minimized historical assignment references through cleanup. Only the operator provisions inventory. Store carrier secrets outside the app database and browser.

## 6. Enrollment and line lifecycle

1. Admin adds preconfigured line references, checks registration and issues a time-limited invitation. The site does not write arbitrary PJSIP config.
2. A verified invitee signs in. In one transaction lock the invitation, verify address and expiry, claim one eligible available line with a row lock, create the new account or atomically add the first personal workspace for a separately bootstrapped operator with a valid invitation, workspace and assignment, consume the invitation and audit. Replays return existing state or deny safely. A race for the final line produces one winner. A capacity failure must not consume the invitation or create orphan data.
3. Assigned lines start in verification mode. Show the DID, carrier-specific conditional forwarding instructions and cancellation steps verified against the relevant plan. Never activate forwarding on the user's behalf. Show that forwarding may incur separate charges.
4. Pair a controlled test call with a short-lived random challenge visible only in the signed-in browser, entered by the tester via DTMF. Use Rust voice to consume AudioSocket 0x03 frames on a dedicated neutral verification path. Prove actual frame delivery on the pinned gateway. Use a 6-digit challenge, 5-minute expiry, 3 attempts total, throttled reissue and atomic single consumption. Never log digits, including gateway diagnostics. Bind success to the current assignment version and originating browser session. Neither the voice model nor transcription runs in pending mode. If digits are unavailable or consumed upstream, remain pending, explain the failure and require operator troubleshooting. No silent bypass. Confirm the observed result in the browser. Direct dialing proves access to the DID path only. Require a separate witnessed call to the original mobile with a fresh challenge and explicit user confirmation of forwarding. Only then activate the same assignment version. This is a user-attested check, not independent carrier attestation. Do not infer SIM ownership or forwarding from headers. Before verification accept only a neutral test flow without storing caller speech.
5. Telegram is optional. Bind only through a one-time private bot link followed by explicit confirmation in the authenticated web session. Website history must work without Telegram. Default to a generic alert and authenticated link. Full summaries require explicit opt-in.
6. States are available → assigned_pending → active ↔ suspended → quarantine → retired or manually cleared. Abandoned assignments that exposed a DID also enter quarantine. On disconnect revoke delivery, stop new sessions, guide cancellation and verify previous forwarding is disabled before any manual reuse. Never automatically recycle a previously exposed DID. Preserve old ownership and prevent pending messages reaching the next holder.

## 7. Call lifecycle and reliability

**Resolve before AI.** For the beta, use 3 distinct Ehiweb line registrations only after live approval. Match inbound traffic to the verified endpoint or an explicitly verified trunk and destination combination. A provider IP can be shared by all registrations. An IP match alone cannot select a user. Treat line/Contact round-trip as unproven until L00. In synthetic tests model both presence and stripping of line. Absent a verified discriminator deny service. Capture sanitized examples from the actual provider before enabling routes. Check PJSIP line/contact behavior, Request-URI, To and conflicting identities. Neither From nor Diversion nor a raw To header is sufficient. Reject unknown, disabled, ambiguous or contradictory mappings before opening paid sessions. A withheld caller is valid. No catch-all owner.

**Correlate media.** Generate a fresh UUID at the trusted gateway. Send authenticated metadata containing gateway UUID, verified ingress reference, normalized DID when available, optional caller and timestamp before opening AudioSocket. Await admission. Match the binary UUID once against a bounded single-use pending record with expiry. Reject unknown, duplicate, expired or mismatched streams. Do not expect DID inside AudioSocket. Validate lengths and fragmented reads, independently bound each queue, pace audio, handle cancellation, remove queued speech on interruption and close resources on hangup. Verify codecs and sample rate against pinned versions. Keep conversion tests for the existing 8 kHz to 24 kHz path.

**Admit atomically.** Confirm line, immutable workspace, current assignment and delivery version. Reserve one tenant slot, one global slot and a conservative spend allowance in a short transaction with one lock order across admission, settlement and recovery (global counters, workspace counters, assignment, then call, with stable sorted keys within each category). No locks across network calls. Proposed limits are 1 live session per workspace, 3 overall and 300 seconds per call. Enforce daily workspace and monthly system caps. Require explicit caps and current price inputs for paid mode. If an estimate cannot safely be made, refuse paid mode. Hard duration, idle and upstream timeouts apply. Deduplicate usage events, release reservations once, reconcile interrupted calls conservatively, expose unknown cost instead of reporting zero. Never assume an external bill is guaranteed by a local estimate.

Reserve in integer micro-units rounded up per cost component. Sum conservative bounded input, output, context and transcription units times their versioned rates, plus all allowed summary attempts and any fixed fees. Enforce those unit and retry bounds. Duration alone cannot bound all charges. Hold summary capacity across voice termination. For each period use settled spend plus unresolved holds plus proposed reservation. Charge reservations to the UTC admission period and track later invoices separately. On unknown usage, ambiguous retry or expired lease, convert the unresolved portion to estimated_held. Count it fully until reconciliation. Do not retry an uncertain paid request outside its reserved envelope. Reconciliation requires deduplicated provider evidence or audited operator resolution. Alert on stale holds. Never auto-release unknown usage on timeout.

**Run and recover.** Persist accepted call and settings version before media. Store completed utterances incrementally. Lease each active call and heartbeat independently. Initial beta parameters are a 15 s database lease, 3 s renewal interval and 5 s safety margin. Base local monotonic cutoff on the start of the last successful renewal request, not response arrival. Ignore late replies and reject stale fencing tokens. On missed cutoff cancel upstream and media, prevent resume without fresh admission, then reconcile as interrupted. Enforce an independent gateway deadline. A frozen process cannot run a timer. If upstream closure is uncertain, persist a blocked slot until confirmed shutdown or a provable hard provider expiry. Lease expiry alone never authorizes overlapping paid sessions. Recover only expired leases by compare-and-swap. A stale worker cannot finalize a replacement session or release its slots. Persist terminal state and scheduled summary together. A lost session becomes interrupted or partial, never fabricate a complete transcript. On teardown cancel only that call's tasks and clean pending metadata. Drain before voluntary restart.

**Fail audibly.** Include a neutral local Asterisk message independent of the model. On a healthy gateway cap all pre-bridge control waits at 1.5 s total from answer. Measure the first audible local response within 3 s of answer at the caller leg, including a stalled dependency. Prove this with a blackholed connection on the selected gateway. Keep a bounded, durable gateway-side event spool independent of voice and API for failures before call creation. Import by UUID after recovery, deduplicating against existing calls and preserving any later successful outcome. Never route a delayed failure by today's owner. Uncertain routing history produces an operator-only redacted event. Detect spool overflow or loss and surface incomplete accounting. Verify the pinned Asterisk build's actual channel behavior on mid-stream AudioSocket loss. Do not assume the next dialplan step executes. If hangup prevents playback, record a failed call and alert the correct owner when possible. Mark that case explicitly in acceptance evidence. During DB loss reject new paid calls, emit only a redacted operational failure and never claim guaranteed message recovery.

**Deliver.** Transactionally persist the summary and unique per-destination outbox operation. Claim with bounded leases and retries, honor retry-after and surface blocked deliveries. Recheck original binding and revocation immediately before dispatch. Never resolve a newer recipient for an old call. Cancel undelivered jobs on revocation. Already accepted external messages cannot be recalled reliably. A crash after provider acceptance may duplicate a notification. Keep one canonical website record, use a short opaque reference for duplicates and never claim exactly-once Telegram delivery.

## 8. Web and HTTP contract

Mobile first. Russian default interface, Italian and English via translation catalogs. Keep UI locale, spoken language and summary language independent. Default Italian greeting discloses AI. Preserve names in their original spelling. Show clear empty, error, loading, offline, retry and permission-denied states. No fictional production statistics. Provide keyboard access, visible focus, labels, accessible status announcements and usable layouts at 360 and 1280 px.

| Page | Required outcome |
|---|---|
| Landing and account | Explain what the caller hears, processing, costs, sign-in, invitation requirement and unavailable capacity |
| Setup | Resume after refresh, show progress, configure assistant, verify line, connect or skip Telegram, show how to stop forwarding |
| Inbox and detail | Scoped cursor pagination, search, outcome, localized time, masked caller, summary, optional transcript, partial status, deletion and export |
| Settings | Assistant name, voice allowlist, greeting, bounded preferences, languages, notification consent, sessions, retention and disconnect |
| Admin | Invites, inventory and quarantine, SIP registration freshness, anonymized active count, technical failures, spend and audit. No conversation preview, arbitrary SQL or impersonation |

Publish typed OpenAPI under /api/v1 and verify generated client compatibility in CI. The following routes define minimum behavior. Use secure session cookies and CSRF checks. Return structured errors with stable code and opaque request ID. Use 401 unauthenticated, 403 role denial, 404 for nonexistent or foreign objects, 409 conflict, 422 invalid input, 429 limited and 503 dependency unavailable. Keep secrets and content out of URLs and telemetry.

| Routes relative to /api/v1 | Contract |
|---|---|
| POST /auth/start, GET /auth/callback, POST /logout, GET /me | Preserve invite state server-side through OIDC. Return current setup state and allowed actions |
| POST /enrollment/claim, GET /line, POST /line/challenges, POST /line/confirm, POST /line/disconnect | Idempotent claim from authenticated invite context. Return assigned DID and verified state. Never accept arbitrary workspace or DID |
| GET and PATCH /assistant | Allowlisted settings, optimistic version check, changes apply to future calls |
| GET /calls, GET and DELETE /calls/{id}, POST /export | Scoped records, bounded search and private download. Purge dependent content and invalidate queued work |
| POST /telegram/link, POST /telegram/confirm, DELETE /telegram/link | Private one-time pairing and revocation. Verify inbound provider updates before processing |
| POST /admin/invitations, DELETE /admin/invitations/{id}, GET and POST /admin/lines, POST /admin/lines/{id}/transition | Explicit operator authorization, valid state transition, reason, audit, idempotency key |
| GET /admin/health, GET /admin/usage, GET /admin/audit | Redacted projections only. Public health endpoints reveal no user data or configuration |

## 9. Ordered implementation and proof

Each increment must be runnable, with migrations, automated tests, evidence and rollback notes. Start in an isolated offline environment with synthetic data. Use a test-only identity provider, fake Realtime peer and capturing Telegram adapter with no external egress. Production startup must refuse test trust roots, fake identities and demo secrets. Use real PostgreSQL and a local Asterisk/SIPp profile for integration. A mock HTTP call alone cannot pass telephony acceptance.

| Increment | Deliverable | Required checks |
|---|---|---|
| P0 | Repository boundaries, current baseline diff, decisions, threat model, Compose, migrations, CI, repeatable offline test entry point | T01 |
| P1 | First vertical slice with authentic test OIDC, invite, minimal admin, one test DID, Asterisk, Rust voice, synthetic model, inbox and notification capture | T02, T03, T04, T06 and basic outbox capture |
| P2 | 3 simultaneous isolated calls, tenant controls, budgets, failure recovery and safe reuse | T05 through T12 including full T08 |
| P3 | Complete mobile signup, localization, settings, operator views, retention, real provider adapters with offline contract tests and release runbook | T13 through T17 and full regression |
| P4 | Separately approved real pilot on one line, then 3 | L01 prerequisites, L00, then L02 through L04. Never infer live readiness from P3 |

### Reproducible acceptance matrix

| ID | Exercise and pass condition |
|---|---|
| T01 | Clean checkout builds with pinned dependencies. Run Rust fmt, clippy with warnings denied, tests, SQL checks, frontend type/lint/build and browser tests. Migrate empty DB and known previous fixture. Restore backup into a disposable DB. Record versions and commands. |
| T02 | Reject invalid issuer, audience, signature, nonce, state, expired or replayed invite, wrong verified email, CSRF and self-promotion. Interrupt between callback and claim. A new subject with the same address cannot inherit a workspace. Returning user resumes the original workspace. |
| T03 | Race 2 invitees for the last line, then replay claim. Exactly 1 assignment, no orphan tenant or consumed losing invite. Fourth signup fails safely at capacity. |
| T04 | Complete signup to a synthetic SIP call, then verify the correct private inbox and captured notification. Exercise pending-mode DTMF, lockout, expiry, missing digits, replacement challenge, replay and both confirmations. Before activation prove no model sessions or speech storage. Anonymous caller succeeds on an active line. Unknown ingress, contradictory DID and replayed UUID produce zero model calls. |
| T05 | Run at least 100 valid synthetic calls including 33 parallel triples and 1 sequential call with unique spoken markers. Account for all 100. Verify zero crossovers in media, prompts, transcripts, summaries, UI, outbox and usage. Derive the marker from actual PCM received by the fake peer, independently match it against the initiating SIP fixture and verify the return audio on the caller leg. A controlled swapped-stream negative run must fail the oracle. Exclude it from the 100 positives. Test excess fourth call separately. |
| T06 | Reuse a single SQL pool connection alternating A, B and missing scope after commit, rollback and error. Attempt foreign reads, writes, nested child references, search, export and admin access. Zero unauthorized content. Check effective roles, FORCE RLS, function grants and pre-context admission and job claim. Deny direct unscoped content reads. |
| T07 | While A and B are active, start C, interrupt C and reclaim its expired lease. A and B continue. Replay stale finalization. Partition only voice from PostgreSQL with the fake model connected. Verify closure before lease expiry for a responsive worker. Freeze the worker separately and verify a blocked slot until safe. No duplicate terminal state, costs or slot leaks. |
| T08 | Disable Telegram, restart worker before send and after remote acceptance. Canonical report survives, retries are bounded, any ambiguous duplicate is identifiable. Revoke binding during delayed summarization and verify no rerouting. |
| T09 | Disconnect a workspace with pending work. Reassign only after explicit quarantine clearance. Verify no inherited records, credentials, history or old reports. Old forwarding cannot be ruled out by software alone. |
| T10 | Simulate model timeout, voice death before bridge and mid-call, DB outage and web restart. Also hang admission without a connection reset. Measure fallback from answer, terminal states and actual dialplan behavior. Import the gateway event twice across reassignment and verify no duplication or misdelivery. No silent successful status, default owner or cross-call cancellation. |
| T11 | Race concurrent budget reservations near cap. Exercise idle and duration cutoff, duplicate usage, restart and missing price. Crash after summary acceptance but before acknowledgement at a one-call cap. Verify unresolved spend remains held through restart. No unreserved paid session or double settlement. |
| T12 | Split frames, invalid sizes, late metadata, duplicate UUID, barge-in, caller hangup and slow consumers. Verify pacing, bounded memory, task cleanup and no saved audio. |
| T13 | Exercise 3 locales at both viewport widths. Complete setup after reload, skip Telegram, send a test message, find it and disconnect. Capture redacted screenshots and accessibility findings. |
| T14 | Place unique markers in caller speech. Scan logs, metrics, admin responses and raw encrypted backup for plaintext. Restore an older backup after purge, revoke, disconnect and send. Assert zero ingress or sends, invalidate old tokens, replay deletion ledger, inspect restored tables and jobs for markers, and repeat with incomplete ledger to prove isolation. Verify purge, expiry and authorized reads on a later backup. Never put secrets into CI artifacts. |
| T15 | Verify an empty inventory, disabled account, revoked session, invalid private bot link, unsafe message markup and malicious spoken instructions. No unauthorized action or content exposure. |
| T16 | Demonstrate a documented local rollback using an isolated route. Compare 20 matched synthetic calls against reference behavior where available. Report latency, message completeness and observed gaps without invented baselines. |
| T17 | Launch release builds with each test-only identity, peer, secret or trust override. Reject before opening listeners or external connections. Independently enforce sandbox egress denial, prove blocked outbound attempts using synthetic canaries, and assert no production mounts or credentials. |

### Restore contract

A restore is offline by default. Isolate ingress, workers, user access and all outbound traffic before mounting a restored database. Keep an independently durable restricted ledger of deletion, assignment, revocation and suspension changes newer than a backup. Require durable suppression evidence before acknowledging a privacy change. Reapply these records before serving reads. Invalidate restored sessions, pending enrollment, invitations and challenges. Quarantine restored delivery jobs and line bindings. Never replay a payment or notification blindly. Validate owner mapping, usage holds and delivery status, then require explicit operator clearance. When ledger completeness is uncertain, remain isolated. Use a distinct failure domain and monotonic high-water mark to detect missing history. Expire this ledger only once no restorable snapshot predates the recorded event. Test pre-deletion and post-deletion backups separately. A rollback of binaries does not roll back data.

### Live gates and rollback

- L00. Separately authorized carrier qualification before enabling any multi-user live routing. Run only after L01 prerequisites and without AI. This is a carrier-only diagnostic with no production users. If only one line exists, a single-line L02 may proceed after L01. L00 remains mandatory before L03. Use 2 dedicated available accounts, one registration owner per account. Alternate 20 controlled inbound tests across both DIDs, including forwarding and registration renewal. Confirm unique routing and DTMF transport, retain sanitized shapes only. Require 20 correct matches. Replay indistinguishable inputs from the same IP in the sandbox and require 20 refusals and zero model sessions. Missing lines or ambiguous signaling block live activation only. P0–P3 must remain executable offline.

- L01. On SERVER inventory actual deployed version, routes, ports, network policy, backups and registration freshness read-only. Verify Ehiweb credentials per line, allowed channel count, inbound identity, forwarding costs and account terms. Confirm data handling, provider settings, budget caps and live approval before paid traffic. After explicit approval, smoke-test real OIDC, Tunnel, AI and private Telegram separately with synthetic data before combining them in a PSTN call. Each paid or external action must be in the granted scope.
- L02. Use 1 dedicated test DID. One active registration owner per account. Keep the existing gateway route available for rollback. Test direct and actual mobile forwarding separately, anonymous and visible caller, unanswered/busy/unreachable conditions where supported and a call near registration renewal. Rehearse and time L04 rollback on that first line before expanding. Sanitize all traces.
- L03. Only after initial success, route the other 2 individually. Run 20 controlled calls total including concurrent triples on all 3 lines. Require all expected calls accounted for, correct recipients, no crossovers, functioning notifications and measured costs. Observe a nontechnical user completing setup. Record drop-offs and missing messages as product evidence.
- L04. Stop rollout on any misdelivery, unknown ownership, unauthorized data, unexpected paid sessions or unexplained loss. Suspend affected line, block pending delivery, drain sessions, return that route to its previous verified target or disable new forwarding if no prior target exists. Never send all lines to the old owner's inbox. Target rollback within 5 minutes and demonstrate correct behavior on restored routes. Keep sanitized evidence and reconcile jobs before resuming.

## 10. Decision log and references

The initial defaults above are engineering proposals, not existing configuration. Revisit 3-to-10 growth only after measuring concurrent demand, actual mobile forwarding charges, useful-message rate, abandonment, AI spend per useful message, latency and independent onboarding completion. A simple voicemail comparison is a later product experiment. Rust is a target design choice. No speedup is assumed.

Primary references for implementation verification

- [Asterisk AudioSocket framing](https://docs.asterisk.org/Configuration/Channel-Drivers/AudioSocket/)
- [PJSIP outbound registration and line matching](https://docs.asterisk.org/Latest_API/API_Documentation/Module_Configuration/res_pjsip_outbound_registration/)
- [PostgreSQL role and ownership exceptions](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
- [PostgreSQL function security](https://www.postgresql.org/docs/current/sql-createfunction.html)
- [PostgreSQL transaction-local settings](https://www.postgresql.org/docs/current/sql-set.html)
- [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect)
- [Telegram Bot API](https://core.telegram.org/bots/api)
- [Ehiweb Numero Pro](https://www.ehiweb.it/voip/numero-pro/)
- [Vodafone Italia forwarding](https://www.vodafone.it/privati/area-supporto/servizi-aggiuntivi/servizi-voce-chiamate/come-funziona-trasferimento-chiamata.html)
