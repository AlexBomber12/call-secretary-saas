# Operator-managed Asterisk rehearsal

S01. Inspect all three inventory routes without exposing passwords, IP addresses, caller identities or arbitrary CLI access. Only the operator can preview a saved profile, apply it or revert the last successful change. A preview must not write or reload. Bind the plan to actor, inventory, current snapshot and exact saved draft. Conflicting operators cannot both win.

S02. Change an available or suspended line only after drain. Exclude it from assignment and admission until reconciliation. Do not stop Asterisk or change the dialplan, transports, trusted ingress or another line. A second workspace must keep its media.

S03. Exercise an actual PJSIP outbound registration against an isolated loopback registrar. Verify the registration and endpoints through Asterisk CLI and an independent SIP receiver. Simulate rejection, verify automatic restoration, and explicitly revert to a previous revision or the original zero-registration baseline.

S04. Persist intent before dispatch. Retry the same operation on a lost response. Preserve the last confirmed gateway configuration on process recovery. Unconfirmed restoration or divergence must block the route. Validate request integrity independently of the website session. The gateway must never execute operator-supplied commands, paths or arbitrary configuration.

Scope is the local synthetic three-line gateway only. Never register with a carrier or use production credentials. Live transports, actual carrier identity, handover and L00–L04 require separate authorization.
