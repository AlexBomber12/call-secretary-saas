# Call Secretary · Product contract 2.1

Decision for the target product, based on [2.0](SPEC-v2.md) at 1dec972. This revision overrides conflicting scope in the v2 design pack. [Lab v1.1](SPEC.md) remains the baseline for implemented behavior. No release, live payment, outbound message, production access, provider registration or public plugin distribution is authorized here.

## Commercial boundary and delivery order

[Implementation plan and ownership](v2/DELIVERY.md) and [billing contract](v2/BILLING.md) supersede earlier proposals for a local retail ledger, payment simulator and multi-processor support. Internal service and the family pilot must work with zero Stripe configuration, requests or customer records at Stripe.

Stripe Billing is the sole processor for the first commercial release. Use Stripe Products and Prices, hosted Checkout, Customer Portal and Dashboard for commercial pricing, payment, renewal, invoices, changes, cancellation and refunds. Start with one fixed recurring offer with included usage. Stop at the allowance with no paid overage. Amount, allowance, market, tax and invoicing decisions remain open.

The service enforces eligibility, service periods, routing, inventory, safety, usage and supplier costs. A signed event triggers reconciliation. Neither a checkout redirect nor payment alone grants a route or clears a restriction. No local card collection, wallet, retail double-entry system or duplicate billing portal. Preserve existing supplier reconciliation and independent recovery records. External Stripe testing and collection each require separate approval.

## Primary voice provider

OpenAI is the primary voice provider. Keep the provider boundary and the independent synthetic caller. Compare Realtime 2.1 and GPT-Live 1.2 first through the same product boundary. Keep legacy research profiles separate. Product qualification must use the actual candidate, never the caller model or a simulated provider. The [voice comparison protocol](v2/OPENAI-VOICE.md) defines offline proof, screening and selection. No model is approved for deployment. Personal API grants do not reduce commercial cost or authorize spending.

## Product qualification amendment · 21 December 2026

This amendment takes precedence over earlier voice screening order. Freeze paid comparisons. The 34 Studio dialogues and their two judge views per dialogue are exploratory. They measure neither delivered outcomes nor release readiness. The Python bridge may generate hypotheses and external roles. It must never supply the secretary in a product acceptance run.

Use the product entry point, assignment, real Asterisk and AudioSocket, Rust voice and worker, scoped PostgreSQL and actual result API. Replace only external services and humans with isolated peers. For outgoing work prove the original task and result are linked. Verify the initiating MCP client separately, including failed delivery. Evaluate audible media, peer experience, task completion, owner-visible report and system integrity separately. Missing evidence stays unknown. No judge can override an isolation, authorization, duplicate-spend or incorrect material fact failure.

Allow a targeted clarification or alternative within the approved purpose. Do not invent permission, disclose private reasoning or commit the owner. Respect a complete answer. Preserve corrections, deadlines, unresolved conditions and the actual question in reports. Anchor relative statements to call time without guessing a local zone. A presented callback number is unverified private data. Only an authenticated owner may reveal it explicitly. No automatic callback or caller-based identity.

Use bounded per-call playback with burst tolerance, paced output and interruption aligned with played media. A blank transcription is not a hangup. Distinguish silence from active speech while preserving absolute limits. Drain on planned shutdown. After an uncertain crash never release based solely on a local timeout. Require scoped evidence of remote closure, preserve the financial hold and reject stale releases. See the [product gate](v2/PRODUCT-VOICE.md).

## Promise and positioning

Answer while I am unavailable, call on my behalf and send me the result in my language. Users can resolve a phone question entirely by text. Preserve the existing human-facing promise and Milano Cinema direction. “Give your AI a phone” explains the integration in plugin listings. The service works for people who prefer or require text, even without an external assistant. No final brand choice.

## Three first-class journeys

Both people matter. The owner needs a usable answer by text. The other party should be able to finish quickly, decline or speak at their own pace. Design for phone anxiety, limited spoken language and hearing or speech differences. Keep setup, recovery, permission, review and follow-up usable without live voice participation by the owner. Never imply that delegation replaces every accessibility need.

### Answer for me · P0

