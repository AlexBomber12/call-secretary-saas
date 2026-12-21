# Local synthetic lab

No live inputs. Start at the repository root. Do not mount another checkout, a credential directory or existing data. The Python service is outside this tree. Every VM starts from a blank RAM filesystem without a network adapter. Its only addresses are loopback and an RFC 5737 dummy address on loopback. Asterisk, PostgreSQL, SIPp and both Rust binaries are real. Google-shaped OIDC with disposable RSA keys, Realtime, summaries and Bot API responses come from offline/peer.py. No external delivery exists in this build.

## Product voice regression

Use a clean checkout after the connected preparation below. With LAB_CACHE outside
the tree and an offline Rust toolchain, run `python3 checks/product_gate.py`.
Use ACCEL=kvm on Linux or whpx on a supported Windows test host.
The runner rebuilds the sandbox binaries once, records revision and hashes,
and checks quality, paired, quick and faults in separate NIC-less guests.
Missing controls, dirty sources, changed binaries or a failed guest stop the run.
For troubleshooting run `python3 offline/vm/run.py quality` (or the failed
suite) against the same binaries. Do not mix diagnostics with evidence.

The gate uses the default Rust secretary and product request builders. Scripted
provider replies and acoustic matching prove plumbing, not conversational skill.
The paired suite checks twelve controlled Russian and Italian interactions including
the private report and isolated delivery sink. Quick covers a synthetic MCP client,
the delegated task and its callback. This is not a real ChatGPT client test.
See [acceptance and operator notes](v2/PRODUCT-VOICE.md).

## Connected preparation

Use a development workstation with Git, Rust 1.94.0, Node 24 or 26, Python 3.12+, Linux x86-64 build tools, musl-tools, QEMU x86 system and a local Docker Engine with Compose. The lock files pin Cargo, npm and VM assets. Downloads require access to their public mirrors, separately from test execution. Missing pinned Alpine files require a verified matching mirror or a reviewed lock update. Keep LAB_CACHE private and outside the checkout.

```sh
export LAB_CACHE="$(mktemp -d)"
rustup target add x86_64-unknown-linux-musl
cargo fetch --locked
npm ci --prefix web --no-audit
(cd web && npx --no-install playwright install chromium)
python3 offline/vm/fetch.py --browser
```

## Verification

See [offline voice lab](v2/VOICE-LAB.md) for the isolated remote audio and blind observation workflows.

```sh
python3 checks/test_matrix.py
python3 checks/matrix.py
python3 checks/run.py fast
cargo build --offline --locked --target x86_64-unknown-linux-musl --features sandbox
export ACCEL=kvm
python3 checks/run.py vm
```

Set ACCEL to whpx for Windows or use tcg for emulation. The time-sensitive assertions need adequate CPU. QEMU selects a 4 GiB guest with two CPUs. Set QEMU to the absolute binary path if necessary. With installed Chrome set BROWSER_PATH to the executable. checks/run.py writes a redacted JSON summary below .run/<git revision>/. Run individual suites with python3 offline/vm/run.py quality, sip, identity, mcp, quick, browser, faults, limits or full. The limits suite waits five real minutes. Each mode reconstructs its initramfs from the cache. Use one mode per invocation. VM diagnostics are optional and for synthetic fixtures only. Do not publish raw process logs. The fast SQL probe uses PGlite. The VM uses PostgreSQL 17 with runtime roles and starts with offline/seed.sql. checks/reference.py accepts a path to the read-only pinned legacy Git checkout. Run with python3 -I -B and use audioop-lts on Python 3.13 or later. It reads only the pinned audio module and transport, runs 20 in-memory windows and never opens a legacy store.

The matrix prints the test IDs, suites and requirements. After preparation use `python3 checks/matrix.py --run T14` to execute one gate, or `python3 checks/matrix.py --run --legacy "$LEGACY_PATH"` to run all suites once each on a Linux host with local Docker, the prepared reference image and VM assets. The runner propagates failures and marks a missing reference argument BLOCKED. Suite results still require inspection of the specific assertions. Avoid concurrent compiler workloads during media tests. One VM run stopped on an unverified DTMF challenge under concurrent load. Retain all failed attempts separately and never count incomplete calls.

