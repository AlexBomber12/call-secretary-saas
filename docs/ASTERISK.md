# Operator-managed Asterisk rehearsal

S01. Inspect all three inventory routes without exposing passwords, IP addresses, caller identities or arbitrary CLI access. Only the operator can preview a saved profile, apply it or revert the last successful change. A preview must not write or reload. Bind the plan to actor, inventory, current snapshot and exact saved draft. Conflicting operators cannot both win.

S02. Change an available or suspended line only after drain. Exclude it from assignment and admission until reconciliation. Do not stop Asterisk or change the dialplan, transports, trusted ingress or another line. A second workspace must keep its media.

S03. Exercise an actual PJSIP outbound registration against an isolated loopback registrar. Verify the registration and endpoints through Asterisk CLI and an independent SIP receiver. Simulate rejection, verify automatic restoration, and explicitly revert to a previous revision or the original zero-registration baseline.

S04. Persist intent before dispatch. Retry the same operation on a lost response. Preserve the last confirmed gateway configuration on process recovery. Unconfirmed restoration or divergence must block the route. Validate request integrity independently of the website session. The gateway must never execute operator-supplied commands, paths or arbitrary configuration.

Scope is the local synthetic three-line gateway only. Never register with a carrier or use production credentials. Live transports, actual carrier identity, handover and L00–L04 require separate authorization.

## Operator walkthrough

1. Start the isolated [lab](LAB.md) and sign in as the synthetic operator. In Numbers, add a fixture DID ending in 1, 2 or 3 with the exact matching ingress line1, line2 or line3. For example, use +390600002, line2 and sim2. The gateway already owns the corresponding inbound endpoint and trusted source mapping.
2. Open Management → Asterisk. An unknown gateway or mismatched revision needs investigation. Do not proceed. Suspend an active line in Numbers first. Wait for its current calls to finish and resolve any blocked slot. A pending verification or quarantined number is not editable.
3. Choose Configure SIP. For a positive test use sip.example.invalid, UDP, port 5070, account desk2 and slot A. Only use the matching synthetic line. Port 5071 will reject registration for the negative test. Review and save the draft in Integrations. This action does not touch the PBX.
4. Return to Asterisk. Verify the DID and ingress, saved version and currently applied version. Choose Review application, inspect the effective loopback URI, version change, account and credential slot. Cancel to leave the gateway unchanged. Confirm to submit. Leave the line alone while the operation runs. Refresh if the panel stops polling.
5. Check the outcome, registration and audit. Successful registration here proves the disposable peer accepted the challenge. It says nothing about carrier routing, renewal or real-world credentials. A suspended line stays suspended. After independent verification, resume it explicitly in Numbers.
6. For rollback, suspend and drain as above. Choose Review rollback, check the exact prior revision, then confirm. Version zero removes the managed registration. This leaves the pre-provisioned inbound endpoint intact. A successful rollback records a new operation, preserving the saved draft and prior revision. It does not roll back PostgreSQL or alter other members.
7. For a negative test save a new draft using port 5071, apply and observe automatic restoration. Compare the active revision and other lines with the values before the test.

## States and recovery

| Outcome | Meaning and operator response |
|---|---|
| baseline | No managed registration has been applied. |
| pending | A durable command exists. The line is under maintenance and excluded from the available pool. |
| applied / reverted | The gateway confirmed the new or previous registration set. Review registration and route status before resuming. |
| refused | An expired request or busy channel prevented a change. Recheck the line before making a new plan. |
| restored | Verification failed or a write was interrupted. The last confirmed configuration was restored and checked. Investigate the failed draft. |
| blocked | The outcome is unresolved. Keep the line out of service. Inspect the isolated gateway, journal and runtime state. Reconcile only the existing operation after correcting the cause. Never clear the fence by editing the database. |

Operator access is enforced by the API independently of the web page. The API signs a plan bound to the operator, inventory snapshot, action and saved revision. Application rechecks the state under a line row lock and requires a distinct idempotency key. One transaction moves the selected line into maintenance and persists the operation. An outstanding active or blocked call slot prevents a plan. The gateway also checks its channels before writing. No global voice lock or general-purpose Asterisk console is exposed.

