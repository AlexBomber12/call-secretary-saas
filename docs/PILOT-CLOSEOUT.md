# Offline pilot checks

Application revision `0b516aff7bc88986c3bb95cd160f597ed69abdb2`, branch `feature/server-prep`. The handoff adds evidence and instructions. The production guard stays closed. No paid operation or external integration is enabled.

## Acceptance and boundaries

* O01. Discover the protected resource and issuer. Verify one allowlisted client, exact callback, resource, scope, state and S256 proof. Test denied consent, cross-session submission, single-use codes, grant rotation and revocation. Never grant operator access or expose an OAuth bearer to the website.
* B01. Meter per-call provider records without transcript data. Keep unknown spend reserved, bind pricing to admission, deduplicate receipts and reconcile documented charges without rewriting prior usage. Check account boundaries and aggregate totals. Preserve baseline synthetic reservations.
* M01. Deliver only to the local mailbox through a separate adapter boundary. Validate the real adapter's wire contract against the isolated receiver. Do not select or contact an actual mail provider.
* P01. Rehearse locked release packaging and report every live prerequisite separately. No transition to production is authorized.

## Reproduction

Use [the lab instructions](LAB.md) with a clean checkout and fresh test databases. On Windows the sandbox binaries target Linux musl, Rust 1.94.0, QEMU WHPX, Asterisk 22.9.0, SIPp 3.7.7 and PostgreSQL 17.12. Each VM uses its own RAM filesystem and loopback. Registry downloads for packaging take place before the isolated services run. Use the separate disposable Linux Docker engine for Compose, with no production contexts or volumes.

```sh
python checks/run.py fast
python checks/run.py mcp browser full faults identity sip
python checks/run.py limits
python3 checks/server_policy_test.py
python3 checks/server_prep.py check
python3 checks/server_prep.py test
python3 offline/compose.py test
python3 offline/reference.py "$LEGACY_PATH"
```

The runner orders the VM probes independently of the argument order. Filtered results include the revision, elapsed seconds and assertions for [fast](evidence/pilot-fast.json), [VM](evidence/pilot-vm.json) and [time limits](evidence/pilot-limits.json). See [packaging and paired reference](evidence/pilot-linux.txt). Earlier records in [the baseline](EVIDENCE.md) apply to their own revisions.

## Additional checks

| ID | Offline result | Independent observation |
|---|---|---|
| O01 | PASS | [Browser consent and synthetic public client](MCP.md). A second member could not see the first marker. Bad verifier, wrong resource, repeated code, expired bearer and refresh reuse rejected. Line disconnect prevented reissuance. |
| B01 | PASS | [Member totals and operator invoice](OPERATOR.md). Duplicate Realtime and one summary produced two receipts for 28 input and 12 output tokens. An estimate of 341 remained immutable after line items of 405 and 19 microeuros. Confirmed overage prevented the next reservation. |
| M01 | PASS | [Email adapter](IDENTITY-VAULT.md). The receiver independently parsed the HTTP request and extracted a six-digit code. Cross-browser verification, reuse and guesses beyond the cap failed. |
| P01 | PASS | Locked packaging. No provider registration or live service. |

## T01 through T17

The following statuses apply to the offline acceptance exercises only. The linked records contain the individual assertions. The test seed is markers 0 through 99 grouped modulo three, synthetic unsigned amounts in microeuros and fresh ephemeral credentials for every run. No fixture asserts natural language quality or carrier behavior.

