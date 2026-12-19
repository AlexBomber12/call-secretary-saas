# Mailbox identity and provider secrets

Extension to v1.1 T02, T03, T08, T14 and T17. Synthetic lab only. No public mailbox, real keys or deployment.

E01. A new invited member can choose a six-digit mailbox code instead of Google. Use the existing pending session and transactional claim path. Subsequent sign-in needs no invitation. Do not join accounts by matching address, admit administrators or bypass suspension. Existing Google users keep Google sign-in.
E02. A code is valid for one request in the initiating browser, for five minutes and at most five guesses. Keep only a keyed verifier. Rate-limit sends and make start responses neutral. Recheck invitation and membership at verification. A fresh code invalidates its predecessor. Two simultaneous submissions can issue at most one session. Clear pending code state on isolated restore.
V01. Keep wrapping keys outside PostgreSQL. Separate voice and API decryption authority. Never put the secret value in browser requests, logs, audit or a configuration projection. Reject changed ciphertext and substitution between slots. Test with disposable material.
V02. Stage only an inactive provider credential. Require an operator, reject stale revisions, invalidate previews after replacement and activate using existing versioned controls. Roll back to the untouched slot as a new profile revision. Never replay a delivery on key change. Release must remain interlocked.

## Try it locally

Use [the isolated lab](LAB.md). In the site terminal started by `python3 offline/compose.py site`, keep the operator and member in separate browser profiles. From the synthetic operator account add an unused fixture line and create an invitation for a new address such as member@example.invalid. Give only the disposable invitation value to the member profile. On first sign-in enter it before choosing email. Enter the matching synthetic address. At the lab terminal enter `mail`, then the address. Type the displayed six digits in the same browser and claim the number. For later logins leave the invitation blank. The lab terminal is trusted and can inspect all synthetic test mail. Its in-memory peer retains at most 32 messages and has no public web route. Never use real email addresses or credentials.

The login endpoints accept the usual same-origin CSRF-protected requests. The start response is neutral even when suppressed. A separate HttpOnly challenge cookie binds verification to the browser. Resend at most once per minute and five times in a one-hour window. Five failed guesses consume the challenge. A successful verification consumes it before creating a fresh session. Registration still checks the invitation and inventory at claim. The mailbox issuer is separate from OIDC. No automatic account linking. Operators and existing Google identities must use their original login. Migration 008 requires distinct lowercased addresses. Reconcile pre-existing duplicates privately before any upgrade. Do not merge identities automatically.

The delivery sink is synthetic and fixed to the internal peer. A real mail service, sender verification, bounce handling, delivery monitoring and production abuse controls are pending. The release binary refuses startup. No credentials or message contents should appear in telemetry.

## Storage, rotation and recovery

Migration 009 separates slot metadata from encrypted provider values. There are two slots per provider for Google, Telegram, Responses and Realtime. PostgreSQL policies restrict the voice role to Realtime values and the API role to the other three. Only metadata and rotation requests cross the role boundary. The owner process seals the new material using ring AES-256-GCM with a fresh 96-bit nonce and authenticated context binding provider, slot and generation. No root key is stored in PostgreSQL. The lab launcher creates disposable, independent roots per role. The locked release file contract expects a different 32-byte root mounted read-only at /run/secrets/vault-root inside each role's own container. The import path reads /run/secrets/{target}-{slot} only inside the owner process. Neither the files nor a production secret manager were provisioned or exercised.

Use the [operator instructions](OPERATOR.md). Replacement is destructive for the standby value only. A pending or failed import cannot be selected. The background owner transaction checks the seal by opening it before committing. A successful local import proves storage only. Always verify provider acceptance separately before retiring an old credential. Switching back to the untouched slot requires another versioned save. Changing a provider key does not rotate a vault root or revoke a token at the provider. The API does not expose a raw key input. SIP passwords, OIDC client identifiers, webhook verification, control secrets and database passwords are outside these four slots.

On the isolated restore path, purge all challenges and sealed values, mark slots failed and keep accounts disabled. Do not reuse stale credentials or try automatic provider delivery. Recovery needs independent credential provisioning, identity checks and reconciliation before activation. Never downgrade to a binary that silently reads default credentials. Production key custodianship, disaster recovery and proof against rollback of both credential and generation remain open.

## Offline verification

Use the VM prerequisites in [LAB](LAB.md). `python checks/run.py identity` tests E01–E02 and V01–V02 in a new NIC-less guest. `python checks/run.py browser full` covers the localized website, terminal-independent synthetic mail sink, authenticated reload, standby replacement and 100 calls. `python checks/run.py mcp faults` exercises grants, accounting, ambiguous delivery, revocation and restores. `python checks/run.py fast` covers Rust, SQL, generated API types and the frontend. The initial email and vault probes failed on the missing endpoints. The first Chromium attempt found that Svelte had compiled the six-digit quantifier as a template expression. The rerun checks native validity and completed the same enrollment path.

## Results on 19 December 2026

Runtime revision 6add89434d3b563ab40dcf93a61d2e0303e92a27. Revision bb85c781f4f5f46675de98b8fc9ae02368101a89 adds the manual test mailbox reader and assertions. Later changes are documentation only.

| Probe | Result | Evidence |
|---|---|---|
| fast | PASS | [12 local probes](evidence/vault-fast.json) including the AEAD substitution and corruption test, release locks, migrations and frontend. Missing Rust cache files were recovered from locally held crate archives after checking Cargo.lock digests. |
| identity mcp faults | PASS | [Private VM runs](evidence/vault-identity-mcp-faults.json). Browser binding, competing submissions, invitation revocation, provider rotation and rollback for four targets, role restrictions, corruption refusal, scoped recovery, ambiguous Telegram receipt and two isolated restores with vault and mailbox suppression. |
| browser full | PASS | [Browser and load runs](evidence/vault-browser-full.json). Mailbox registration, persisted session, standby replacement, activation and active-slot protection. 100 valid calls, 33 overlapping triples, 200 cross-owner denials and a separate swapped-media control. All markers matched their owners. |
| identity after terminal helper | PASS | [Second identity run](evidence/vault-terminal.json), including member access denial and terminal lookup. |
| python3 checks/server_policy_test.py and python3 checks/server_prep.py check | PASS | Windows lacked the Docker CLI. Both checks passed on a clean archive in CSFamilyLab WSL. Resolved Compose also supplied distinct disposable wrapping keys to the two owner services only. This was configuration verification, not a new running Compose deployment. |
| Public email, provider issuance, production key custody, ChatGPT OAuth and live calls | BLOCKED | No live authorization or real materials. L01 partial, L00 through L04 remain open. |
