# Adoption and recovery

[Target](../SPEC-v2.md) · [Gate definitions](ACCEPTANCE.md) · [Existing recovery contract](../SPEC.md)

[Product contract 2.1](../SPEC-v2.1.md) governs scope. Bring task-only authorization and retrieval from S4 into the first shared web and plugin slice. Later stages qualify extensions. No additional host package or real checkout is required to exercise the internal offer.

## Delivery sequence

Follow the [ordered implementation plan](DELIVERY.md). Start with independent [conversation quality](VOICE-QUALITY.md) and inbound behavior. VQ01–VQ05 apply before the family pilot. These IDs group evidence. Qualify the internal paths through S4 and S5 before S3 commercial integration.

| Stage | Outcome | Evidence required before expanding |
|---|---|---|
| S0 | Approve boundaries and authorize engineering scope | Product decisions, threat review and explicit unresolved items |
| S1 | One complete offline signup through internal coverage, optional assignment, private call and usage record | V01, V03, V04, V17 and existing registration and isolation suites |
| S2 | Remove fixed topology, replace global admission, qualify route generation and fencing | V02, V05–V07, V18 and baseline SIP, faults and full media controls |
| S3 | After the family pilot, integrate Stripe hosted billing using offline signed fixtures for activation, renewal, cancellation and refunds | V08–V13, V20 and server interlocks |
| S4 | Grant-scoped task execution, pull fallback and verified delivery | V14–V16 plus existing Q and R regressions |
| S5 | Operator and user flows, cost reconciliation and independent release review | All applicable offline gates and explicit gaps, fresh install and upgrade |
| Future | Evaluate a business WhatsApp endpoint | V19 and separate provider and legal qualification |

### Upgrade coverage tests

Start with failing PostgreSQL and HTTP tests for an existing owner and a new fourth customer. Use a disposable additional endpoint fixture with no static name dependency for ownership checks. Reuse an existing lab route for the first end-to-end voice path until S2. Seed the internal offer via operator data. Sign in, issue a personal membership and open coverage in the same transaction, activate a verified route, accept a synthetic call and read the private result. The finance principal sees aggregate supplier usage only. After one simulated renewal boundary confirm no customer debit, invoice delivery, external payment intent or personal limit. Roll back the reader, replay backfill twice and compare ownership and counters. Keep current voice enforcement during shadow evaluation. Do not mark the fourth live route ready until S2.

## Compatibility and cutover

1. **Inventory.** On an isolated copy, snapshot schema and hashes, assignments, active fences, unresolved holds, event high-water marks, receipts and role grants. Reject duplicates, ambiguous ownership, missing witness prefixes and leaked scopes. Do not export personal data into fixtures.
2. **Expand.** Add separate commerce and membership tables, foreign keys and restrictive policies. Retain the old account projection. Maintain a unique legacy mapping by immutable ID. Backfill in small restartable batches. Observer views must never widen privileges. Deploy readers supporting both projections before changing writers.
3. **Map.** For each existing private workspace retain its UUID, account ID, fenced leases, assistant and call history. Create personal organization, owner membership and distinct billing account. Review administrators separately. Invitations without verified claims stay pending. Import internal coverage only from an explicitly approved cohort manifest, independent of names or cardinality. Unknowns block activation. Map provider costs as historical expense only.
4. **Shadow.** Use one authoritative writer with atomic compatibility updates. Compare authorization and cost decisions on recorded synthetic inputs, with zero second dials, grants, invoices or deliveries. Check set equality by IDs and roles, scoped rows, accounting totals by currency, current epochs and suppression watermark. Any unexplained difference blocks promotion.
5. **Cut over by workspace.** Pin the configuration version on active calls and let them finish. Drain route changes and prove termination before switching gateway epochs. Update readers first, then choose exactly one writer per capability. Never have two registrations for the same credentials. Canary one synthetic workspace, then peers. Keep new capabilities disabled where the old reader cannot represent them.
6. **Contract.** Retire old columns only after all older readers are gone, retention and rollback windows expire, restore is proven and a forward repair version exists. Introducing multiple memberships or charged contracts is a point of incompatibility with v1. Mark the minimum compatible binary in schema metadata before allowing those writes.

## Offline rollback drill

- Run a zero-side-effect preview twice. Require equal decisions and no mutation, including outbox and provider sinks. Invalidate the plan with a membership or endpoint revision change and require stale apply rejection. Regenerate and apply once.
- Under a synthetic active call, switch back to the last compatible projection. Pause new mutations for the affected scope, drain dispatch, compare leases and journal positions, preserve committed revocations and verify one finalization. Restart the forward reader and replay messages. Compare history, postings, deliveries and tombstones. V17 must include an incompatible-binary rejection.
- Never restore an old snapshot over newer payment, revocation or usage facts. Once incompatible data exists, stop affected effects and repair forward. Reconcile payment objects, gateway receipts and supplier records before reactivation. For a ledger mismatch isolate both stores and follow [R05](../OUTBOUND.md). No blind redial, resend, recharge or automatic trust of an unwitnessed tail.
- Stop on cross-workspace content, wrong endpoint, duplicate economic effect, unmatched deletion, unexplained exposure, lost lease or safety bypass. Preserve evidence and keep affected routes closed. Escalate globally only when the compromised component is shared or the impact boundary is unknown.

## Resilience targets to validate

One host and one gateway remain failure domains. No automatic PBX failover in the first cohort. Web restart must leave in-flight voice untouched. On PBX loss mark affected attempts interrupted or unknown, retain disputed holds, fence retries and preserve outboxes. Proposed lab recovery target is 15 minutes to verified routing after a single process failure with persistent stores intact. Target zero lost committed usage records, payment receipts and restriction events for process restarts. Measure actual host-loss RPO and RTO separately by restoring encrypted backups and replaying independent receipts. No host-loss SLA until proven.

Track queue age, unresolved reservations, webhook lag, cost divergence, suppression receipt age, stale leases, authorization denials and gateway health without content labels. Alert and recover against a synthetic sink. Benchmark at 3, 10, 100 and 1,000 registered workspaces independently of concurrency. Increase simultaneous calls up to configured capacity and test one beyond. Vary gateway count only after proving disjoint ownership. Do not infer scale from an idle registration count.

## Live boundary

L00, L01, L02, L03 and L04 remain pending separate authorization. Carry forward any inventory evidence only after checking freshness. Follow L01 then L00 then L02 and rehearse L04 before L03. The original qualification applies only to its approved carrier and routes. Hosted AI chat, payment sandbox, real subscription collection and WhatsApp each need separate approval. No real numbers, outbound messages, payment requests, DNS change or deployment form part of this design.
