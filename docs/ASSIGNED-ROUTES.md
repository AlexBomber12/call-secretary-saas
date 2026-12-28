# Assigned incoming routes · offline qualification

For the opt-in managed profile, credential custody, pricing and reassignment see [provider administration](PROVIDER-ADMIN.md). The original route pin stays stable when a recipient changes. The workflow below describes the initial provisioner.

V01, V04–V07, V16 and VQ04 are the wider gates. This increment exercises a subset, not their complete acceptance. Keep the existing single-line releases compatible. No operator credentials, production upgrade, outbound service, automatic number reuse or supplier requests.

A pre-provisioned trunk has a stable, opaque ingress, carrier label, one Italian geographic DID and one exclusive assignment to a specific workspace. Neither ownership of an admin session nor a Telegram binding identifies the recipient. Each gateway has its own voice process, credential set, controller, ownership volume and media network. Use a single private site with an explicit allowlist of assignments. The assignment identifier and revision jointly identify an admin command. Never guess the first route for a write. Registration freshness and a working forwarding path remain different signals.

Before applying, inspect a secret-free plan. Reject duplicate assignments, workspaces, ingresses, numbers and unsupported input. Apply under locks, recheck active membership and reject conflicts as a unit, including stale assignments. Preserve unrelated history. No outbound privileges. To withdraw, close the specific assignment, wait for the registrar and keep its identity and reports. Do not remove live routing objects or replay an ambiguous operation.

Independent checks use two isolated synthetic registrars, a separate administrator and four members without Telegram. Each handset sends a different message through its registered contact. Compare the resulting private inboxes with the handset order. Check unauthorized and stale commands, interruption of one route while the other remains registered, and no contact after withdrawal. Run the existing continuous release separately for compatibility.

## Reproduction and limits

Run in the isolated Linux lab with the project's pinned build dependencies installed. The rehearsal creates a new named Compose project and synthetic credentials. Never point it at the production Compose project.

```sh
python3 -B checks/test_assigned_routes.py
python3 -B checks/pilot_runtime.py --assigned
python3 -B checks/test_continuous.py
python3 -B checks/pilot_runtime.py --continuous
```

The operator API is [1.7](../deploy/server/runtime/openapi.yaml). GET on /api/v1/admin/pilot returns the old object on a legacy site and a routes array on a named installation. Each new entry identifies an assignment, carrier and opaque ingress. A POST requires that exact assignment, its last observed revision and receive or rollback. The UI freezes route selection while confirming. A stale selection never authorizes another line. Registration requests require fresh gateway and voice heartbeats, a matching DID and an enabled member. Missing rows show unavailable and do not prevent control of unrelated lines. When the configured carrier and database label diverge, the gateway withdraws, the voice process rejects admission and the panel reports a conflict. An operator can still disable that exact assignment and revision. A different carrier cannot be enabled through an old manifest.

The trusted provisioner reviews the canonical JSON and checksum returned by review() in [routes.py](../deploy/server/routes.py). The reviewed bytes include workspace IDs. Only the sanitized plan goes to the API and each gateway/voice pair receives just its own entry. The SQL transaction checks the original digest again before applying the batch. A digest detects accidental changes and does not confer authority. Database administration remains privileged. No managed database credentials go to the browser. The legacy installer must not be used to roll back a named store.

The rehearsal exercises the same Asterisk PJSIP adapter twice. It uses two synthetic registrars, two disjoint media networks, one private report worker, one synthetic model peer, two sequential handsets, an admin, four member sessions and no Telegram bot. Accounts use synthetic session fixtures. This is a routing check, not a login, forwarding, language quality, simultaneous capacity or real carrier test. The model peer labels messages in order. It cannot replace T05 independent audio markers or the swapped stream control.

The shared trusted voice application still uses cs_voice for its database connection. Gateways have separate database views, SIP secrets and control credentials. The database socket is shared. Both voice instances share the model relay. Treat that service and PostgreSQL as shared failure domains. No automatic carrier switching. Only Italian geographic DIDs and the existing UDP registration profile are qualified here.

### Remaining release work

- Qualify each carrier account and the tariff against supplier receipts. Named web configuration manages pre-provisioned DIDs and staged key generations.
- Integrate the named profile with the operator's reviewed deployment chain. Test migration from an occupied legacy installation, draining, quarantine and replacement without reusing the old authority. This rehearsal includes an unrelated draft and additive line provisioning, not a production migration.
- Verify real personal forwarding independently of SIP health, then qualify outbound and continuation on the same permission model. The isolated incoming profile never grants outbound access.
- Repeat the full isolation, recovery and independent quality gates before expanding the pilot.
