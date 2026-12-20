# Subscription, cost and settlement contract

[Architecture](ARCHITECTURE.md) · [Data model](DATA.md) · [Test vectors](ACCEPTANCE.md)

## Two offers for the initial engineering slice

| Dimension | Internal sponsored | Commercial personal |
|---|---|---|
| Provisioning | Authorized operator assigns a reusable zero-price offer with reason | Customer accepts a published version and completes checkout |
| Duration | Indefinite until explicitly revoked | Renewable paid period, cancellation at end by default |
| Personal financial limit | None | Included units, additional service disabled until opted in |
| Customer collection | No payment method, subscription request or customer invoice sent externally | Hosted subscription payment and customer portal |
| Cost accounting | Full supplier usage, cost and optional comparable retail estimate | Same usage plus customer rating and settlement |
| Safety | Same operational controls | Same operational controls |

Recurring billing is an engineering requirement. Commercial launch order depends on the [pricing and journey experiments](MARKET.md). A task pack would need its own allocation and dispute rules before sale.

Create the three initial subscriptions through the ordinary internal offer workflow. No email exceptions, infinity arithmetic, privileged identities, fabricated deposits or perpetual coupons. Entitlement units are tagged as unlimited, bundled or unavailable. Unlimited means no customer balance check. Risk controls on abusive behavior and total supplier exposure remain mandatory. An operator can stop paid operations without deleting a customer's account or private history. Record reason, actor, scope and expiry separately from plan status.

## Pricing and economics

Maintain effective-dated immutable versions of catalog offers, supplier tariffs and risk rules. Each price declares currency, billing period, unit, included quantity, sharing scope, minimum charge, rounding increment, destinations, overage price, tax mode, eligible countries and renewal treatment. Store customer acceptance of the offered version. Preview price changes and grandfather existing contracts until an agreed transition. Changes default to next renewal. Defer mid-period proration, wallets, foreign exchange and automatic credit.

1. Meter once by supplier account, event and unit. Collect attempt, provider request, answer duration, carrier chargeable increments, model input/output, summary, transcription and number rental separately. Never assume a provider charges only answered calls. Keep missing evidence pending.
2. Compute supplier cost using the pinned route and tariff version. Reconcile estimates against authoritative records by reference. Track fixed number rental even in zero-call months. Allocate shared invoices explicitly, retaining an unallocated discrepancy until reconciled.
3. Compute retail usage independently. Only the agreed billable interval consumes customer minutes. A technical failure before service has no retail usage unless the published offer explicitly states otherwise. Apply inclusions, increments and overage according to the accepted offer. Carry exact integer quantities and rational rates, round at the specified boundary. Settle in currency minor units using checked operations. Never sum different currencies.
4. Calculate contribution per account and month from earned service revenue excluding taxes, less refunds, supplier cost, number rental and processor fees. Report outstanding estimated spend, unallocated cost, utilization, cost per successful task, p50/p95 and worst observed exposure. Keep comparable list value separate from revenue. Include failed calls in actual cost. Under a synthetic example with 900 cents base, 20 extra, 140 variable cost, 100 rental and 30 fees, contribution before overhead is 650 cents. These are test inputs, not launch prices.

## Provisioning and subscription lifecycle

1. Check market, identity requirements, route eligibility and inventory before taking payment. Acquire an expiring inventory hold and create one idempotent order for a signed-in payer, accepted coverage target, quote and period. Make duplicate submissions return that order. A competing claim on scarce inventory must lose before charging.
2. For an inbound offer verify the required inbound path, including forwarding if promised, before collection. If that path cannot be demonstrated, defer capture and automatic renewal until readiness or cancel the pending order. An outbound-only offer instead requires a lawful, qualified outbound identity and route. Do not promise the customer's own caller ID. Create a hosted checkout using an opaque order reference and idempotent provider key. Never store card data. The browser redirect only opens a status page. Verify webhook signatures over the original bytes with replay bounds. Persist a deduplicated inbox item scoped to provider account and event ID before acknowledging. Never accept tenant identity or price from callback metadata alone.
3. Reconcile authoritative customer, subscription, invoice, currency, amount, order and period. Conflicting or stale events trigger a fetch, never blind last-arrival updates. Deduplicate economic effects again by operation and external object. Atomically update local coverage, entitlement revision, invoice projection and outbox. Reconcile missing events periodically. External requests use retryable intents outside transactions.
4. Activate service only when eligibility, paid coverage or internal grant and usable inventory coincide. If payment succeeded after the hold expired, freeze activation, stop future collection, offer the exact route if safely recoverable or issue idempotent compensation. Track refund pending through settlement. Never silently replace a number.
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

Maintain immutable balanced monetary postings per currency, with a unique external operation key, separate unit allocations and reservation events. Post all entries in one transaction. Reject imbalance at commit. A settled customer invoice debits receivables and credits deferred service or earned usage and applicable tax accounts. Payment debits processor clearing and credits receivables. Recognize service over its period. Refunds, chargebacks and supplier adjustments use new linked postings. A supplier cost debits expense and credits payable. Finance policy and tax treatment require review before launch. A single issuer owns each legal invoice. Never issue a second invoice from a local projection.

## Adapter and pilot

Start with a deterministic fake payment processor supporting timeout after commit, duplicate and reordered events, refund delays, failed authentication and subscription fetch. Implement a Stripe adapter only after seller and product eligibility review. Use a provider-neutral interface for checkout, portal, subscription lookup, cancellation, refunds, webhook verification and reconciliation. External test mode and real payments are separate approvals.

[Stripe subscription webhooks](https://docs.stripe.com/billing/subscriptions/webhooks) describe payment and subscription checks. [Event ordering](https://docs.stripe.com/webhooks) and [asynchronous usage reporting](https://docs.stripe.com/billing/subscriptions/usage-based/recording-usage-api) motivate local admission. [RFC 8506](https://www.rfc-editor.org/rfc/rfc8506.html) informs bounded grants. No Diameter server is required.
