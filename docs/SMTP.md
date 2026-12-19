# Mail controls

Local extension to E01–E02 and V01–V02. No outbound traffic or real credentials. See [Proton SMTP submission](https://proton.me/support/smtp-submission). The production target is smtp.protonmail.ch on port 587 with mandatory STARTTLS and authenticated submission from the matching custom-domain address. Keep the release and identity guards closed.

* M02. Operator-only selection of Postmark or Proton. Validate a single sender and fixed destinations. Test a draft without sending, bind confirmation to the operator, version, settings and credential generation. Preserve the active profile on failure. Reject stale or altered submissions.
* M03. Stage only standby credentials. Keep secrets in the API vault and out of requests, logs, receipts and client storage. Reject absent STARTTLS, invalid TLS identity and bad authentication. Test rotation and rollback with independent SMTP observations.
* M04. A test uses the saved profile and a fixed destination. Exercise a real OTP through the same transport. Prevent replay using durable action IDs. Count provider acceptance, rejection and uncertain submissions separately. A lost final acknowledgement cannot cause retry or fallback. Do not retain recipients or messages in statistics.
* M05. Run the operator and member journeys in the browser, including reload and localized controls. No production, remote SMTP or external test messages.

## Operator walkthrough

Use [the lab](LAB.md) with the latest migrations. In the operator account open Management → Mail. The local lab accepts only a single address ending in example.invalid. Use a disposable address such as login@example.invalid. Never put a real address, SMTP token, secret file or account password in this environment.

1. Keep Postmark selected to exercise the original local HTTP contract. Postmark uses the fixed sender and token source. Its review validates the fields without contacting the provider. The test button exercises the currently saved transport and sends one static, non-OTP message back to the saved sender.
2. Select Proton Mail SMTP and the sender address. This is also the login. Host, port, authentication method, callback destinations and TLS policy are fixed in the backend. The lab uses a different socket on its internal peer. Never expose a user-configurable relay URL.
3. Choose the standby slot, initially B. Importing replaces its stored encrypted value. The lab generates a new fake credential. The release importer would read `/run/secrets/smtp-B` or `/run/secrets/smtp-A` on the API side. It never writes secrets to the website. Do not mount credentials in the lab. Wait for the revision to advance and the slot to be ready.
4. Check connection. The operation performs a TLS upgrade, verifies the server, authenticates with the selected address and issues NOOP. It does not submit a message. The operator must explicitly accept the exact provider, address and slot. The API checks the proof and repeats authentication before saving. Changing a field, rotating a token or a concurrent save invalidates the plan. A failed check does not switch the saved profile.
5. Confirm the saved revision after reloading. Send a test if desired. Leave the old credential intact until verified. Restore the earlier slot and sender through another check and confirmation. To switch back to Postmark choose it explicitly, review and apply. This works even if neither SMTP token is usable. The system never switches provider automatically.
6. In a separate browser profile request an email login code for an invited synthetic member. Read the code using the lab terminal as described in [Identity and vault](IDENTITY-VAULT.md). The same rate limits apply to both transports. Test messages cannot be used for authentication.

## What the counters mean

The Mail panel shows cumulative attempts across both transports, including tests. **Accepted** means the receiver acknowledged submission. It cannot prove delivery to an inbox. **Rejected** records an explicit refusal. **Blocked** includes an unusable SMTP credential before submission. **Unconfirmed** covers pending submissions, failures without a clear response or interruption after committing the request. Do not automatically replay them. A user may start a fresh login subject to the existing limits. A test request commits its action ID and unknown status before network I/O. Repeating the same action ID cannot send again. A new click creates a new action. Administrative checks are separate from these counters.

Migration 013 adds two SMTP vault slots, a profile target and mail_attempts. Attempts record an opaque ID, profile version, provider, purpose, timestamp and outcome. They contain no recipient, body, code, secret or remote reply. The configuration history contains the sender address and must be kept private. The voice role cannot read the token values. No credential import modifies the provider account. A read failure before a database transaction commits can prevent a counter from being recorded. SMTP submission runs within a six-second deadline. There is no durable OTP resend job.

## Provider and release boundary

The lab peer creates a temporary certificate in memory and loads it through a temporary file. The sandbox API authenticates the certificate bytes with a domain-separated MAC using the disposable lab secret. Only this test root is trusted on the lab SMTP socket. Release SMTP uses public trust roots and the fixed Proton hostname. Neither mode permits cleartext authentication. This is an offline protocol check, with no delivery claim for Proton.

When separately authorized, provision a dedicated Proton SMTP token for an active custom-domain sender. Never reuse another application's token. Review access to the Sent folder and retention of login codes there. The [Proton guide](https://proton.me/support/smtp-submission) notes that these messages are stored in Sent and SMTP submission is not end-to-end encrypted. Before live use, qualify sender policy, abuse limits, operator access, token custody, message retention, delivery monitoring and recovery. No real address is enabled in the synthetic login endpoints. The release interlock remains in place. Never downgrade into a binary that silently ignores the saved transport.

## Verification

Application revision `0b2bc3dac65d94e606f9158db128925879793f28` on feature/server-prep. Follow [LAB](LAB.md) with a fresh guest and prepared assets. Windows x64, Rust 1.94.0, Linux musl sandbox, NIC-less QEMU with WHPX, PostgreSQL 17.12, Asterisk 22.9.0, SIPp and Chromium. Synthetic addresses only, fresh token generations and temporary certificates per run.

| Command or boundary | Result | Observation |
|---|---|---|
| python checks/run.py fast | PASS | [Fast results](evidence/smtp-fast.json). Formatter, clippy, unit tests, release build and 16 release refusals, SQL, regenerated types, Svelte diagnostics, lint, build and six viewport tests. |
| python checks/run.py identity browser faults | PASS | [VM results](evidence/smtp-vm.json). M02–M05, malformed configuration denial, downgrade and certificate refusal, wrong authentication, rotation, stale and altered proof, blocked corrupted token, OTP, rejection, lost final reply without retry, explicit rollback, browser and restore drills. |
| python3 checks/server_policy_test.py and python3 checks/server_prep.py check | PASS | Two policy tests and closed Compose policy validation. No installation. |
| python3 offline/compose.py test | PASS | Clean Git archive in disposable Alpine WSL2, Docker 29.9.3. Temporary loopback relay for registry downloads only. No default route in the running lab. Both media swaps detected, 100 positives, 33 concurrent triples, 200 foreign access denials. Return audio p50 0.480 s and p95 0.500 s. Disposable project removed. |
| Proton, real mailbox delivery and production rollout | BLOCKED | No credentials, real service tests or deployment authorized. L01 partial. L00, L02, L03 and L04 require separate approval. |

Initial negative runs are part of the record. The original implementation failed the new operator API check. The first SMTP credential fixture was shorter than the vault minimum, preventing authentication. Extended the synthetic fixture and kept the vault minimum. The login test then hit the expected five-send hourly cap. Confirmed five sends in SQL before advancing only the synthetic time window for the next scenario. Fixed an initial Svelte declaration order error before the green browser run.

An independent read-only Codex review identified the fixture length, a missing Postmark test-message branch, an unnecessary SMTP dependency during Postmark rollback, stale connection checks and missing credential-failure visibility. The VM exercises the corrected paths. The API now repeats the SMTP probe on activation, and a damaged token blocks the message without falling through to Postmark. No external model or provider accessed account data.
