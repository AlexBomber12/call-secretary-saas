# Offline acceptance record

19 December 2026. Source revision 347fdc2c3031095e789114f5cee4c0a2fe00264f on feature/family-beta, based on cdd92284c72f35869f05adf37893b44afe608cc4. The handoff commit adds documentation and evidence only. Public visibility was verified by an anonymous GitHub API read. The implementation is local. No push, remote CI run, image publication or deployment.

## Reproduction

Follow [LAB](LAB.md). Tested on Windows x64, GNU Rust 1.94.0, Node 26.13.1, Python 3.14.10 and QEMU 11.2 with WHPX. Guest kernel from Alpine 3.22, userspace from 3.24, PostgreSQL 17.12, Asterisk 22.9.0, SIPp 3.7.7 and Chromium headless. Runs use an empty RAM disk, two virtual CPUs, a 4 GiB limit and no NIC. The only application traffic goes through loopback. A preflight rejects unexpected network interfaces and checks a documentation-only canary address. Secrets, session IDs, challenge digits, RSA test keys and gateway UUIDs use fresh entropy. The deterministic positive seed is marker 0 through 99, grouped by index modulo three. Test identities use example.invalid. No account data or credentials are required.

| Command from the repository root | Evidence |
|---|---|
| python checks/run.py fast | fmt, warning-denied clippy, tests, release startup probes, SQL, generated API type drift, Svelte diagnostics, formatting, build and the six viewport cases |
| python offline/vm/run.py browser | Local TLS origin, signed OIDC, enrollment, reload, DTMF, unlinked Telegram, private search, transcript and disconnect |
| python offline/vm/run.py full | Marker oracle, concurrency, ledger totals and rendered inboxes |
| python offline/vm/run.py faults | Privilege, timing, delivery, recovery, rollback and restore drills |
| python offline/vm/run.py limits | Real monotonic idle and duration cutoffs without accelerated time |
| python -I -B checks/reference.py LEGACY_PATH AUDIOOP_PATH | Matched transport baseline only. Pin read with git show. |
| docker-compose --profile checks -p familyprobe -f compose.yaml config --quiet | Standalone Compose 5.8.1 accepted the file with disposable variables. The engine is absent. |

The [fast summary](evidence/fast.json), [load run](evidence/full.txt), [browser journey](evidence/browser.txt), [fault drills](evidence/faults.txt) and [time limits](evidence/limits.txt) contain only redacted outputs. The [failed repetition](evidence/earlier-failed-repeat.json) is retained separately. The five-minute limits VM was packed before the final test-only crossing counter and nginx restart changes. Its Rust binaries and limits probe are unchanged. The final source revision was used for the load, browser, faults and fast suites.

## Results by contract

PASS applies only to the stated synthetic exercise. FAIL means an observed failure or an unmet implementation criterion. BLOCKED means missing execution infrastructure or evidence. The full P3 release gate remains open.