| Gate | Result | Observation and probe |
|---|---|---|
| T01 | PASS | Fast checks include generated types, lint, locked release, SQL upgrade and six viewport cases. Isolated Compose passed independently. |
| T02 | PASS | Faults rejected invalid OIDC signatures, claims, state and replacement identity. Browser claim and email flow passed. |
| T03 | PASS | Capacity race and callback replay in the VM, plus sequential SQL checks. |
| T04 | PASS | Two DTMF confirmations per member. Missing, conflicting, stale and replayed requests rejected. |
| T05 | PASS | Two swapped-media controls detected separately. Exactly 100 positive caller legs, 33 overlapping triples, 200 foreign denials and zero observed crossovers. All 100 markers rendered in private inboxes. First audio p50 0.469 s and p95 0.521 s. |
| T06 | PASS | Restricted pooled roles, missing scope, foreign writes and API privacy checks. |
| T07 | PASS | One expired session stayed blocked while two continued. Stale fence denied. Voice-only partition closed media after 9.91 s. |
| T08 | PASS | Revocation during summary, lost acknowledgement and killed worker after acceptance. No blind resend. |
| T09 | PASS | Quarantine, clean reassignment and late gateway replay deduplication. |
| T10 | PASS | Website restart during RTP, stalled control fallback 0.78 s, interrupted mid-stream kill and database outage. |
| T11 | PASS | One winner at remaining capacity, 103 unique entries including three controls, unknown summary retained, actual overage denial. Wall-clock cutoffs measured 20.009 s idle and 300.006 s total. |
| T12 | PASS | Rust framing tests, stale ingress, bounded audio, interruption and timeout. |
| T13 | PASS | Three languages at two widths and authenticated operator panels. |
| T14 | PASS | Two encrypted isolated restores suppressed tokens and denied gaps. Witnessed rollback and retention checks passed. |
| T15 | PASS | Disabled member, invalid identity, assistant settings, inert instructions and isolated destinations. |
| T16 | PASS | Scoped suspend and resume 2.238 s. Pinned reference 20/20 using identical synthetic caller signals. Different Asterisk versions preclude a performance claim. |
| T17 | PASS | 16 release guard probes, prohibited side effects checked in the VM. Isolated Compose passed independently. |

## Storage and recovery

Apply migrations 011 and 012 in order after 010. Pending requests and grant secrets expire or cascade with grant deletion. Restore suppresses both and all browser sessions. A digest identifies each provider receipt. The ledger contains slot IDs, token counts, amounts and hashed external line references. Retain the correspondence privately outside the application. Browser projections exclude invoice references, identities and transcripts. The API remains trusted to enforce the member predicate on accounting data, as on slots. Operator entries are final. There is no automated settlement or correction mechanism. Before a live pilot define retention, credits, evidence of provider attribution and a conservative ceiling for every category of charge.

Do not roll back to a binary that ignores confirmed spending or OAuth bearer expiry. If rollback is necessary, close admission and authentication, drain and revoke grants, preserve ledger and receipt evidence, and use only a compatible build. The SIP rehearsal tests configuration rollback separately. Disposable databases may be discarded after testing.

## Review and earlier failures

An independent read-only Codex review found a missing assignment check on manual MCP reissue and an ambiguous selected call on the invoice form. The fixes check membership inside the grant lock, display and confirm the exact call, and clear staged values on selection change. The review also prompted an expired-access test, an actual admission denial after reconciliation and a period filter before budget aggregation. No reviewer had access to production.

Initial discovery failed before implementation. One negative OAuth test selected the same browser twice. It now chooses the other member explicitly in both directions. An [earlier run](evidence/pilot-earlier.json) stopped after the capacity race before completing DTMF. The filtered log cannot establish why. A subsequent isolated repeat passed. [New receipt and transport checks](evidence/pilot-red.json) failed before the implementations. A Svelte name collision failed diagnostics before the form variables were separated. No acceptance threshold was changed.

## Live gates

L01 remains partial. The [SERVER checklist](SERVER.md) needs current read-only evidence of route ownership, effective forwarding rules, renewal, capacity and recoverable backup coverage. L00 carrier qualification, L02 single-line pilot, L03 staged expansion to the other two lines and L04 rollback are pending separate authorization. L01 completion also requires a separate authorized session. The hosted app, sender, carrier, billing and external messaging are unverified.