### Windows build used in development

Use a temporary CARGO_HOME, RUSTUP_HOME and an ASCII CARGO_TARGET_DIR outside the checkout. The GNU linker rejected the original Cyrillic target directory. The host toolchain was x86_64-pc-windows-gnu with MinGW. For Linux cross compilation use rust-lld on PATH under the host toolchain lib/rustlib/x86_64-pc-windows-gnu/bin. Set CARGO_TARGET_X86_64_UNKNOWN_LINUX_MUSL_LINKER to rust-lld, CC_x86_64_unknown_linux_musl to a wrapper for Zig 0.14.1 cc -target x86_64-linux-musl that removes cc-rs's extra --target argument, and AR_x86_64_unknown_linux_musl to a wrapper for zig ar. Do not install a system service for the VM.

## Compose

Run `python3 offline/compose.py test` for a disposable three-user load run, or `python3 offline/compose.py site` for interactive enrollment. Running these commands builds local images, generates a unique project and random credentials, starts a private network and destroys only this project's disposable volumes at exit. The web port binds to 127.0.0.1:8443. The certificate is temporary and self-signed. Use a disposable browser profile. Never disable certificate checks globally. There is no SIP registration. The synthetic caller shares the gateway network namespace. The internal web origin is https://localhost:8443. If the engine cannot publish a port on an internal network keep the network isolated. Use the VM browser suite instead. Do not add a public network to a synthetic service.

Use a local Linux Engine for interactive mode. Docker Desktop may put the private bridge outside the host network namespace. The launcher binds only a loopback TCP relay, checks the page using the exact temporary certificate and forwards encrypted bytes to nginx on the private bridge. No container publishes a port. A missing route fails the launcher. Keep the network private.

On this workstation the test engine lives in a separate Alpine WSL2 distribution named CSFamilyLab. Ubuntu-24.04 remains the default. To restart the lab after shutdown, run `wsl -d CSFamilyLab --exec dockerd --host unix:///var/run/docker.sock` in a dedicated terminal. In another terminal open `wsl -d CSFamilyLab` from the project root and run the Linux commands. End the dedicated engine with Ctrl+C when finished. Do not start a second engine if one is already running. A clean source test can use a temporary Git archive.

```sh
lab=$(mktemp -d)
git -c safe.directory="$PWD" archive HEAD | tar -xf - -C "$lab"
(cd "$lab" && python3 offline/compose.py test)
(cd "$lab" && echo quit | python3 offline/compose.py site)
```

## Paired legacy comparison

Build an empty local reference environment with no source in the build context. Pass a read-only Git checkout containing the pinned object as the sole argument. Use an absolute path visible in the Linux environment.

```sh
docker --context default build -t family-reference:offline - < offline/reference.Dockerfile
python3 offline/reference.py "$LEGACY_PATH"
```

The launcher reads eight Python modules with git show, streams a tar archive in memory into a disposable container with no network adapter, uses an empty synthetic SQLite directory and discards it at exit. No existing database, configuration, customer, recording or token is read. The fixture supplies matched synthetic routes and answers, bypassing legacy daemon startup and vendor clients. The pinned controller still permits only a single active call. Each fixture uses the same SIP caller, tone, synthetic speech, first non-silent RTP observation and exact return bin as the first 20 positives of the new service. Compare the lower median and nearest-rank p95 separately. A sequential baseline on another Asterisk version does not establish a performance improvement.

## User walkthrough