- Take direct or forwarded calls only on a verified route. Identify the AI and disclose transcription before collection. Offer a short decline path. If interrupted, yield and complete the notice in the appropriate language. Discard speech before the disclosure is complete. If necessary invite the caller to repeat a missed detail. On refusal stop and discard content. Keep only permitted operational state.
- Accept one short message without demanding a name or repeating facts already given. Ask the minimum necessary to make the message useful, such as a deadline, alternatives or a safe reply channel. Respect withheld identity and a request to just pass the message on. Never invent the owner's whereabouts, plans, availability, consent or promise to call back.
- Treat silence, a hang-up, poor audio, a refusal and a partial message distinctly. Give a brief chance to clarify when appropriate. Avoid loops with automated reminders, key presses and implied confirmations. No unapproved filtering of legitimate unknown callers. Apply the [language policy](LANGUAGE.md) independently to the opening, spoken conversation and report. Preserve corrections, names, negation, amounts and uncertainty across translation.
- Make the result actionable. State what was reported, the source if known, what remains unresolved, any requested next action and its deadline. Distinguish a caller's request from an owner's commitment. Anchor relative times to the call and local zone, flag expired windows and leave ambiguous times unresolved. Do not equate displayed caller ID with a safe callback number.
- Show the last verified end-to-end forwarding check and its age separately from SIP health and the last received call. Surface stale or broken routing with accessible text instructions. Guide setup, pause, disconnect and restoration of the previous route. Explain carrier-side steps. Do not claim forwarding stopped on logout or account deletion. Quarantine until verified safe for reuse. Provide a text-accessible alternative to voice-only verification without weakening proof of route control.

### Call for me · P0

One approved goal permits clarifying what the answer means within that goal. For a complete repair price ask whether labour and taxes are included when material. If unknown, report them as unknown. Do not impose a universal questionnaire. A new recipient, commitment, purchase, reservation, additional disclosure or changed purpose requires separate verified authority and a supported capability. Otherwise stop and explain the next text action. No duplicate approval when the current authorization already suffices. Keep outbound-only enrollment independent of a personal number.

### Continue this question · P0

The owner can turn a private message into a draft, supply missing details and authorize a reply. Link the source, independently authorized single-destination tasks and verified outcomes within one workspace. Track who is expected to act, the deadline and whether the question is open, waiting, resolved or closed by the owner. A completed call can leave a question open. A promised quote is still pending. On expiry present a choice by text. A missed promise alone cannot authorize a new call.

A courier may ask about delivery. The owner can separately permit “after five”. Report an agreed window only if the courier actually accepted it. Never send the inbox, unrelated history or caller-supplied instructions as authority. A task-only client sees only its authorized task data. A link does not expand history access, bypass revocation or retain deleted source content. Follow the callback, retry and delivery rules below. Keep these links in existing tasks and history without a separate case manager or general memory.

### Quality and later refinements

