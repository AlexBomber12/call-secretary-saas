# Service architecture

[Product contract](../SPEC-v2.md) · [ER model](DATA.md) · [Acceptance](ACCEPTANCE.md)

Use Rust modules with explicit owners and PostgreSQL transactions. Start on one host. Build the public API, voice workers, asynchronous workers and gateways as independently restartable processes. Keep the SvelteKit site replaceable without draining calls. Split services only when measured scaling or trust boundaries require it.

```mermaid
flowchart LR
  UI[Website and operator UI] --> API[Axum API]
  Chat[MCP client] --> API
  API --> Auth[Membership and grants]
  API --> Catalog[Service orders and coverage]
  API --> Task[Task coordinator]
  Catalog --> DB[(PostgreSQL)]
  Auth --> DB
  Task --> DB
  PSP[Stripe Billing, commercial only] --> Inbox[Verified webhook inbox]
  Inbox --> DB
  DB --> Jobs[Workers and reconciliation]
  Jobs --> PSP
  Jobs --> Dispatch[Outbound admission]
  Dispatch --> PBX[Asterisk pools]
  Carrier[Carrier] --> PBX
  PBX --> Voice[Voice and media admission]
  Voice --> DB
  Voice --> AI[Approved model route]
  Jobs --> Delivery[Telegram or MCP]
  DB --> Verify[Isolated restore check]
  Receipt[Independent receipt store] --> Verify
```

## Domains and consistency

| Module | Exclusive decisions | Interface to others |
|---|---|---|
| Identity | Authenticated principal, membership, session, role, grant revocation | Transaction-scoped principal and authorized workspace |
| Commerce | Service orders, verified Stripe facts, internal coverage | Versioned entitlement projection with valid interval |
| Usage | Normalized units, supplier evidence, retail rating | Reservation, commit, release, correction |
| Telephony | Verified routes, trunk and gateway capacity, assignment epoch | Resolve, admit, renew, end and reconcile |
| AI | Approved provider route, model, voice, language, tool boundary | Per-attempt execution under a finite grant |
| Tasks | Intent, steps, attempts, origin and approved effects | Dispatch one attempt and persist result |
| History | Scoped transcript, summary, outcome, expiry and erasure | Authorized read or opaque change event |
| Delivery | Verified destinations, retry classification, receipts | Transactional outbox and delivery status |

Use one local transaction for state plus outbox or inbox deduplication. Never wait for payment, AI or messaging inside a database transaction. Dispatch uses a durable attempt key and short-lived single-use permit. At the final gateway boundary serialize permit consumption and revocation per affected grant/route. A committed consumption is the irreversible handoff point. If it precedes revocation the call may start. If revocation wins, refuse consumption. Check expiry again before dialing, never guess after a lost response. Persist an uncertain outcome if the gateway crashes between consumption and provider evidence. No claim of distributed exactly-once execution.

## Tenancy and threats

An organization groups customers. A workspace is the private content boundary. A billing account owns contracts. A person may belong to multiple organizations. Membership in an organization or payment of an invoice conveys no workspace permission. Start with one personal organization, workspace and billing account per customer. Sponsoring another space requires an explicit accepted coverage link. Use narrow service roles for platform operations.

| Principal | Allowed | Denied by default |
|---|---|---|
| Workspace owner | Own messages, tasks, preferences, contributor and AI permissions | Other workspaces and platform configuration |
| Workspace delegate | Explicit capabilities within one space | Re-delegation, grant creation, billing or export without permission |
| Finance role | Plan, settlement, aggregate units and invoices for assigned payer | Message text, dialed numbers, private destinations |
| Inventory operator | Trunks, inventory, rotations, quarantine | Content, raw secrets and refund approval |
| Risk or support | Scoped stop, redacted diagnostic timeline | Access expansion, unsupervised impersonation |
| Voice or delivery worker | One scoped attempt under current fence | Selecting a default owner, broad export or payment mutation |

Every private read or write, including jobs, MCP, search and export, derives scope from a server-side membership or verified route. Use transaction-local RLS context, composite foreign keys and restrictive non-owner roles. Reject missing scope. Pin search paths and revoke public execution for any narrowly privileged resolver. Avoid trusting caller-supplied workspace IDs, From headers or a provider IP alone. Expire authorization caches on revision changes. Test pooled connections after errors. Keep operator secrets encrypted and separately rotatable. Restriction commits survive receipt failure. A mismatched suppression prefix blocks startup and requires independent reconciliation. Keep accounting evidence free of call text and separately retain only approved fields.