The API dispatches a signed command over an internal, unpublished control port. The response is authenticated and bound to a fresh nonce. The lab network does not provide production transport security. A separate per-project key is scoped to the API and gateway. The fixed gateway accepts only the three lab routes, a validated account label, A/B synthetic auth, UDP and two loopback registrar ports. No external DNS name is resolved. It generates an include in a fixed directory, fsyncs temporary files, atomically replaces them and reloads the PJSIP and outbound-registration modules. It checks all three endpoints and the exact expected registrations via CLI. Module reload is PBX-wide even though only one line's desired registration changes. No Asterisk restart is requested.

The website stores operation IDs, revisions and outcomes in migration 010. The gateway keeps its last confirmed profiles and per-line receipts on its own volume. A command has a 30-second application deadline. Automatic dispatch is bounded to three attempts with a 20-second lease. Replaying a committed operation checks the recorded outcome instead of reapplying. Unfinished journal entries cause restoration of the confirmed profiles before accepting a new operation. A missing or divergent journal, an unexpected include or failed restoration needs operator review. Independent restoration of a database snapshot suppresses unresolved work and quarantines routes. Do not reuse the gateway journal with an unrelated database.

## Boundaries for SERVER

This implementation manages the isolated outbound registration set. The inbound endpoint identities, transports, dialplan, firewall and media ports remain fixed. Other draft hosts and transports cannot be applied. Production needs a reviewed carrier profile and credential import, private authenticated transport, host-specific network and CLI validation, operational backups, and separately authorized cutover testing. The synthetic registrar and its generated test passwords must never be deployed as a carrier service. No live SIP registration or public control listener is authorized.

## Offline evidence

19 December 2026. Reproduce using the [VM prerequisites](LAB.md) and a fresh guest per suite. Run the time-sensitive audio tests sequentially. The lab runs PostgreSQL 17.12 and Asterisk 22.9.0. No production host was used.

| Command | Result | Observation |
|---|---|---|
| python checks/run.py fast | PASS | [Twelve local checks](evidence/asterisk-fast.json) on 05806a216c2c43ffe1dd77cda75856f3031e868c. Includes migration, release startup locks, typed OpenAPI, browser widths and lint. |
| python checks/run.py browser full | PASS | [Browser and load results](evidence/asterisk-browser-full.json) on the same revision. Chromium drafted, confirmed, reloaded and reverted. 100 valid synthetic calls, 33 concurrent triples, two swapped-media rejections and 200 cross-owner denials. All browser markers matched. |
| python checks/run.py sip faults | FAIL | [First combined attempt](evidence/asterisk-concurrent.json) overlapped with other VMs and a build. SIP stopped after verifying duplicate receipts. Faults stopped after the capacity race. The filtered log did not retain the failure locations. Contention is possible, not established. The unchanged standalone SIP diagnostic passed on 05806a2. |
| python checks/run.py faults sip | PASS | [Sequential rerun](evidence/asterisk-serial.json) on 6d9ae9481e31603bf9dc98d6437f47d7a08800ad. S01–S04 including stale plans, racing operators, positive and negative REGISTER, explicit rollback, sibling audio, drift, interrupted write and the additional blocked-slot test. The fault suite covered scoped recovery, ambiguous acknowledgements and both encrypted restore points. No thresholds were changed. |
| python3 checks/server_policy_test.py and python3 checks/server_prep.py check | PASS | Clean Git archive under CSFamilyLab WSL. An additional Compose config assertion found internal networks only, no published ports, the journal volume only on Asterisk and the control key only on the API and gateway. Configuration checks only. The runtime evidence above comes from NIC-less guests. |

The initial red test could not reach a control endpoint. A direct disposable registration probe then restored the baseline because registration was still waiting for its initial random delay. The lab now sets the initial delay to zero and still requires an actual Registered result plus an independent registrar receipt. The interruption drill creates an uncommitted journal and interrupted include in the disposable guest. It tests recovery from those states, not host power failure. The [baseline matrix](EVIDENCE.md) and [SERVER gates](SERVER.md) have separate scopes.
