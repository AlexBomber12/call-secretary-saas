# Target logical ER model

[Specification](../SPEC-v2.md) · [Billing](BILLING.md)

These linked views describe the complete proposed domain model for the first commercial slice. Repeated names are the same entities. Technical tables for login challenges, OAuth exchanges, delivery retries, credentials and recovery remain under the [existing migrations](../../migrations/). The diagrams define logical cardinalities. Physical SQL and compatibility views are future deliverables.

## Identity, sponsorship and authority

```mermaid
erDiagram
  PRINCIPAL ||--o{ LOGIN_IDENTITY : authenticates
  PRINCIPAL ||--o{ SESSION : opens
  PRINCIPAL ||--o{ ORG_MEMBER : joins
  ORGANIZATION ||--o{ ORG_MEMBER : admits
  ORGANIZATION ||--o{ INVITATION : issues
  ORGANIZATION ||--o{ WORKSPACE : contains
  PRINCIPAL ||--o{ ACCESS_GRANT : receives
  WORKSPACE ||--|{ ACCESS_GRANT : authorizes
  ORGANIZATION ||--o{ BILLING_ACCOUNT : owns
  PRINCIPAL ||--o{ FINANCE_GRANT : receives
  BILLING_ACCOUNT ||--o{ FINANCE_GRANT : authorizes
  BILLING_ACCOUNT ||--o{ COVERAGE : sponsors
  WORKSPACE ||--o{ COVERAGE : accepts
  COVERAGE ||--o{ ENTITLEMENT : projects
  PRINCIPAL ||--o{ PLATFORM_ROLE : holds
  PRINCIPAL ||--o{ AUDIT_EVENT : performs
  WORKSPACE ||--o{ AI_GRANT : authorizes
  ACCESS_GRANT ||--o{ AI_GRANT : delegates
  AI_CLIENT ||--o{ AI_GRANT : receives
  AI_GRANT ||--o{ ACTION_PERMISSION : limits
```

PRINCIPAL is the stable user ID. Unique LOGIN_IDENTITY(issuer, subject), no automatic merging by email. Require one effective owner per personal space. Grants carry role, scope, revision and expiry. Revocation invalidates stale sessions and downstream grants. COVERAGE records payer, workspace, accepted_by, contract, start, end and version. Disallow overlapping active primary coverage for the same space and service. Payer changes close and reopen coverage prospectively. Never update historical ownership.

## Commercial and usage records

```mermaid
erDiagram
  PLAN ||--|{ OFFER_VERSION : publishes
  OFFER_VERSION ||--|{ PRICE_RULE : rates
  OFFER_VERSION ||--o{ ORDER_REQUEST : quotes
  BILLING_ACCOUNT ||--o{ ORDER_REQUEST : initiates
  ORDER_REQUEST ||--o| INVENTORY_HOLD : claims
  ORDER_REQUEST ||--o| SUBSCRIPTION : starts
  BILLING_ACCOUNT ||--o{ SUBSCRIPTION : owns
  SUBSCRIPTION ||--o{ CONTRACT_PERIOD : renews
  OFFER_VERSION ||--o{ CONTRACT_PERIOD : governs
  SUBSCRIPTION ||--o{ COVERAGE : funds
  CONTRACT_PERIOD ||--o{ ALLOCATION : provides
  COVERAGE ||--o{ ALLOCATION : scopes
  ALLOCATION ||--o{ RESERVATION : encumbers
  ATTEMPT ||--o{ RESERVATION : requests
  RESERVATION ||--o{ RESERVATION_EVENT : changes
  ATTEMPT ||--o{ METER_EVENT : generates
  PROVIDER_ACCOUNT ||--o{ METER_EVENT : reports
  METER_EVENT ||--o{ RATED_ITEM : produces
  PRICE_RULE ||--o{ RATED_ITEM : values
  TARIFF_VERSION ||--o{ SUPPLIER_COST : estimates
  PROVIDER_ACCOUNT ||--o{ SUPPLIER_DOCUMENT : issues
  SUPPLIER_DOCUMENT o|--o{ SUPPLIER_COST : reconciles
  ATTEMPT o|--o{ SUPPLIER_COST : incurs
  ENDPOINT o|--o{ SUPPLIER_COST : rents
  BILLING_ACCOUNT ||--o{ CUSTOMER_INVOICE : owes
  CUSTOMER_INVOICE ||--|{ INVOICE_LINE : includes
  CONTRACT_PERIOD ||--o{ INVOICE_LINE : covers
  INVOICE_LINE o|--o{ RATED_ITEM : aggregates
  CUSTOMER_INVOICE ||--o{ PAYMENT : collects
  PAYMENT ||--o{ REFUND : reverses
  PROVIDER_ACCOUNT ||--o{ WEBHOOK_INBOX : delivers
  WEBHOOK_INBOX o|--o{ ECONOMIC_OPERATION : triggers
  ECONOMIC_OPERATION ||--o{ JOURNAL_TX : posts
  JOURNAL_TX ||--|{ POSTING : balances
  LEDGER_ACCOUNT ||--o{ POSTING : receives
```

