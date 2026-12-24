# SERVER preparation, stage 1

For the separately selectable private registration console, see [Operator runtime](RUNTIME.md). The default closed rehearsal below is unchanged.

This is a closed release rehearsal for a disposable Linux Docker Engine. No live installation is authorized. The current gateway remains the only registration owner. Never attach a second gateway to its network, socket or volumes. No prior call history is imported.

## What this build proves

* The separate Dockerfile pins base images by digest and builds the two Rust binaries with the locked dependency graph and no sandbox feature. API and voice must both exit with the release interlock. They are one-shot probes, not healthy application services. Removing a guard is not an activation procedure.
* A fresh PostgreSQL 17 cluster receives migrations only. No account, line, invite or call is seeded. The application roles cannot log in. A second cluster holds only the receipt schema and its writer is disabled. Credentials for database initialization are generated per run. Both clusters are disposable and share a physical host.
* The nginx container serves a multilingual closed page. No invitation input or sign-in requests. API and OIDC paths fail with HTTP 503. It has no published host port, DNS record, public origin, certificate or tunnel. A 204 from /healthz only establishes that nginx can respond.
* Asterisk runs without transports, endpoints, credentials or registrations. The default dialplan rejects calls. CDR, CEL, AMI and HTTP are disabled. The isolated network can cause PJSIP to log the absence of a local resolver and fall back to system resolution. Do not configure carrier DNS for this drill.
* Internal networks separate the web edge, database, receipt service and media. The probe rejects Compose networks with IPv6 enabled before building. It checks both IPv4 and IPv6 default routes in each running service, allowing the Linux IPv6 reject entry on loopback. These checks do not establish host firewall policy or exclude more specific routes. No production mounts, carrier network, bot, external identity provider or model are used. Build dependency downloads still require access to public mirrors.

## Rehearse locally

Use a trusted checkout on a disposable Linux workstation or WSL2 lab, with Docker Engine, system-installed Compose and buildx, and Python 3.12+. Do not run these commands on SERVER. Use [LAB.md](LAB.md) for fast-suite and browser prerequisites. The launcher uses a temporary Docker client configuration and a random project. It ignores inherited application secrets and Docker client proxy configuration. Use a clean archive to exclude untracked local files.

```sh
lab=$(mktemp -d)
git archive HEAD | tar -xf - -C "$lab"
cd "$lab"
python3 checks/server_policy_test.py
python3 checks/server_prep.py check
python3 checks/server_prep.py test
```

The check command only resolves and checks Compose policy. The test command builds locally, starts databases, gateway and static site, probes the release binaries and removes its own project. It verifies that no project containers, networks or volumes remain. Image layers may remain in the local build cache. An interrupted cleanup needs inspection of that exact project's labels before manual removal. Never prune the host.

To test the closed page in a browser with the rehearsal content security policy, run these from the checkout with frontend dependencies installed.

```sh
(cd web && VITE_SERVER_PREP=1 npm run build && npx --no-install playwright test -c prep.config.ts)
python3 checks/run.py fast
```

The fast suite rebuilds the normal synthetic site. No live rollback is involved in this stage. The previous lab remains available through its separate Compose launcher.

## Evidence, 19 December 2026

Verified local source 27820dd346e6b806b50c82b44ef2d6812354c86a. This evidence supplements the earlier [family beta results](EVIDENCE.md) and covers the affected suites. Hosted CI and a new full T01–T17 run were not performed.

| Check | Result | Observation |
|---|---|---|
| python3 checks/server_policy_test.py | PASS | 18 unsafe configuration mutations rejected. The initial checker missed six. |
| python3 checks/server_prep.py check and test | PASS | Clean Git archive in Alpine WSL2, Docker 29.9.3 and Compose 5.7.2. [Probe output](evidence/server-prep.txt). |
| Closed page Playwright test | PASS | RU, IT and EN with nginx CSP injected into the preview. No form, API calls or external requests. Separate HTTP probes tested the actual nginx container. |
| python checks/run.py fast | PASS | [12 checks](evidence/server-fast.json), including 16 release guard probes and six ordinary landing page tests. |
| python checks/run.py browser | PASS | [NIC-less browser journey](evidence/server-browser.json) including enrollment, two challenges, a web restart during RTP and disconnect. |

An independent read-only Codex review identified Docker client settings inherited from the host, unchecked lifecycle hooks and a loose zero-call match. The revised launcher uses a temporary client configuration, validates allowed service keys and requires exact zero-call and zero-channel lines. The initial Docker Hub handshake timed out. A temporary loopback relay in the disposable lab reduced TCP segment size while preserving end-to-end TLS. The relay and lab daemon were stopped after testing.

## Before requesting any installation

1. Close the outstanding L01 evidence privately. Match the running image identities and effective route to the rollback target. Check effective host and container forwarding rules, channel limits, registration renewal, forwarding charges and provider terms. One observed registration and process health do not prove renewal or end-to-end routing.
2. Establish that an operator can restore a current, consistent backup in a separately authorized isolated environment. Verify coverage, encryption, key custody, retention and restore time. File sizes alone do not prove coverage. Keep the receipt authority in a distinct failure domain and require complete suppression evidence before restoring access. Do not copy production data into this lab.
3. Before an application pilot, implement and validate production secret loading and rotation per role, authenticated database connections, independent receipt access, explicit first operator provisioning, operator audit and a verified public origin. Keep the API, media control and database private. Confirm the hostname with the owner before DNS or Tunnel work.
4. Qualify per-line ingress and freshness signals. Test the actual gateway version's AudioSocket and DTMF behavior separately. The existing macvlan gateway and the isolated rehearsal bridge do not share a media route. Never rely on a caller-supplied identity. Require enforceable per-model reservations and settlement for all paid work, plus alerting and explicit reconciliation for unknown outcomes.
5. Obtain separate authorization for each live integration and the affected line. Smoke-test identity, tunnel, model and private delivery separately. Prepare a single-owner handover, drain and suspend that line, keep unresolved notifications blocked and retain a tested return route. If ownership, delivery or routing becomes uncertain, stop admission and revert only that route after drain. Do not roll the database back. Demonstrate L04 before expansion. Carrier qualification L00 remains mandatory before L03.

L01 is partial. L00, L02, L03 and L04 are pending. The current exercise creates no live route and provides no command for activating paid traffic.