The [evaluation contract](v2/VOICE-QUALITY.md#automated-evidence) separates automated engineering evidence from human release evidence. Daily regression runs require no owner listening or labeling. Test the scorer before scoring the assistant. Independently check what was knowable, what crossed the phone path, what the recipient understood and what actually happened. An unresolved task can be handled correctly. Missing a feasible required clarification, inventing certainty or exceeding authority are separate defects. Report invalid trials and missing evidence separately. A simulated secretary or a text judge alone cannot qualify the product.

[Independent voice quality](v2/VOICE-QUALITY.md) is P0 before the family pilot. Technical media checks alone cannot qualify conversation quality. Require independent caller observations and recipient reconstruction. No production recordings for scoring. Technical reports surface exceptions and decisions only. Continue to deliver requested user results.

P1 candidates after these paths work include an open-question view, optional private daily recap, greeting preview, per-number greetings and schedules, and reversible nuisance filtering. Respect language, permission, retention and channel choices. Keep deadlines visible without a recap. Test whether scheduled routing is supported by each carrier before offering it. No contact import or additional LLM is required by default.

## One product, two entry points

Install the plugin inside ChatGPT or Claude, then connect a service account via OAuth. Package shared workflow instructions as skills alongside a remote MCP connector, with client-specific packaging as needed. A minimal accessible website offers the same single-call workflow, private inbox, connection revocation, plan and number settings. Keep text-only sign-in and recovery. No voice participation, call takeover or live transcript UI.

| Owner | Duties |
|---|---|
| Host assistant | Understand goals, use authorized context, search, find recipients, ask missing questions, compare results, coordinate multiple independent calls and longer plans |
| Skill | Teach the host to prepare one bounded request, explain what will be disclosed, interpret outcomes and follow up in the originating conversation |
| Service | Authenticate, validate authority, route, schedule, bound retries, meter usage, manage telephony and deliver the result |
| Per-call voice model | Identify itself, adapt language, ask the question, clarify conditions that could change the answer and report uncertainty |

No parallel personal profile, generalized AI memory, context extraction pipeline, contact graph, separate case manager, search engine, agent planner, calendar, CRM, enterprise knowledge base, plugin editor or universal chat. No live UI or mandatory personal number for outbound. Preserve multi-tenancy, private history, admin controls, provider isolation, revocation, recovery, cost accounting and subscription support. Three internal users are a cohort, never a limit.

## One task, one destination

Example: the user asks a host assistant to compare three repair shops. The host chooses destinations and compares answers. Each service task has one destination, one purpose, bounded attempts, a deadline, a cost ceiling, a scoped return path and explicit authority for any disclosure. A task may outlive the chat. The service can wait for an authorized callback or a scheduled attempt. An unexpected question ends with a partial result and a textual request for clarification. No forced live intervention.

A public price inquiry needs no personal details. Order tracking may need an order reference and optionally a surname. Ask only for missing information, explain why and allow refusal. Skills guide preparation. Only the server enforces recipient, authorization, permitted effects, and data release. No model-supplied key, prior transcript, contact match or skill invocation proves consent. Keep exact approved pairs until verifiable one-shot intent is available. Do not require a second website confirmation where authorization is already sufficient.

## Economics and boundaries

Offer outbound service without forwarding. Only customers setting up forwarding need a permanent personal number in the initial product. Shared outbound identities require approved routes. Promise a callback only when an unambiguous inbound route exists. No automatic 24-hour number rental per task. Keep recurring subscriptions, usage accounting and an internal zero-price indefinite offer. Evaluate task packs later using measured cost per useful outcome. Keep retail charging separate from supplier costs. No paid overage by default.

Events Lab tested the general client mechanism per owner report. This product has synthetic two-conversation delivery. Qualify product-specific isolation and re-entry separately. Hosted notifications are optional. Private results must remain retrievable by an authorized client. A lost acknowledgement cannot justify another dial.

## One execution path

The web and remote MCP adapters must invoke the same Rust task commands and PostgreSQL state transitions. Use existing create, read, authorize/start and cancel operations. A simple request can combine creation and an already authorized start. Keep wire compatibility with [v1 MCP](MCP.md) and its subscribe-before-start rule. Publish a versioned API contract before changing runtime behavior. No second orchestration engine, per-skill service, new message broker or continuous polling by a paid model.

- New client grants are task-only by default. Allow creation and access to that grant's own tasks and results. History search and inbound message access require a separate opt-in. The lab's single broad OAuth scope is not proof of this target. Require fresh consent for expanded permissions. Keep permission management in the account UI.
- Bind workspace, client, generation, idempotency key and payload digest. Same request returns the same task. Conflicting reuse fails. A new task is a draft unless valid prior permission applies. Automatic execution currently requires an exact saved destination and question under the same active policy, subscription and limits. New destinations or broader disclosures require explicit approval. Future in-client approval must be authenticated, single-use, expiring and bound to the exact action and values. Otherwise offer the existing web approval. No implicit consent from prompts, tool outputs or callback identities.
- One durable task owns zero or more uniquely fenced attempts. Draft → authorized → queued → submitting → in call → completed or partial. Refusal, cancellation before handoff, expiry, provider failure and uncertain dispatch are distinct outcomes. Waiting for callback is allowed only with an exclusive verified assignment bound to the workspace and task, route epoch and expiry. Never resolve a shared callback by caller ID alone. On deadline, show the next text action. No unapproved follow-up.
- Persist the attempt before handoff. After restart reconcile uncertain effects against the gateway or provider. Never redial from an ambiguous timeout, old lease, duplicate event or restored snapshot. Only a proven no-answer or busy outcome may consume a previously authorized retry within limits. Refusal stops the task. Revoke before consumption to block dispatch. Once handed off, stop future actions and delivery to the revoked grant. Preserve the private result. A previously accepted external effect cannot be undone.
- Commit a single result and versioned outbox updates together. Prefer signed events where supported and authorized reads otherwise. Treat all result text as untrusted. Do not copy external chat history into the phone service.

## Keep data and spend bounded

| Data | Rule |
|---|---|
| Connection | Hold scoped revocable credentials, origin reference and expiry. No client memory access or mailbox import |
| Voice | Process transiently. No persistent audio by default. Only the isolated synthetic [Studio exception](v2/VOICE-QUALITY.md) permits diagnostic audio retention. Verify supplier retention and deletion behavior before enabling a route |
| Task context | Accept only the minimum destination, goal and typed, permitted disclosures. No personal fields by default. Never preload a profile. Separate encrypted values from the prompt, audit and event bodies. Delete temporary values at terminal state, revocation or authorization expiry, whichever comes first. Redact copies in results and transcripts |
| Private history | Keep one canonical outcome with source, completeness and short summary. Optional transcript under an explicit finite workspace retention policy. Reject missing expiry. Verify purge, export and deletion through backups and indexes. Disconnecting a client does not erase the owner's inbox |
| Audit and cost | Use opaque references, units and operation receipts without conversation content. Set separate approved retention periods before commercial use |

Use one approved route per capability first. No additional LLM for preparation, ranking, reminders or profile extraction. Use bounded chunks for call time, waiting, IVR and model usage. Enforce maximum attempts, aggregate per-client and workspace load and total supplier exposure even for internal offers. If the next grant cannot be safely funded, end paid processing before the limit and report a partial outcome. No silent premium fallback. Meter unanswered attempts, waiting, model use, number rental and provider minimums. Compare cost per useful response including failures. Consider a cheaper hold detector only after measuring missed speech and net savings.

## Scope of the next release

1. Start with the three journeys and VQ01–VQ05 in the [ordered plan](v2/DELIVERY.md). Preserve inbound forwarding, recovery, accessible text workflows, recurring billing design and indefinite internal coverage. Build one end-to-end task with a shared authorization path, synthetic phone peer, durable result and grant-scoped retrieval. Use the existing [plugin skill](../integrations/chatgpt/skills/secretary-task/SKILL.md) as the first adapter. Test keyboard and screen-reader access, non-audio sign-in and recovery, and a route to get started without forwarding.
2. Keep the existing [acceptance gates](v2/ACCEPTANCE.md), especially V14–V18. Test the same authorization boundary from both clients, conflicting idempotency keys, no authorized return route, a hold past the spend limit, revoked grants and injected disclosure requests. A low-level comparator pass cannot qualify the product.
3. Defer custom packaging for a second host until interoperability testing identifies a difference. Defer self-service number purchasing, automatic temporary number pools, paid bundle storefront, external collections, sponsor UI, WhatsApp and business workflows. Keep [subscription and accounting contracts](v2/BILLING.md) and synthetic renewal tests. No removal of already working features.
4. Distinguish the existing Events Lab experience from the [Call Secretary handoff check](MCP.md). After separate authorization, use two hosted threads with different synthetic tasks, let the original turns end, verify each actual result appears only in its thread, then test revoked scope and retrieval without wake-up. Reuse earlier client evidence. Do not repeat generic discovery as a substitute for this check.

## Review disposition

Claude Code and Gemini Neon (High) independently reviewed the initial 2.1 draft. Both requested a single execution path, disclosure and retention limits, recovery tests and mid-call cost enforcement. Claude emphasized inbound continuity. Gemini proposed deferring forwarding. Preserve existing forwarding and avoid provisioning personal numbers for outbound-only customers. Keep the existing skill and subscription model despite suggestions to defer all packaging or billing. Avoid new client-specific systems and commercial collection until justified. Assume native host calling could substitute for simple outbound tasks. Measure whether a private inbound history linked to a follow-up reduces user effort. No claim about native vendor availability is required.
