# Call Secretary · Product contract 2.1

Decision for the target product, based on [2.0](SPEC-v2.md) at 1dec972. This revision overrides conflicting scope in the v2 design pack. [Lab v1.1](SPEC.md) remains the baseline for implemented behavior. No release, live payment, outbound message, production access, provider registration or public plugin distribution is authorized here.

## Commercial boundary and delivery order

[Implementation plan and ownership](v2/DELIVERY.md) and [billing contract](v2/BILLING.md) supersede earlier proposals for a local retail ledger, payment simulator and multi-processor support. Internal service and the family pilot must work with zero Stripe configuration, requests or customer records at Stripe.

Stripe Billing is the sole processor for the first commercial release. Use Stripe Products and Prices, hosted Checkout, Customer Portal and Dashboard for commercial pricing, payment, renewal, invoices, changes, cancellation and refunds. Start with one fixed recurring offer with included usage. Stop at the allowance with no paid overage. Amount, allowance, market, tax and invoicing decisions remain open.

The service enforces eligibility, service periods, routing, inventory, safety, usage and supplier costs. A signed event triggers reconciliation. Neither a checkout redirect nor payment alone grants a route or clears a restriction. No local card collection, wallet, retail double-entry system or duplicate billing portal. Preserve existing supplier reconciliation and independent recovery records. External Stripe testing and collection each require separate approval.

## Promise and positioning

Answer while I am unavailable, call on my behalf and send me the result in my language. Users can resolve a phone question entirely by text. Preserve the existing human-facing promise and Milano Cinema direction. “Give your AI a phone” explains the integration in plugin listings. The service works for people who prefer or require text, even without an external assistant. No final brand choice.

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
| Voice | Process transiently. No persistent audio by default. Verify supplier retention and deletion behavior before enabling a route |
| Task context | Accept only the minimum destination, goal and typed, permitted disclosures. No personal fields by default. Never preload a profile. Separate encrypted values from the prompt, audit and event bodies. Delete temporary values at terminal state, revocation or authorization expiry, whichever comes first. Redact copies in results and transcripts |
| Private history | Keep one canonical outcome with source, completeness and short summary. Optional transcript under an explicit finite workspace retention policy. Reject missing expiry. Verify purge, export and deletion through backups and indexes. Disconnecting a client does not erase the owner's inbox |
| Audit and cost | Use opaque references, units and operation receipts without conversation content. Set separate approved retention periods before commercial use |

Use one approved route per capability first. No additional LLM for preparation, ranking, reminders or profile extraction. Use bounded chunks for call time, waiting, IVR and model usage. Enforce maximum attempts, aggregate per-client and workspace load and total supplier exposure even for internal offers. If the next grant cannot be safely funded, end paid processing before the limit and report a partial outcome. No silent premium fallback. Meter unanswered attempts, waiting, model use, number rental and provider minimums. Compare cost per useful response including failures. Consider a cheaper hold detector only after measuring missed speech and net savings.

## Scope of the next release

1. Preserve existing inbound forwarding, recovery, accessible text workflows, recurring billing design and indefinite internal coverage. Build one end-to-end task with a shared authorization path, synthetic phone peer, durable result and grant-scoped retrieval. Use the existing [plugin skill](../integrations/chatgpt/skills/secretary-task/SKILL.md) as the first adapter. Test keyboard and screen-reader access, non-audio sign-in and recovery, and a route to get started without forwarding.
2. Keep the existing [acceptance gates](v2/ACCEPTANCE.md), especially V14–V18. Test the same authorization boundary from both clients, conflicting idempotency keys, no authorized return route, a hold past the spend limit, revoked grants and injected disclosure requests. A low-level comparator pass cannot qualify the product.
3. Defer custom packaging for a second host until interoperability testing identifies a difference. Defer self-service number purchasing, automatic temporary number pools, paid bundle storefront, external collections, sponsor UI, WhatsApp and business workflows. Keep [subscription and accounting contracts](v2/BILLING.md) and synthetic renewal tests. No removal of already working features.
4. Distinguish the existing Events Lab experience from the [Call Secretary handoff check](MCP.md). After separate authorization, use two hosted threads with different synthetic tasks, let the original turns end, verify each actual result appears only in its thread, then test revoked scope and retrieval without wake-up. Reuse earlier client evidence. Do not repeat generic discovery as a substitute for this check.

## Review disposition

Claude Code and Gemini Neon (High) independently reviewed the initial 2.1 draft. Both requested a single execution path, disclosure and retention limits, recovery tests and mid-call cost enforcement. Claude emphasized inbound continuity. Gemini proposed deferring forwarding. Preserve existing forwarding and avoid provisioning personal numbers for outbound-only customers. Keep the existing skill and subscription model despite suggestions to defer all packaging or billing. Avoid new client-specific systems and commercial collection until justified. Assume native host calling could substitute for simple outbound tasks. Measure whether a private inbound history linked to a follow-up reduces user effort. No claim about native vendor availability is required.