| ID | Result | Observation and limits |
|---|---|---|
| T01 | BLOCKED | Fast checks passed, five focused Rust tests, no Svelte errors or warnings, six viewport tests, PostgreSQL migration from empty, PGlite 001 fixture upgraded through 004, two isolated restores. No Docker Engine or WSL on this desktop. The VM runs the real components but cannot certify Compose startup or remote CI. |
| T02 | PASS | Real RSA-signed synthetic provider. Invalid iss, aud, signature, nonce, exp, address verification, state and replacement subject rejected. Callback replay, CSRF, expired claim, wrong address, interrupted signup, account resumption, operator denial and logout exercised. |
| T03 | PASS | Two clients raced for line three. One 200 and one 409. No fourth account, losing invite preserved, replay denied. |
| T04 | PASS | Six RFC 4733 confirmations via Asterisk and AudioSocket. No pending inbox content. Additional lockout, expiry, replacement, missing digits and replay probes. Unknown route x20, contradictory destination, missing caller and repeated UUID covered. The second call exercises the attestation path only. |
| T05 | PASS | [Full run](evidence/full.txt) measured 0.500 s median and 0.520 s p95 from SIP answer to first non-silent return on the caller leg, including a deliberate 340 ms of fixture silence. Two intentionally swapped media responses must both be rejected before the positives. One initial call and two controls are excluded from 100. Exactly 33 overlapping triples verified from SQL timestamps and one sequential call. Every positive checked against its initiating leg, returned PCM, private assistant, summary, ordered transcript, rendered inbox, captured destination and scoped usage. Zero observed crossovers in positives. Two foreign GET denials per record and operator denial. Excess admission tested separately. |
| T06 | PASS | checks/roles.sql reuses a single server session under restricted roles. Commit, rollback, exception, missing scope, cross-tenant FK, writes, membership and function execution tested. PGlite and HTTP probes also cover search, export and operator projections. This assumes trusted application code setting local scope. |
| T07 | PASS | C expired with A and B active, stale CAS affected zero rows. SIGSTOP plus expired lease retained a blocked slot. Disconnecting only cs_voice from PostgreSQL closed both media and model at about 10 s, before 15 s. Uncertain holds remain blocked. Manual release in the fixture only followed confirmed process death. |
| T08 | PASS | API stopped before summary, revoked and rebound during delayed summary, no reroute. Captured request followed by HTTP 502 and separate killed worker after acceptance retained one website report, unknown job and no blind retry. Only a definite throttle response is automatically retried, at most four attempts. |
| T09 | PASS | Disconnect, quarantine, denied clearance without explicit cancellation and fresh pending assignment. New owner could see neither previous history nor delivery authority. |
| T10 | PASS | Real stalled voice control and stopped voice each gave local audible response below 3 s. DB offline denied admission. Mid-stream kill gave no fallback sound and the result was interrupted. Gateway event replay across reassignment was deduplicated. A delayed synthetic Realtime handshake ended partial. Restarting nginx during RTP preserved the call. See browser and faults logs. |
| T11 | PASS | Synthetic 341 micro-unit envelope only. One winner at remaining capacity, unique source entries, unknown summary after kill fully held across restart, no second reservation. Real-time idle and duration cutoffs were 20.007 s and 300.009 s. Missing configuration locks release builds. No inference about actual provider billing. |
| T12 | PASS | One-byte fragmented transport test, invalid lengths, expired metadata, duplicate UUID, barge-in, bounded output overflow, hangup and caller-leg pacing. No raw audio stored. Synthetic fallback generated locally. |
| T13 | PASS | Playwright landing checks at 360 and 1280 for RU, IT and EN, plus Chromium through the built site. Full signup and disconnect in Russian. Accessible label and horizontal overflow checks passed. No independent screen-reader audit or complete Italian and English journey. |
| T14 | FAIL | AES-GCM snapshots before and after purge, old-token invalidation, quarantined jobs, suppression replay, missing tail, retention and plaintext scans passed inside the VM. The ledger and its watermark share a host and cannot detect joint rollback. No independent production failure domain or external archive lifecycle. |
| T15 | PASS | Empty inventory, disabled account, revoked session, invalid and replayed bot updates, HTML-like message text and injected function call tested. No tools, destination change, markup mode or access to other histories. No test of a live model's language behaviour. |
| T16 | BLOCKED | One local route suspended and restored with a verified message in about 2.2 s. The pinned SipAudio read/write path preserved all 20 matched 100 ms marker windows, median paced loop about 158 ms. The new path includes SIP setup and the synthetic peer. These are different measurement points. No comparable installed service, real transcripts or paired end-to-end legacy model baseline. |
| T17 | PASS | 16 release startup refusals, before listener or connection setup. All non-sandbox runtime starts are interlocked, including legitimate ones. Guest NIC absence, failed egress canary, isolated credentials, fresh filesystems and internal sinks were exercised. Docker-level enforcement awaits T01. |

## Interpretation and earlier failures

The SIP caller generates an audible deterministic speech sample plus a frequency marker. The peer decodes samples after the actual Asterisk PCMU conversion and Rust resampling. It has no caller fixture ID. Returned audio is checked independently at the caller. The trial verifies transport and ownership. It cannot verify speech recognition, real answering quality or PSTN forwarding. A swapped negative control intentionally contaminates only the throwaway synthetic trial. Its two records never count as valid calls.

Preserved failure history includes the initial missing crate and schema, a claim replay status mismatch, lack of DTMF support in the 20.11.1 dialplan app, bracketed SIP URIs, delayed BYE response mistaken for an INVITE answer, partial initial tone windows, an expired request admitted after a frozen worker resumed, a missing nginx PID directory, non-bubbling browser events and an overescaped browser regex. After a successful 100-call run, a repeat on 8b757a4 stopped between the initial delivery and swapped-control success. The summary did not retain the failing assertion, so the exact cause is unknown. Adjacent crossing counts had overlapping tolerance. The revised check closes the waveform period and requires exact bin equality on both legs. No failures are counted as passes.

Fresh-context Codex review identified stale utterance insertion, missing recovery jobs, excessive voice role access, truncation being treated as success and an in-flight spool race. Changes use row locks and fencing, a transactional recovery job, narrower column grants, EOF boundary checks and delayed spool replay. The review was read-only. No external model received the repository.

## Open implementation boundaries

The Rust Google, Realtime, Responses and Telegram request code shares wire contracts with local peers. No live provider endpoint was contacted. The non-sandbox guard refuses startup until verified carrier routing and enforceable per-model cost inputs exist. Acknowledgements are conservative. Unknown work needs manual investigation. No live registration, prepaid balance enforcement, real registration freshness, external ledger replication, automatic release of blocked sessions or verified carrier instructions are provided. The gateway profile is synthetic and uses separate source ports, contexts and matching request identities. Never treat these ports as Ehiweb account evidence. Health counters and the local alert probe are limited. Some operator status text remains technical. Quarantine clearance and administrative reasons need a stronger operational review before live use.

L00, L01, L02, L03 and L04 are all pending separate authorization. No production service was queried.
