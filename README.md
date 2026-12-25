# Call Secretary

Multi-tenant AI call assistant. The first pilot has three invited users. See [SaaS specification v2.1](docs/SPEC-v2.1.md) for the target product and [v1.1](docs/SPEC.md) for the existing lab contract. The owner changed the repository to public after the initial design. Registration and all application data remain private. This branch runs a synthetic lab only. Live startup is interlocked.

Start with [the setup and operator guide](docs/LAB.md) and [verification results](docs/EVIDENCE.md). The web client uses [OpenAPI v1](openapi.json). The original specification and review are preserved as the baseline.

The [private website and administration profile](docs/RUNTIME.md#private-website-and-administration) uses calls.alexbomber.com inside an isolated network. It does not publish a host port or enable calls.

Milano Cinema II keeps the original local film. Its four-frame example is illustrative. Choose **Sign in** to open /login for Google or email where configured, and expand the invitation field only for enrollment. Open an inbox item to read its summary and explicitly linked tasks. The caller and transcript stay collapsed when switching items. On a phone, use the back button in the letter to return to the list. A follow-up starts with a blank destination. In the operator area the attention links open the relevant sections without applying changes.

See the [public pages and Stripe readiness checklist](docs/STRIPE-READINESS.md) before publishing notices or considering paid access.

For the closed release rehearsal see [SERVER preparation](docs/SERVER.md). It uses empty databases, an unregistered gateway and a site with sign-in disabled.

See the [internal pilot profile](docs/v2/PILOT-PROFILE.md) for line-free membership, shared outbound identity, follow-up drafts and admission headroom.

For the operator panel, member-authorized AI access and signed local events see the [operator guide](docs/OPERATOR.md), [MCP guide](docs/MCP.md) and [regression record](docs/AI-CHECKS.md).

See [pilot checks and limitations](docs/PILOT-CLOSEOUT.md) for the personal OAuth connection, measured usage, invoice review, login email transport and locked installation rehearsal.

See [member and operator scenarios](docs/SCENARIOS.md) for what works offline and what remains before pilot use. [Provider control checks](docs/CONTROL-CHECKS.md) cover key selection, pause, SIP drafts and tariffs.

For the synthetic mailbox, code login, role-specific encrypted storage and key rotation see [Identity and vault](docs/IDENTITY-VAULT.md). [Mail controls](docs/SMTP.md) cover Proton SMTP with STARTTLS, test submission and rollback to Postmark. No live email transport is enabled.

See [Asterisk operations](docs/ASTERISK.md) for the operator-controlled registration rehearsal, rollback and failure handling. Only an internal synthetic SIP peer is eligible.

## Start here

1. Read [AGENTS.md](AGENTS.md) for engineering, isolation and evidence requirements.
2. Read [the implementation specification v1.1](docs/SPEC.md) and [the review decisions](docs/REVIEW.md).
3. Use [the Codex implementation prompt](CODEX-PROMPT.txt) to implement P0–P3 in this checkout.

## Acceptance

See the evidence report for the individual T01–T17 gates. Use real local PostgreSQL and Asterisk, a browser, synthetic calls and controlled provider substitutes. Keep the existing Python service separate. L00–L04 require independent live authorization. No carrier, payment, notification or deployment actions are authorized by this repository.