Use opaque UUID IDs throughout. Keep provider account and environment in every external key. Unique order by payer and idempotency key with request digest. A sponsored subscription uses an internal order, no checkout and an open coverage interval. Commercial periods use UTC half-open intervals anchored to contract terms. Unlimited allocations carry a kind with no numeric cap. Every reservation event has a unique attempt, grant sequence and event type. A usage event identifies supplier, external event and unit. Corrections link back without overwrites.

Dedupe webhook transport by provider, account and event ID, then economic operation by provider, object, operation and business period or refund ID. Keep payload digest, verified facts and receipt time. Never log payment secrets. Keep posted transactions immutable and require at least two postings with zero signed sum per currency. Link each operation to its source document. Index open reservations and unprocessed events by next action. Rebuild projections from events and compare before switching readers.

## Routes, calls and AI conversations

```mermaid
erDiagram
  PROVIDER_ACCOUNT ||--o{ SECRET_VERSION : rotates
  PROVIDER_ACCOUNT ||--o{ TARIFF_VERSION : publishes
  PROVIDER_ACCOUNT ||--o{ TRUNK : supplies
  PROVIDER_ACCOUNT ||--o{ MODEL_ROUTE : supplies
  PROVIDER_ACCOUNT ||--o{ ENDPOINT : registers
  TRUNK o|--o{ ENDPOINT : serves
  GATEWAY ||--o{ ROUTE : hosts
  ENDPOINT ||--o{ ROUTE : resolves
  ENDPOINT ||--o{ INVENTORY_HOLD : reserves
  ENDPOINT ||--o{ ASSIGNMENT : leases
  WORKSPACE ||--o{ ASSIGNMENT : receives
  WORKSPACE ||--o{ ASSISTANT : configures
  ASSISTANT ||--o{ ASSIGNMENT : answers
  POLICY_VERSION ||--o{ ROUTE : constrains
  POLICY_VERSION ||--o{ ATTEMPT : authorizes
  WORKSPACE ||--o{ CONVERSATION : owns
  AI_GRANT o|--o{ CONVERSATION : binds
  CONVERSATION ||--o{ TASK : originates
  TASK ||--o{ APPROVAL : permits
  TASK o|--o{ ATTEMPT : executes
  ASSIGNMENT ||--o{ ATTEMPT : identifies
  ROUTE ||--o{ ATTEMPT : carries
  ATTEMPT ||--o{ LEASE : acquires
  RESOURCE_POOL ||--o{ PERMIT : budgets
  PERMIT ||--o{ LEASE : fences
  ATTEMPT ||--o| CALL_SESSION : connects
  CALL_SESSION ||--o{ MODEL_SESSION : uses
  MODEL_ROUTE ||--o{ MODEL_SESSION : selects
  CALL_SESSION ||--o{ UTTERANCE : captures
  CALL_SESSION ||--o| MESSAGE : summarizes
  TASK ||--o{ RESULT_VERSION : reports
  WORKSPACE ||--o{ CHANNEL_BINDING : verifies
  CONVERSATION ||--o{ EVENT_SUBSCRIPTION : subscribes
  MESSAGE o|--o{ OUTBOX_EVENT : emits
  RESULT_VERSION o|--o{ OUTBOX_EVENT : emits
  OUTBOX_EVENT ||--o{ DELIVERY : schedules
  CHANNEL_BINDING ||--o{ DELIVERY : receives
  EVENT_SUBSCRIPTION o|--o{ DELIVERY : filters
  DELIVERY ||--o{ RECEIPT : records
```

All workspace-owned children carry workspace_id and use composite references to parents in that scope. Shared route references must match the attempt's assignment endpoint and epoch. One verified ingress resolves to one active assignment. Unique active inventory hold and assignment per endpoint, mutually exclusive under the same endpoint lock. A permit has one unreleased lease at most. A claim binds the attempt, current fence and media UUID exactly once. Index active routes, expiring leases, queued tasks and due deliveries.

In [v2.1](../SPEC-v2.1.md) outbound attempts belong directly to one task. Inbound calls need no task. A task may expire without dialing. CONVERSATION is an opaque origin binding. Never import client chat content or create a generalized user memory. APPROVAL binds the exact authorized disclosures, including expiry and recipient, by opaque reference. Keep values encrypted and short-lived. An attempt can fail before media. Bind channel addresses to verified provider identities, never a phone string alone. An outbox event carries one source or a typed tombstone. Link subscriptions to their grant generation. Keep opaque suppression targets, pending restrictions and independent checkpoints across deletion. Financial records use a retained opaque usage reference so erasing content cannot cascade into invoice removal.

## Compatibility map

| Existing | Target interpretation |
|---|---|
| accounts.id, issuer/sub, ws, admin | Principal, login identity, preserved workspace UUID, explicit access and separately reviewed platform role |
| lines, assignments, sip_changes | Endpoint, trunk and route records with assignment epochs and change history |
| slots, calls, usage_events | Attempt, lease, session and usage evidence. Preserve old IDs and fences |
| metering, invoices, budgets | Supplier units, supplier documents and exposure. Never import as customer debt |
| ai_grants, permitted_questions, ai_subscriptions | Client grants, action permissions and event subscriptions. No financial meaning |
| outbound_tasks, ai_events, bindings, jobs, outbox | Tasks and attempts, private events, channel binding and delivery state |
| provider_profiles, vault_slots, vault_values | Approved versioned routing, tariffs and encrypted credentials |
