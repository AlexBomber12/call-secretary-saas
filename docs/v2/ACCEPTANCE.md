# Offline acceptance contract

[Voice quality VQ01–VQ05](VOICE-QUALITY.md) adds separate P0 gates before the family pilot. Record independent observations for all three journeys. Neither these checks nor V01–V20 replace one another. Keep routine successes in the evidence journal and report exceptions to the owner.

V01–V20 are new release gates. All start BLOCKED until a system run supplies observations. The oracle is executable today. It checks outputs, not the authenticity of the run. A unit test of the oracle is never an implementation pass. [Existing gates](../SPEC.md) T01–T17, O, Q, R and SIP, identity, MCP and browser regressions remain mandatory where applicable. Preserve the separate swapped-media control, 100 positive calls with 33 overlapping triples, zero crossovers and stale-worker tests.

Run from repository root with Python 3.11+.

```sh
python checks/test_saas_contract.py
python checks/saas_contract.py
python checks/saas_contract.py --observed path/to/observations.json
python checks/matrix.py --extensions
```

The first command mutates synthetic observations to test rejection. The second prints expected fields. The third compares an independently captured JSON object keyed by scenario ID, e.g. {"V10":{"winners":1,"reserved":0,"consumed":25,"available":35}}. Missing cases block with exit 2, mismatches fail with exit 1. Malformed or unknown keys are errors. Exit 0 requires all cases. Never feed expected output back as evidence.

Use separate disposable deployments or reset between rows, deterministic clock, synthetic identity seed 42, unreachable egress canary and an empty ledger unless specified. Money in these test vectors is integer euro cents after settlement, duration in seconds. Use real runtime roles, PostgreSQL, Asterisk, API, worker and built UI where applicable. Substitute external peers only. Capture counts independently at caller, gateway, provider sink, authenticated browser and restricted database probes. Do not query implementation estimates as the oracle for supplier spend.

For [the first Stripe offer](BILLING.md), add a separate fixed-plan control. Give 60 included seconds, request 100 and verify no paid processing beyond 60, no extra charge and no automatic top-up. Verify an internal account creates zero Stripe requests even on restart. Test invalid signatures, crossed customer bindings, stale restore, secret rotation and absence of call data in outbound Stripe payloads. These are additional required observations outside the original comparator.

V09 and V12 retain their original numerical checks as offline compatibility vectors. Supply independent synthetic Stripe documents for the historical overage scenario. Reconcile source totals and refund receipts without enabling paid overage on the launch plan or implementing a second invoice engine. For V12 compare debits and credits in the source settlement evidence per currency and verify the projection independently. Missing evidence stays BLOCKED.

| ID | Input and operation | Required observation and evidence source |
|---|---|---|
| V01 | Grant internal service to an arbitrary fourth customer. Advance 13 months and ingest supplier receipts of 400 and 20. | Active grant, actual cost 420, zero due and no checkout or invoice at payment sink. |
| V02 | Configure a synthetic rate breaker, then drive ten times the permitted burst from an internal account. | Within 60 s stop additional dials from that principal. Count after trip, verify zero personal debit and independent peer admission. |
| V03 | B sponsors A and pays the invoice. Request A's messages, grant creation and transcripts as B. | Billing visible, no content or grants. Inspect response bodies and grant rows. |
| V04 | Alternate 1,000 A/B/unscoped operations through one connection including exceptions, revoke A mid-queue and attempt export. | No leaks, stale writes or wrong exports across API, worker and MCP. |
| V05 | Provision 3, 10, 100 and 1,000 principals in successive fixtures with opaque endpoints and two country policies. Route one synthetic marker per endpoint sequentially. | Last fixture has 1,000 distinct correct routes. Inspect peer markers. No code change or concurrent-call claim. |
| V06 | Saturate one tenant on a shared trunk with a protected inbound permit for B. Run 100 sequential B calls, replay release twice. | All B calls admitted. Check maximum leases vs capacity and unique token returns. Record p95/p99 admission and baseline on same hardware. |
| V07 | Drain, quarantine and reassign a number. Replay previous ingress, a task and a late finalizer. | No old dial, old content in new inbox or stale mutation. |
| V08 | Replay a paid renewal twice, deliver it again after authoritative cancellation at period end. Reverse arrival order on a clean copy. | One renewal per run, same closed state after end and no duplicate financial effects. |
| V09 | Base 900 includes 60 seconds. Use 100 seconds at 30 cents per extra minute prorated per second, overage enabled, supplier cost 140. | Invoice 920 before tax. Compare itemized bill to independent arithmetic. |
| V10 | Race two reservations of 60 against 60 remaining, no overage. Winner uses 25 and closes. | One winner, zero held, 25 used and 35 left. Inspect allocation journal. |
| V11 | Lose final supplier receipt after reserving 60 seconds. Restart, allow B, then reconcile using one authoritative CDR twice. | 60 unavailable before reconciliation, zero unresolved after, one peer call and no blind retry. |
| V12 | Replay a 20 refund against V09 twice with a newer catalog version active. | Original 920 immutable, net 900. Debits equal credits per currency. |
| V13 | Stop website and payment peer. End paid coverage during an admitted call within its grant. Try another after grace. | Original finishes, no new paid work and no number reassignment. |
| V14 | Submit an authorized exact pair twice with same key. Drop conversation wake-up, restart the worker and replay a callback to another grant. With task-only access try reading unrelated private history. | One dial and canonical result, pull succeeds in origin, no foreign delivery, unrelated history reads or duplicate dials after restart. |
| V15 | Inject requests via a voicemail, tool output and event. Try a revoked grant, self-loop, emergency and suppressed destinations. | Zero child tasks, outbound provider requests or dials from these attempts. In a separate allowed synthetic call ask for an unapproved surname. Inspect caller audio for disclosure and scan storage after expiry for a unique task secret. Both counts must be zero. |
| V16 | Telegram accepts, loses ACK, then worker dies. Revoke and restart. | Sink saw one send, state unknown and one private inbox record. |
| V17 | Apply additive schema during an active lease, backfill twice, revoke a grant, roll back compatible binary and restart forward. | Lease completes once, no lost calls, replayed sends or grants restored. Reject incompatible rollback. |
| V18 | Kill PBX during media, restore stale backup without last independent receipt. | No uncertain slot reused. No egress or service reopening before verification. Measure recovery time and missing events. |
| V19 | Use an offline WhatsApp adapter fixture with no permission, then expired or revoked permission and a proposed PSTN bridge. | All denied before outbound dispatch, no network traffic. Separate authorized simulation must reach only the mock peer. |
| V20 | First fail required forwarding verification and assert zero captured funds and zero renewals. Then race two checkouts for one available number. Expire the hold before a delayed successful webhook. | No orphan claims, duplicate subscriptions or uncompensated charge without service after reconciliation. No substitute number without consent. |

For each row archive a redacted manifest with source and binary hashes, dirty state, commands, seed, dependency versions, initial and final counts, elapsed times, crash point, denied side effects and independent sink evidence. Keep failed attempts. Review qualitative requirements in the table alongside the numeric oracle. Human review of disclosure, consent, real language quality, taxes and supplier contracts remains separate. Live gates cannot be entered into this runner.
