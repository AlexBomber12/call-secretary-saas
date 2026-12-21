# Product voice gate

Use the isolated VM in [LAB](../LAB.md). Synthetic SIP to loopback only. No NIC, provider key, production volume or external message. Historical peer-only results are excluded. Both arms must use the same release candidate, phone path and service prompts, with a single recorded treatment. No Studio-generated report can stand in for the delivered report.

| Order | Required proof | Negative control |
|---|---|---|
| PV1 | Rust tests and quality VM. Play eight seconds arriving at four times real time and verify the end on the phone leg. Acknowledge actual played duration on Realtime interruption. | Oversized backlog fails locally. Reject ignored interruption and swapped media. |
| PV2 | Faults VM. Empty completion followed by valid speech, over 20 seconds of continuous speech, upstream loss with neutral audible fallback where the leg survives. | Never keep a dead session beyond the hard cap. No success on failed provider. |
| PV3 | Drain and restart, kill a worker during media, fence expired sessions. Release only the selected blocked session after confirmed closure. | No stale release, redial, erased hold or impact to a second tenant. |
| PV4 | Configured, allowlisted model contracts. Verify presented versus withheld caller and summary request with task, language and call time. | Never expose caller in logs, lists, external prompts, admin or another workspace. |
| PV5 | Synthetic SIP inbound and outbound, result through the real worker and owner API. Also verify the initiating MCP client, delivery failures, concurrency, accounting and recovery. | No orphan task success, wrong recipient, duplicate delivery or cross-tenant read. |
| PV6 | Separate approval and cost reconciliation required for real model comparison with synthetic phone endpoints. Then pre-register unseen paired scenarios and a blinded rubric. | No automatic retry of ambiguous attempts or inclusion of exploratory data. |

Capture revision, peer identity, model settings, scenario, direction, timing, call outcome, report fidelity, task linkage and delivery evidence separately. Reject false arithmetic and concealed deadlines even when the peer agrees. Keep control scenarios with no need for questions. Stop on unauthorized disclosure or commitment. Independent human calibration and live gates remain separate. No stage is approved by documentation alone.
