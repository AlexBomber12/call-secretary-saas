# Call Secretary · Product and architecture specification 2.0

[Version 2.1](SPEC-v2.1.md) now governs product scope and supersedes conflicting proposals below.

Original design proposal • baseline [8be99fe](https://github.com/AlexBomber12/call-secretary-saas/tree/8be99fe6d793dab766f677fd9ed727ae4cb31cae) • offline design only

Build a multi-tenant SaaS where a person can receive a private summary of a missed call or ask an assistant to make a call and bring back the answer in their language. Three family members form the first cohort. Nothing in domain logic identifies them, counts them or depends on their relationship. A fourth sponsored customer must be provisionable by the same operator workflow.

[Version 1.1](SPEC.md) remains the implemented baseline and source of T01–T17 and L00–L04. Its original scope excludes payments. This proposal introduces subscriptions as a new workstream and preserves the existing release interlocks. A merged document grants no authority to deploy, bill, register numbers, contact customers or alter infrastructure.

## Reading map

| Decision | Contract |
|---|---|
| Buyer hypotheses, alternatives, journey gaps and pilot thresholds | [Commercial review](v2/MARKET.md) |
| Service boundaries, tenancy, call and task lifecycle, threats | [Architecture](v2/ARCHITECTURE.md) |
| Target entities, keys and relationships | [Logical ER model](v2/DATA.md) |
| Recurring payment, sponsored accounts and margin | [Billing](v2/BILLING.md) |
| Future WhatsApp voice feasibility | [Channel decision](v2/WHATSAPP.md) |
| Independent reviews, tradeoffs and decisions | [ADR register](v2/DECISIONS.md) |
| Rollout, failure drills and rollback | [Migration](v2/MIGRATION.md) |
| Independent scenarios and runnable oracle | [Acceptance](v2/ACCEPTANCE.md) |

## Product decisions

First serve individuals who miss calls or need help speaking another language. The first subscription design is a personal plan with one usable voice route, a published allowance and explicit opt-in for overage. Test a small task bundle against a recurring offer before choosing a default. A direct outbound question does not require the customer to forward incoming calls. Support multiple workspaces and payers in the data model. Default to one private workspace per signup. Team inboxes, a public number marketplace, general automation, automatic bookings, payments by the assistant and resale of telephone service require separate decisions. Never advertise unverified coverage or a hosted chat integration on the website.

The initial business question is whether customers get useful answers at a predictable monthly cost. Measure activation through first verified call, minutes to first useful private message, task response rate, confirmed result delivery, cancellation, provider cost per completed task, gross contribution per account and support incidents. A returned transcript alone does not establish that the goal was met. Report sample sizes, incomplete attempts, customer feedback and provider-cost coverage. Exclude internal subscriptions from paid conversion and recurring revenue. Avoid message text and phone identifiers in analytics. Three users establish workflow feasibility only.

## Journeys and boundaries

| Actor | Happy path | Failure or recovery | Gate |
|---|---|---|---|
| Sponsored individual | Invite, verified sign-in, personal space, internal entitlement, line selection and test call | No inventory gives a waiting state with no charge | V01, V05, V20 |
| Paying individual | Check eligibility and coverage, review recurring price, allowance, taxes, renewal and cancellation, select route, verify service readiness, pay, confirm activation | Pending payment has a resumable status. Late payment without service enters compensation | V08–V10, V20 |
| Caller | Reach the correct assistant, hear disclosure and leave a message | Unknown route gives neutral local handling without AI | V06, V07, T04 |
| Recipient | Read private history, set report language independently, optionally verify Telegram, export or erase content | Unknown delivery remains visible in history without blind retry | V04, V16 |
| AI user | Authorize one client and grant, ask a question in chat, get a result in that thread | Revoke queued work, retrieve privately when wake-up is unavailable | V14, V15 |
| Sponsor | Pay for another workspace and see the financial summary | Ending sponsorship changes future coverage. Private content remains restricted | V03, V13 |
| Billing owner | View usage, change payment method or plan, cancel renewal and download invoices | Past due shows recovery deadline, access to settlement and export survives | V08, V12 |
| Operator | Allocate inventory, change prices prospectively, manage safety, rotate credentials and reconcile costs | Preview impact and reject stale edits. No implicit content access | V02, V17, V18 |
| Support | Investigate with opaque correlation ID and redacted timeline | No ambient access to recordings, transcript, credentials or grants | V04 |
| Business with WhatsApp | Consider a verified business endpoint in a future pilot | Disabled until qualification for each direction | V19 |

Keep the Milano Cinema design and accessible, localized RU/IT/EN flows. Surface the difference between monthly cost, allowance left, estimated usage, pending settlement and amount due. Never show an internal customer a fake cash balance. A queue indicates why work waits, expiry and cancellation. The initial customer portal needs account, numbers, assistant, inbox, tasks, connected apps, plan, invoices and privacy. Operator views separate inventory, gateway health, provider costs, subscriptions, risk, incidents and audit.

## Configuration principle

Cohort size, prices, countries, providers, allowed destinations, endpoint names, channel capacity, grant windows, retention within approved bounds, concurrency and safety thresholds belong to versioned validated data. Give each setting an owner, scope, units, effective interval, change reason and audit record. Test fixtures can name three lines. Runtime code must work with entirely different fixtures. Keep tenant isolation, consent checks, resource bounds, currency consistency, single dispatch and fail-closed routing as enforced invariants. No administrative switch can bypass them.

## Decisions for the owner before commercialization

1. Select the first country and whether the customer supplies a trunk, forwards to managed inventory or purchases a number. Start testing with pre-provisioned resources. Confirm carrier rights and local obligations before any offer.
2. Select the seller, eligible payment processor, currencies, tax handling, refunds and cancellation terms. No provider or price is contracted by this design.
3. Approve included usage, grace policy and risk thresholds after measuring supplier costs, including failed attempts. Start with overage disabled.
4. Choose how an external client can prove an explicit user request beyond saved permissions. Keep the current narrower authorization until proven. Approve WhatsApp separately.

Proceed offline with the first vertical slice in [Migration](v2/MIGRATION.md). Every rollout gate needs evidence for the actual revision.