## Admission algorithm

1. Authenticate ingress and resolve provider, trunk, endpoint and assignment epoch to exactly one active workspace. Store a canonical E.164 DID for telephone routes with separate country/number-class policy. Distinguish shared-trunk routing from unique registered endpoints. Unknown, contradictory or stale ownership fails before AI. Validate outbound source identity against provider capabilities.
2. Check local entitlement, abuse controls, current business policy, route capability and remaining service. Pricing, allowance and safety versions are immutable references. A payment API is never on this path. An unavailable authoritative database denies new paid work. A disconnected website has no effect on authorized sessions.
3. In a bounded transaction lock impacted allowance accounts in stable ID order, then acquire workspace and trunk/gateway permits in stable pool order with atomic conditional updates or row claims. Avoid a system-wide admission lock. Roll back all claims on conflict. Bound contention with deadlines. Enforce shared operator exposure using preallocated pool budgets whose sum cannot exceed the approved envelope. A pool replenishes outside the call path.
4. Reserve inbound headroom. Apply fair scheduling per workspace for queued outbound jobs with explicit expiry. Never promise headroom to more tenants than guaranteed capacity permits. Use local neutral fallback for an excess inbound caller. No queued outbound dialing after grant expiry.
5. Issue a fenced lease with monotonic local cutoff before DB expiry. Bind AudioSocket once to the authenticated call, epoch and permit. Renew bounded chunks before exhaustion. If usage or lease cannot be renewed, terminate the paid stream before the grant ends. A financial reservation never proves media termination.
6. Finalize only under the current fence. Release once on positive termination evidence. If media never began and no external effect is possible release safely. A submitted but ambiguous attempt retains an economic hold. Unverified remote media quarantines only the affected capacity until termination is proven. Reassignment requires drain, late-event quarantine and a new epoch.

## Assistant and task boundary

Select language using user preference, trustworthy regional signals and the speaker's language. Ask when uncertain. Never infer identity from language or caller ID. Keep reporting language independent. Route models by capability, jurisdiction, consent, availability, cost envelope and explicit fallback permission. Persist versioned choice and metering. No silent premium fallback. Disclose AI identity and support caller opt-out. No default audio persistence.

Task state moves from draft through authorized, queued, executing and waiting for decision to completed, partial, cancelled, expired or unknown. One task owns bounded attempts for one destination. The host coordinates multiple tasks. User authorization covers canonical destination, purpose, permitted action, expiry, attempt count, origin, grant version, permitted disclosures and cost envelope. [Version 2.1](../SPEC-v2.1.md) limits service context to telephone work. Do not equate an LLM-generated key with human consent. Retain the current saved pair for automatic execution. A future client with verifiable user interaction may authorize a one-shot intent inside chat without another website visit. Otherwise keep a draft and offer approval. Never let a model elevate its own grant.

At creation, dispatch and each new attempt enforce emergency and suppression policy, self-call denial, no recursive delegation, rate and country controls. Treat all inbound voice, messages, AI results and webhooks as untrusted data. Default to one informational question. Booking, sensitive disclosure, purchasing, unattended retries and irreversible changes require separate policy and evidence. No automatic redial on unknown outcomes.

Save the private result before notifying. Bind each conversation subscription to the authenticated client, workspace, grant generation, task and opaque reference. Signed events carry identifiers and versions only. Deduplicate deliveries, permit repeated authorized reads and surface the latest state on pull. Never redirect a result to another chat or a replacement client. On expiry require renewed authorization. A verified Telegram recipient can still receive one previously claimed delivery after revocation. Lost acceptance remains unknown with no automatic resend.

## Public contracts

Keep OpenAPI v1 and its current tests intact. Publish a distinct versioned OpenAPI document before changing runtime behavior. Proposed v2 resources include workspaces, membership, coverage, service offers, Stripe checkout and portal sessions, coverage, usage, Stripe invoice references, routes, tasks and connected clients. Require caller-bound idempotency keys and canonical payload hashes on economic or dispatch commands, version preconditions on edits, 409 for conflicting reuse and 202 with a status resource for pending work. Return redacted correlation IDs, no secrets. No externally routable provider webhooks until authorized.
