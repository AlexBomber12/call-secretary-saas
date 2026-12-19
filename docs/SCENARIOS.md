# Family beta journeys

An offline PASS means the synthetic journey was exercised. Partial and BLOCKED identify missing steps even if the UI exists. See [baseline](EVIDENCE.md) and [AI regression](AI-CHECKS.md). No live gate is closed.

| Actor and desired result | Status | Test or gap |
|---|---|---|
| Visitor reads a localized explanation on a phone | PASS offline | T13, closed rehearsal |
| Invited member signs in via verified Google identity | PASS offline | T02, synthetic issuer. Google credentials pending |
| Member signs in with an emailed link or code alone | BLOCKED | No mail transport, independent identity or account-linking policy |
| Three members claim unique numbers under contention | PASS offline | T03, no partial enrollment |
| Member verifies direct and forwarded calls | Partial | T04 DTMF, carrier forwarding not qualified |
| Member personalizes assistant and disables it | PASS offline | T15 |
| Caller leaves a message while two others call | PASS offline | T05, separate negative control |
| Member searches, reads, exports and deletes personal content | PASS offline | T06, T09 and T14 |
| Member links Telegram, revokes it or loses an acknowledgement | PASS offline | T08, synthetic receiver |
| Member adds an app in ChatGPT, authorizes and reads all own messages without copying a token | Partial | Local MCP tools only. Hosted OAuth, discovery, consent and client test pending |
| Member receives ChatGPT updates after a new message | Partial | Signed lab receiver only |
| Member asks ChatGPT to create, edit or cancel an outgoing task | Partial | Scoped MCP drafts tested. No real dialing |
| Operator invites, suspends or restores a member without reading content | PASS offline | Operator browser and fault suites |
| Operator manages inventory, quarantine and reassignment | PASS offline | T09, T16 |
| Operator rotates provider keys, prepares SIP and changes a tariff | See controls below | C01–C04 |
| Operator restores after a crash without replaying private notifications | PASS offline | T07–T10, T14 |
| Operator activates a real family line and rolls it back | BLOCKED | L01 partial, L00–L04 pending separate authorization |

## Controls acceptance

C01. An operator can select pre-provisioned A/B credentials for fixed Google, Telegram and OpenAI adapters. Members cannot read or change settings. No raw keys in requests, responses, audit or database. No arbitrary service URL.

C02. Prepare a PJSIP registration for one available or suspended line. Reject active lines, stale plans, malformed hostnames, raw directives and unexpected fields. Do not write to the gateway, reload it or register.

C03. Quote the existing six-component synthetic EUR reservation. At 24,000 input units, increasing its rate from 3 to 4 micro-EUR per thousand increases the original 341 to 365. New calls pin that revision. Previous reservations do not change. The pilot still needs real unit bounds.

C04. Preview does not mutate audit, settings or jobs. Apply binds the exact preview and previous version. Concurrent writers have at most one winner. Recover by previewing the previous values as a new version. Preserve history. Additive migration 007 is independent of member data. Do not downgrade into a binary that silently uses default pricing or credentials after changing settings.
