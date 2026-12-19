# Call Secretary engineering rules

## Scope and authority

Work in AlexBomber12/call-secretary-saas, private, base branch main. Verify origin, branch and working tree first. Preserve unrelated work. Use topic branches and reviewable changes. Never force-push shared history. The legacy AlexBomber12/call-secretary repository is read-only. Read [the specification](docs/SPEC.md) and [review decisions](docs/REVIEW.md) before changing contracts. Keep source, technical documentation and implementation prompts in English. Report outcomes to the owner in Russian.

The authorized implementation scope is P0–P3 in an isolated environment. No live SIP registrations, carrier commands, production data or secret access, external notifications, paid API calls, DNS changes, image publishing, deployments or service restarts on live hosts without specific authorization. L01 → L00 → L02 → L03 with L04 rehearsed before expansion is a separate operator workflow. For live commands name the target host and run directly there. Future image namespace is ghcr.io/alexbomber12. Never publish this repository or embed personal data in fixtures.

## Define the outcome before implementation

For consequential work state the user-visible goal, acceptance IDs, independent oracle, invariants, failure cases and forbidden side effects. Trace them to the product contract, user need, provider specification or independently constructed examples. Neither existing code nor its tests define correct behavior. Identify affected components, compatibility, data migration, operational limits and rollback. Keep the design proportional to 3 users. Explain material trade-offs before choosing irreversible changes.

## Engineering verification

1. Use focused unit tests for deterministic logic such as DID normalization, state transitions, frame decoding, permissions, timeouts, accounting and retry classification. No test-per-function quota. Maintain established CI gates. Do not equate coverage, a passing build or model review with acceptance.
2. Reproduce relevant defects before fixing when feasible. Preserve minimized synthetic incident fixtures. Replay afterward and check neighboring failure paths. Never weaken assertions, change expected values to mirror output, skip tests, hide errors or discard flaky runs for a green build. Explain contract changes independently and update specification and tests together.
3. Prove sandbox isolation before migrations, concurrency, failures, restore or notification tests. Use fresh Compose projects, test databases, separate sockets, volumes, networks and credentials. Reject production mounts, inherited secrets and external routes. Deny external egress during execution. Pre-fetch pinned dependencies separately. Verify that only controlled local sinks receive requests. Restore and clean up only disposable resources owned by the run.
4. For consequential state-changing operations such as bulk assignment, purge, reconciliation and recovery, use a side-effect-free plan or dry run when applicable. Compare planned identities, counts, versions and denials against real execution on an isolated copy. Assert zero writes, dispatches, secrets or provider side effects during planning. Recheck preconditions on apply and reject stale plans. Test the actual operation and rollback separately. Avoid duplicate validation paths and generic flags without a demonstrated need.
5. Exercise actual components together. Use PostgreSQL migrations with real restrictive roles, real Asterisk and SIPp, actual Rust processes and browser journeys through the built UI. Substitute external boundaries only, including OIDC, carrier, AI and Telegram. Keep fast checks, integration and E2E independently runnable. An HTTP stub alone cannot prove telephony, and a synthetic model cannot establish real language quality.
6. For probabilistic behavior define expected properties, allowed variation and prohibited disclosures or actions. Use language and interruption scenarios. Validate end effects, ownership, completeness and failure handling rather than exact prose. Report per-case failures and sample sizes. Do not place real call content in prompts or evidence.
7. Challenge high-risk tests with plausible injected defects. For T05 derive the oracle from the caller leg independently of application metadata. Demonstrate that swapped streams fail before accepting the positive run. Verify state after retries, overlap, deadlines, partial failure, cancellation, stale jobs, restart, backup restore and idempotent replay. Include bounded resource and cost checks.
8. For consequential changes obtain an independent strong-model or fresh-context review when available within the authorized data boundary. Supply requirements, architecture, diff, tests and actual evidence. Ask the reviewer to challenge assumptions and identify regressions and missing failure modes. Never share private data, credentials or repository contents externally without authorization. If independent review is unavailable, perform a separate adversarial pass and disclose reduced independence. Validate each finding against code, authoritative sources or experiments. Record scope, decisions and open risks. Reviews supplement execution.
9. Verify observable behavior after execution. Inspect database state, logs, metrics, errors, queues, consumer-visible results and forbidden effects. Monitor active sessions, fallback latency, lease expiry, blocked slots, unconfirmed spend, failed delivery, oldest pending job and isolation denials using redacted low-cardinality metrics. Test at least one alert path against a local sink and verify recovery clears it. No plaintext transcripts, DTMF, full caller identifiers, credentials or invitation links in logs, screenshots or CI artifacts.
10. Before completion rerun affected checks on the final revision. Run the full T01–T17 matrix before claiming P3. Document exact commands, revision, environment, seed, counts, timings, evidence locations and PASS, FAIL or BLOCKED per applicable ID. Identify skipped or unexecuted live checks separately. Keep verified outcomes, assumptions, inferences and remaining unknowns distinct. A blocked gate remains open. Continue independent work.

## Invariants for every change

- No owner fallback. Authorize from verified identity and immutable assignment. Reject conflicting routes before payment. Caller speech and model output are untrusted.
- No real audio persisted. No arbitrary model actions. Operator access excludes other users' content, including indirect paths through jobs, exports and errors.
- No unscoped private access. Use transaction-local scope, least privilege and composite ownership constraints. Test through a reused connection.
- No stale lease can commit, release another session or resume a disconnected route. No blind resend or reassignment after restore. A binary rollback does not restore PostgreSQL.
- Prefer the smallest design that meets the contract. Keep user-facing behavior, docs, API and acceptance evidence synchronized. Record genuine unknowns without inventing success.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- Dirty graphify-out/ files are expected after hooks or incremental updates; dirty graph files are not a reason to skip graphify. Only skip graphify if the task is about stale or incorrect graph output, or the user explicitly says not to use it.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
