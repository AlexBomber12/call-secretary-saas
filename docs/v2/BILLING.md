# Subscription, cost and settlement contract

[Architecture](ARCHITECTURE.md) · [Data model](DATA.md) · [Test vectors](ACCEPTANCE.md)

[Delivery order](DELIVERY.md) · Stripe is a commercial dependency only. Run the entire internal path with Stripe disabled and credentials absent.

## Two offers

| Dimension | Internal sponsored | Commercial personal |
|---|---|---|
| Provisioning | Authorized operator assigns a reusable zero-price offer with reason | Customer accepts a published version and completes checkout |
| Duration | Indefinite until explicitly revoked | Renewable paid period, cancellation at end by default |
| Personal financial limit | None | Included units, no paid overage |
| Customer collection | No payment method, subscription request or customer invoice sent externally | Hosted subscription payment and customer portal |
| Cost accounting | Full supplier usage, cost and optional comparable retail estimate | Same usage plus allowance and Stripe reconciliation |
| Safety | Same operational controls | Same operational controls |

Recurring billing is an engineering requirement. The [pricing experiments](MARKET.md) inform the allowance and price. A task pack would need its own allocation and dispute rules before sale.

Create the three initial subscriptions through the ordinary internal offer workflow. No email exceptions, infinity arithmetic, privileged identities, fabricated deposits or perpetual coupons. Entitlement units are tagged as unlimited, bundled or unavailable. Unlimited means no customer balance check. Risk controls on abusive behavior and total supplier exposure remain mandatory. An operator can stop paid operations without deleting a customer's account or private history. Record reason, actor, scope and expiry separately from plan status.

## Pricing and economics

Stripe owns the commercial catalog and price revisions. Map an allowlisted Stripe Price ID and environment to an immutable local service policy with included units, destinations, period, effective dates and accepted terms. Keep supplier tariffs and risk rules versioned separately. Grandfather active periods. Disable portal changes that bypass new eligibility or inventory checks. No prorating engine, stored balance, automatic top-up or local tax calculation.

1. Meter once by supplier account, event and unit. Collect attempt, provider request, answer duration, carrier chargeable increments, model input/output, summary, transcription and number rental separately. Never assume a provider charges only answered calls. Keep missing evidence pending.
2. Compute supplier cost using the pinned route and tariff version. Reconcile estimates against authoritative records by reference. Track fixed number rental even in zero-call months. Allocate shared invoices explicitly, retaining an unallocated discrepancy until reconciled.
3. Count included use independently of supplier units. A failed attempt can cost the service without consuming a customer allowance. Stop before exceeding coverage. Import invoice, refund and fee amounts as exact minor units keyed by currency. Never aggregate different currencies.
4. Calculate contribution per account and month from earned service revenue excluding taxes, less refunds, supplier cost, number rental and processor fees. Report outstanding estimated spend, unallocated cost, utilization, cost per successful task, p50/p95 and worst observed exposure. Keep comparable list value separate from revenue. Include failed calls in actual cost. Under a synthetic example with 900 cents base, 20 extra, 140 variable cost, 100 rental and 30 fees, contribution before overhead is 650 cents. These are test inputs, not launch prices.

## Provisioning and subscription lifecycle

1. Check market, identity requirements, route eligibility and inventory before taking payment. Acquire an expiring inventory hold only for a dedicated number. For each purchase create one idempotent order for a signed-in payer, accepted coverage target, quote and period. Make duplicate submissions return that order. A competing claim on scarce inventory must lose before charging.
2. For an inbound offer verify the required inbound path, including forwarding if promised, before collection. If that path cannot be demonstrated, do not start Checkout. An outbound-only offer instead requires a lawful, qualified outbound identity and route. Do not promise the customer's own caller ID. Create a hosted checkout using an opaque order reference and idempotent provider key. Never store card data. The browser redirect only opens a status page. Verify webhook signatures over the original bytes with replay bounds. Persist a deduplicated inbox item scoped to provider account and event ID before acknowledging. Never accept tenant identity or price from callback metadata alone.
3. Reconcile authoritative customer, subscription, invoice, currency, amount, order and period. Conflicting or stale events trigger a fetch, never blind last-arrival updates. Deduplicate economic effects again by operation and external object. Atomically update local coverage, entitlement revision, invoice projection and outbox. Reconcile missing events periodically. External requests use retryable intents outside transactions.
4. Activate service only when eligibility, paid coverage or internal grant and the required route coincide. If payment succeeded after the hold expired, freeze activation, stop future collection, offer the exact route if safely recoverable or issue idempotent compensation. Track refund pending through settlement. Never silently replace a number.
5. On cancellation record nonrenewal, preserve paid service through the agreed instant and retain quarantine. On failure expose the recovery deadline. Grace and behavior of inbound, outbound and AI features come from policy. Default grace disables new paid outbound calls. On expiry deny new paid work while retaining private access for export, payment recovery and deletion under retention policy. Financial changes alone allow an active conversation to finish within its existing bounded authorization. Fraud or security revocation can stop it earlier.