1. Open the local site. Choose Russian, Italian or English. In a separate profile sign in as synthetic operator u0. Add +390600001 with ingress line1 and reference sim1. Likewise use endings 2 and 3. Only preconfigured endpoints work. Invite u1@example.invalid. Copy the invitation once. Treat it as sensitive.
2. In another profile enter the code, select u1 and claim the number. If capacity is exhausted the invitation stays unused. In settings select name, greeting, voice, spoken language, summary language and retention. Return to the inbox.
3. Issue a challenge. Use only a local test leg. In the interactive lab type verify at the local launcher prompt, select the synthetic line and enter the digits at the hidden prompt. Type call to send a spoken fixture after activation. Type quit to dispose of the lab. Refresh and confirm. Repeat with a fresh code for the witnessed forwarding step. No carrier forwarding occurs. Direct dialing cannot prove SIM ownership. After three mistakes or five minutes request a replacement. A missing DTMF path stays pending.
4. Skip Telegram or pair a controlled private bot update using the local sink as in checks/journey.py. The release guard prevents real pairing. Default alerts contain a short reference and link. A full summary requires explicit consent. Revoking delivery cannot recall a copy already accepted by a provider.
5. Search, open, export the current page or delete a message. Audio is streamed only. The local peer recognizes synthetic markers and echoes the waveform. It cannot evaluate natural language quality. Stop new calls by disabling the assistant. Disconnect quarantines the DID. Cancel forwarding with the carrier and verify cancellation before operator clearance. Do not dial carrier commands in this lab.

## Operator controls

Use the operator tab for invitations, inventory, suspension and redacted metrics. The seeded identity is synthetic. A clean separate installation would require a local migrator to bind the first verified issuer, subject and address explicitly with offline/operator.sql. It never grants a workspace. Never enable the demo issuer on a live origin. A missing registration timestamp is unknown. A credential reference is an opaque inventory label, never a password. For failed jobs, inspect counts and canonical website messages. A blocked or unknown delivery must not be replayed blindly. At 429 only, an explicit provider delay can schedule a bounded retry. A lost acknowledgement or expired running job remains unknown.

For rollback in the lab run the faults suite. It suspends one line, proves admission denial, restores its previous local route, verifies a new message, exercises quarantine and checks a new tenant has no inherited history. A production rollback would require the original, separately verified gateway target and a drained line. Keep all other routes unchanged. Never roll back data by replacing a binary.

Restore only into a new isolated instance with all applications stopped. checks/restore.py demonstrates encrypted snapshots in memory and independent ledger replay against two isolated databases. No path in the drill enables accounts or replays work. Invalidate tokens, quarantine bindings, lines and jobs, and keep unresolved holds. If the watermark, deletion history or owner mapping is missing, keep the copy offline. The API is a single writer for privacy changes. It syncs the event and size marker to the ledger volume, syncs its directory and waits for a receipt from a second PostgreSQL cluster before committing the change. The receipt contains offsets and SHA-256 digests, with append-only privileges. Keep this cluster outside the application backup. The writer checks its in-memory head while running and compares the complete prefix before opening the API. A mismatch, incomplete rename, failed receipt or 16 MiB limit requires operator investigation. Preserve both sides and keep ingress and workers stopped. Do not truncate to the last matching event or create an empty witness. Restore refuses database connections from runtime roles and suppresses all restored authority, including transitions whose exact target state cannot be reconstructed. Inspect ownership, holds, delivery and revocations separately before any manual clearance. Offline clusters use independent volumes on a shared host. Simultaneous rollback of all durable copies across a restart cannot be detected locally. Before a pilot place the witness in an independent protected failure domain. Expire snapshots before their suppression records. No externally usable archive key is generated by the drill.

All live gates L00, L01, L02, L03 and L04 are pending separate authorization. After closing offline gaps the next SERVER step is an approved read-only L01 inventory of versions, routes, port ownership, backup policy and registration freshness. Require separate approval for every subsequent live integration. L00 carrier qualification precedes expansion. Rehearse L04 on the L02 route before L03.

## Repository navigation

Graphify 0.9.122 is installed at project scope for Codex. With uv, run `uvx --from "graphifyy[sql]==0.9.122" graphify update .` to recreate the ignored graph with SQL parsing. The development run used the installed CLI plus tree-sitter-sql 0.3.13 in the local ignored .run directory. Query the graph with `graphify query "How do synthetic tests verify workspace isolation?"`. This is local structural indexing. No paid semantic labeling is needed.
