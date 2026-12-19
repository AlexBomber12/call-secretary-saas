# Independent review and disposition

Reviewed input was the full 10-section specification v1.0, including T01–T16 and L01–L04, provided as text with normalized whitespace to Claude Opus 5.5 High and Google Gemini in separate fresh conversations. Original Markdown SHA-256 is dd57403d9810619e65406ad81c45174da5d7ddfddca942a7df23892618e399fd. The reviewers received the same brief and no repository credentials. They reviewed requirements, not code execution. Version 1.1 integrates the following dispositions. Neither reviewer has approved the edited version.

| Finding | Source | Disposition and evidence required |
|---|---|---|
| An OIDC callback could leave an orphan account or reuse an address with a new subject | Gemini | Pending-only session, atomic claim, issuer and subject identity. Interrupt and replay T02–T03. |
| FORCE RLS needs a path to resolve context before a workspace is known | Both | Narrow entry operations, no-login owners, restricted privileges, negative catalog and live role checks in P1 T06. No broad bypass. |
| Shared provider IP and stripped Contact may collapse multiple lines | Claude | Accept risk. Reject mandatory real traffic before P2. Simulate both outcomes offline, require L00 before live multi-user service. |
| DTMF ownership and loss were unspecified | Both | T04/T12 require a neutral pending path, digest, rate limit, expiry and fresh confirmations. Actual gateway delivery requires L00/L02. |
| Database fencing cannot terminate remote audio on lease loss | Claude | Local monotonic cutoff and blocked slots under uncertainty. T07 separates a partition from a frozen process. |
| A stalled pre-bridge dependency can cause silence and erase evidence | Both | Gateway-owned deadline and redacted spool. T10 measures from answer, checks a stalled peer, dedupe and ownership. Mid-call playback stays conditional. |
| Reserve can disappear on crash or omit summary charges | Both | Charge bounded model units plus summary attempts. Hold unknown amounts until reconciliation. T11. Duration alone is insufficient. |
| Old backups resurrect removed content and delivery authority | Both | Isolated restoration, independent suppression history, disabled delivery and token invalidation. T01/T14 inspect restored data, not only ciphertext. |
| Synthetic peer might pass when media is swapped | Claude | T05 independent PCM markers and negative control. T17 checks release startup and isolation independently. |
| Milestone dependency and rollback evidence | Both | P1 covers verification, RLS and basic capture. Full T08 in P2. Separate approved smoke tests and first-line rollback before expansion. |

The apparent broken P0 table row reported by Gemini was a text-transfer formatting artifact. The original source row is intact. Protocol support does not prove carrier behavior. No claim is made about real DTMF, headers, channel counts, provider spend, availability or timing.

Verification principles were adapted from the [MegaRAID Dashboard engineering verification section](https://github.com/AlexBomber12/megaraid-dashboard/blob/0b1cb351b82de0332364c62f0e4eaa2754f7a40e/AGENTS.md#engineering-verification). Hardware-specific workflows and project-specific coverage thresholds are intentionally excluded. Technical references are listed in [the specification](SPEC.md).
