# Family beta journeys

See the [2.1 product journeys](SPEC-v2.1.md) and [caller and recipient tests](v2/VOICE-QUALITY.md) for target behavior beyond this lab baseline.

An offline PASS means the synthetic journey was exercised. Partial and BLOCKED identify missing steps even if the UI exists. See [baseline](EVIDENCE.md) and [AI regression](AI-CHECKS.md). No live gate is closed.

| Actor and desired result | Status | Test or gap |
|---|---|---|
| Visitor reads a localized explanation on a phone | PASS offline | T13, closed rehearsal |
| Invited member signs in via verified Google identity | PASS offline | T02, synthetic issuer. Google credentials pending |
| Operator checks Proton SMTP, rotates a token, tests submission and restores Postmark | PASS offline | [M02–M05](SMTP.md). No live mailbox or relay |
| Member signs in with an email code | PASS offline | E01–E02, new invitation or returning mailbox identity. Test mailbox only |
| Three members claim unique numbers under contention | PASS offline | T03, no partial enrollment |
| Member verifies direct and forwarded calls | Partial | T04 DTMF, carrier forwarding not qualified |
| Member personalizes assistant and disables it | PASS offline | T15 |
| Caller leaves a message while two others call | PASS offline | T05, separate negative control |
| Member searches, reads, exports and deletes personal content | PASS offline | T06, T09 and T14 |
| Member links Telegram, revokes it or loses an acknowledgement | PASS offline | T08, synthetic receiver |
| Member adds an app in ChatGPT, authorizes and reads all own messages without copying a token | Partial | Local OAuth discovery, consent, refresh and scoped MCP tools tested. Hosted app pending |
| Member receives ChatGPT updates after a new message | Partial | Signed lab receiver only |
| Member asks a connected assistant to call and reply in this chat without a second website approval | Partial | Exact saved question and number, scoped subscription and limits tested in the [outbound lab](OUTBOUND.md). No live calls or hosted ChatGPT evidence |
| Member asks ChatGPT to create, edit or cancel an outgoing task | Partial | Scoped MCP drafts tested. Hosted ChatGPT pending |
| Member approves one test call and reads the reply | Offline | [O01–O05](OUTBOUND.md) cover extension 700, website, signed MCP updates and the private Telegram sink |
| A connected AI starts a new question within the member’s limits without website reconfirmation | PASS offline | [Q04–Q06](OUTBOUND.md). No public calls or hosted client qualification |
| Two numbered questions return to their respective chats | Partial | [Q01–Q03](OUTBOUND.md) use two loopback targets and two signed receivers. Hosted conversation wake-up and carrier routing pending |
| Operator invites, suspends or restores a member without reading content | PASS offline | Operator browser and fault suites |
| Operator manages inventory, quarantine and reassignment | PASS offline | T09, T16 |
| Operator selects a prepared provider key and checks the audit trail | Partial | C01, C04. V01–V02 tested locally. Live key custody and upstream acceptance remain unverified |
| Operator pauses new calls, summaries or Telegram independently | PASS offline | C05, running work may finish |
| Operator sets up SIP for an inactive line | Partial | C02, S01–S04. Real Asterisk reload and rollback on synthetic SIP only |
| Operator changes the reservation tariff for future calls | PASS offline | C03, synthetic EUR accounting only |
| Member reviews personal usage and operator reconciles a synthetic invoice | PASS offline | B01, estimates, observed tokens, manual line items and budget |
| Operator reconciles actual model and carrier bills | BLOCKED | No live provider settlement or independently enforced usage bounds |
| Operator restores after a crash without replaying private notifications | PASS offline | T07–T10, T14 |
| Operator activates a real family line and rolls it back | BLOCKED | L01 partial, L00–L04 pending separate authorization |

## Release assessment

The family can rehearse enrollment, calls, inbox and operational recovery locally. A family member cannot yet use the service from a real telephone or connect from ChatGPT. A release must first qualify ingress, credentials, data handling and accounting. Changing a lab setting does not remove these interlocks.

The intended ChatGPT experience is a single app connection and personal authorization, without copying a key or setting up a separate client. A member must see which workspace and permissions are granted and be able to disconnect. Acceptance requires a real client test covering two accounts, scoped read and write, events, consent denial and revocation. Keep the answering assistant separate from the member's ChatGPT connection.

[Email code login](IDENTITY-VAULT.md) is an alternative at first enrollment. Existing Google identities continue using Google. No automatic linking, recovery by mailbox or operator sign-in with a code. Real delivery awaits vendor qualification, abuse controls and a separate authorized pilot.

## Controls acceptance

C01. An operator can select pre-provisioned A/B credentials for fixed Google, Telegram and OpenAI adapters. Members cannot read or change settings. No raw keys in requests, responses, audit or database. No arbitrary service URL.

C02. Prepare a PJSIP registration for one available or suspended line. Reject active lines, stale plans, malformed hostnames, raw directives and unexpected fields. Do not write to the gateway, reload it or register.

C03. Quote the existing six-component synthetic EUR reservation. At 24,000 input units, increasing its rate from 3 to 4 micro-EUR per thousand increases the original 341 to 365. New calls pin that revision. Previous reservations do not change. The pilot still needs real unit bounds.

C04. Preview does not mutate audit, settings or jobs. Apply binds the exact preview and previous version. Concurrent writers have at most one winner. Recover by previewing the previous values as a new version. Preserve history. Additive migration 007 is independent of member data. Do not downgrade into a binary that silently uses default pricing or credentials after changing settings.

C05. Realtime pause prevents a new voice admission. Responses and Telegram pause separately, without consuming queued attempts. Resume each independently and confirm the synthetic notification is accepted. Pausing Google is intentionally unavailable to keep the operator login path intact.

See [control test results](CONTROL-CHECKS.md) and [operating instructions](OPERATOR.md).
