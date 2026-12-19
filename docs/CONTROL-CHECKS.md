# Provider controls and scenarios

Local isolated regression on 19 December 2026. Runtime and test revision afa1dfd488a0a7fe34c2e479e06a75f36d71f845. See [scenario assessment](SCENARIOS.md), [operator guide](OPERATOR.md), [lab setup](LAB.md) and [original T01–T17 results](EVIDENCE.md). The earlier full matrix applies to its own revision.

## Reproduction

Run from the root after building the VM binaries and website as described in the lab guide. The VM has loopback only. No real credentials, production data, provider traffic, SIP registrations or remote client were involved.

| Command | Result | Observations |
|---|---|---|
| python checks/run.py fast | PASS | [Twelve probes](evidence/controls-fast.json) including migration from populated inventory, restricted database access, locked binaries, generated API type drift and six viewport cases. |
| python checks/run.py browser | PASS | [Browser rerun](evidence/controls-browser.json). Admin selected B, changed the choice and invalidated the preview, applied B with pause, reloaded and verified both values. Default tariff preview 341. |
| python checks/run.py mcp faults | PASS | [Provider and fault suites](evidence/controls-mcp-faults.json). C01–C05, competing operators, dry run and altered plan rejection, independent pauses, ambiguous acknowledgement, scoped recovery and two isolated restores. |
| python checks/run.py full | PASS | [Call regression](evidence/controls-full.json). 100 positive calls including 33 concurrent triples, two separate swapped-media rejections, 200 cross-owner denials and all browser markers matched. No crossover observed. |
| python checks/test_matrix.py and python checks/matrix.py | PASS | Two matrix tests and coverage listing only. |

## Development failures and boundaries

The initial check on the old API failed when retrieving the operator profiles. The first [combined browser and full result](evidence/controls-initial.json) includes a browser FAIL and a separate 100-call PASS. A diagnostic rerun timed out waiting for the member to become enabled after reload. The driver had been willing to click a disabled control and accept the previous document during reload. It now waits for a new completed document and enabled controls. All previous assertions remain.

A/B selection uses a fixed provider identity. The synthetic peer independently records both fixture slot labels for each adapter. This does not test a real key file mount or a change at an upstream provider. SIP testing verifies a draft registration stanza, input constraints and inactive-line eligibility. It does not activate a gateway, certify TLS, test a real registrar or buy a number. The six-component lab tariff is unrelated to real carrier invoices. No public sign-in, email-only login or ChatGPT app authorization was tested. L01 remains partial. L00–L04 require separate live authorization.