| State | Entry | Exit |
|---|---|---|
| pending | Order or grant being checked | Active, expired or compensation pending |
| active | Valid coverage and ready route | Renewal, grace, suspended or closed at end |
| grace | Renewal failed and policy permits grace | Paid recovery or suspension |
| suspended | No coverage or explicit service hold | Verified recovery or closure |
| closed | Contract ended | New contract required |

Keep payment, route, risk hold and subscription states separate. A paid invoice cannot clear a security suspension. Compute the local entitlement projection from all applicable facts. A provider outage cannot invent fresh credit.

## Concurrent usage and settlement

A reservation encumbers availability and does not create billed revenue. Lock the relevant allocation rows and decrement remaining units only if sufficient. Enforce unique attempt and chunk keys. Permit shorter final grants when the tariff allows them. Grant extensions early, pinned to coverage and offer versions, with an absolute end. Protect gateway and model cost separately even on unlimited plans.

For a 60-second allowance and competing requests for 60 each, only one wins. If it uses 25 seconds, commit 25 and release 35 once. If the terminating receipt is missing, keep the disputed amount encumbered, expose age and owner, and reconcile without resubmitting. Never replenish disputed exposure merely because midnight passed. Allocate across period boundaries explicitly. A correction references its original entry and period.

Stripe is authoritative for customer payment records. Retain the minimum verified references and facts for service decisions and reconciliation. Record corrections by source ID. Reconcile amounts against independent Stripe documents per currency. No general ledger, invoice renderer or second renewal scheduler. Preserve the append-only usage, exposure and revocation records.

## Adapter and pilot

Use [Stripe hosted Checkout](https://docs.stripe.com/billing/subscriptions/build-subscriptions), [Customer Portal](https://docs.stripe.com/customer-management) and [refunds](https://docs.stripe.com/refunds) through Dashboard or the idempotent compensation path. Authenticate the payer before creating any session. Bind the Stripe customer server-side. Separate access to billing and private messages. Allow only opaque order references in metadata. Exclude phone numbers, task and call IDs, prompts, transcripts, AI client identities and credentials from all Stripe-bound fields, URLs, logs and descriptions. Test outbound bodies against an allowlist.

Keep production integration narrow. In offline CI inject synthetic, locally signed events and stub only the Stripe responses used by the adapter. Exercise duplicate and reordered events, timeouts after commit, missing events, invalid signatures, bounded webhook secret rotation, wrong account or mode, refund replay, disputes, expired holds and restore. Reconcile after downtime before resuming uncertain service. A dispute freezes new affected paid work for review. Failed renewal grants no extension unless an explicit bounded grace policy applies. A refund never replenishes consumed service automatically.

After separate authorization, use [Stripe Sandbox and test clocks](https://docs.stripe.com/billing/testing) for hosted journeys and renewal. Record unsupported simulations explicitly. Before real collection decide market, invoicing obligations, tax setup, currency, grace and refund terms. Stripe Tax and any required e-invoicing integration need separate evaluation.

[Stripe subscription webhooks](https://docs.stripe.com/billing/subscriptions/webhooks) describe payment and subscription checks. [Event ordering](https://docs.stripe.com/webhooks) and [asynchronous usage reporting](https://docs.stripe.com/billing/subscriptions/usage-based/recording-usage-api) motivate local admission. [RFC 8506](https://www.rfc-editor.org/rfc/rfc8506.html) informs bounded grants. No Diameter server is required.
