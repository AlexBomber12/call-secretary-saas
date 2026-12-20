# Architecture decision register

Proposed decisions for [v2](../SPEC-v2.md). Owner review is required for pricing, live channels, data handling and commercial commitments. The review was performed against the [same neutral brief](BRIEF.md) at 89d5f66 before these decisions. Claude Code and Gemini Neon (High) through Antigravity independently reviewed the brief only. Neither audited the implementation or certified this final specification.

| ADR | Decision and rejected alternative | Consequence and revisit trigger |
|---|---|---|
| 01 | Keep modular Rust services and PostgreSQL on one offline host. Defer distributed microservices and per-client PBXs | Simpler transactions and operations. Partition when measured contention, failure isolation or regulatory boundaries require it |
| 02 | Keep workspace IDs and RLS. Add explicit membership and a distinct payer relationship instead of sharing one family identity | More permission joins. V03 and V04 must cover workers as well as requests |
| 03 | Internal zero-price offer with perpetual coverage and ordinary supplier metering. Reject magic balances and identity bypasses | No personal spending cap. Operator exposure still bounded by safe routing, anomaly isolation and prefunded resource pools. V01 and V02 |
| 04 | Local entitlement projection plus external collection. Avoid synchronous payment checks during media | Reconciliation and freshness tracking required. V08–V13 and V20 |
| 05 | Dynamic ingress registry and per-pool permits. Remove global transaction serialization and enumerated line names | More state to reconcile. V05–V07. Reassess pool partitioning on contention |
| 06 | Require bounded purpose and verifiable intent for outbound side effects. Keep direct execution of already authorized pairs | A new number may require user interaction. Avoid automatic trust in a model-supplied UUID. V14 and V15 |
| 07 | One canonical private history with authorized pull and optional event delivery | Repeated reads are safe. Remote wake-up and exactly-once delivery cannot be promised. V14 and V16 |
| 08 | [Defer WhatsApp implementation](WHATSAPP.md). Share session semantics while preserving channel-specific permission and transport | Verify provider eligibility independently for inbound and outbound. V19 |
| 09 | Additive rollout and compatibility checkpoints. No destructive downgrade or live shadow dispatch | Temporary duplicated representations. V17 and V18 |
| 10 | Versioned country, provider, price and capacity policy with one qualified initial market | Deny unqualified markets. A flexible schema cannot establish carrier rights or legal eligibility |

## Independent findings and disposition

- Claude identified the distinction between customer price, permission and operator exposure, advised a daily safety ceiling, a protected minimum for each tenant, user confirmation of destination and purpose, a membership bridge and explicit PBX recovery objectives. We retain platform safety envelopes and grant verification. A personal daily spending cap would contradict indefinite sponsored use. Guaranteed seats for every inactive subscriber would waste scarce channels. Reserve inbound capacity and test contention instead.
- Gemini identified global admission contention, abuse of sponsored accounts, stale routes during rollback, recursive delegation, cross-channel delivery and payment replay. We adopt restricted route resolution, isolated resource pools, transactional receipts and reversible projections. Its proposed 250 ms p99 admission target is a candidate benchmark. Establish a hardware baseline before promising it. A cached grant alone cannot prove current revocation status.
- Both recommended protecting new destinations. Claude suggested a UI confirmation. Gemini proposed confirmation for unseen numbers. Preserve the existing automatic flow for preapproved pairs and allow future proof of consent in the originating chat. Missing proof keeps a draft. Do not silently relax the current policy.
- Claude characterized WhatsApp voice as WebRTC-only relative to SIP. The [provider SIP documentation](https://docs.360dialog.com/docs/messaging/calling/how-to-configure-calling-api/using-session-initiation-protocol) shows another option. Both reviewers favored deferring implementation.
- Both raised migration and vendor uncertainty. No automatic dunning beyond explicit payment recovery, high availability, multi-region expansion, self-service number purchasing or multi-carrier failover before the corresponding operational evidence.

## Verified baseline constraints

At 8be99fe, [accounts and lines](../../migrations/001_init.sql) constrain workspace ownership and incoming DID format. [Admission](../../src/bin/voice.rs) and [supplier reconciliation](../../src/invoice.rs) use a shared transaction lock. [Gateway management](../../gateway/manage.py), [dialing](../../gateway/dial.py), [SIP configuration](../../src/sip.rs) and [outbound acceptance](../../src/outbound.rs) reference named lab lines. [Cost records](../../migrations/012_costs.sql) track suppliers. [Delegation](../../src/delegation.rs) checks the saved pair. These checks identify migration targets. They do not prove a production incident.
