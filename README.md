# Call Secretary

Private, self-hosted AI call assistant for a 3-person family pilot. The website, operator panel, Rust backend and isolated voice sessions are implementation targets. This repository starts with the reviewed requirements and working rules. It contains no running service yet.

## Start here

1. Read [AGENTS.md](AGENTS.md) for engineering, isolation and evidence requirements.
2. Read [the implementation specification v1.1](docs/SPEC.md) and [the review decisions](docs/REVIEW.md).
3. Use [the Codex implementation prompt](CODEX-PROMPT.txt) to implement P0–P3 in this checkout.

## Acceptance

T01–T17 are pending implementation. Use real local PostgreSQL and Asterisk, a browser, synthetic calls and controlled provider substitutes. Keep the existing Python service separate. L00–L04 require independent live authorization. No carrier, payment, notification or deployment actions are authorized by this repository.
