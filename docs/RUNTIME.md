# Private single-line operator mode

Goal: run release API, voice and website independently and qualify one pre-provisioned Ehiweb registration. No forwarding, paid provider, public listener or user calls. L01, L02 and L04 remain separate live gates. Stop returns this new line to its prior unregistered state. Never modify a household gateway or restore a database on rollback.

Tests before promotion: T01 fresh roles and migrations, T02 single-use local operator login without a workspace, T06 deny anonymous and non-operator writes, T17 closed networks and rejection of test overrides. Require a second observer of digest REGISTER and deregistration, route revision conflicts and recovery after process loss. The operator cannot supply hostnames, commands or credentials from the browser. Root and the offline provisioner are trusted. A lost observation must not display a healthy line.

## Server-mode inbound opt-in

For the private release with admin-controlled receiving, see [the WSL operator rehearsal](INBOUND-SERVER.md). The base registration-only profile stays locked.

## Registered inbound rehearsal in WSL

On an isolated WSL Docker Engine, from a clean checkout, run:

```sh
python3 -B checks/test_registered.py
python3 -B offline/compose.py inbound
```

This is a one-shot synthetic T04/T06/T16 exercise. The build downloads dependencies.
At runtime only the two internal project networks are available. No user-supplied
registrar, phone number, model account, host port, or credential is needed.
The operator release on SERVER keeps its own admission interlock. Never apply
the lab overlay to a deployed project.

The registered lab target uses the pilot's registration template with a loopback
transport and a synthetic contact user matching the provisioned DID. Asterisk
matches its registration-specific line parameter. The AGI checks both destination
URIs, then sends authenticated metadata for the provisioned ingress to the Rust
voice process. Admission binds an immutable assignment before Answer and
AudioSocket. Only the test target loads the extra modules and dialplan.
Two synthetic OIDC identities claim separate lines. Two DTMF confirmations
exercise the first assignment without involving a model. These digits do not
establish real mobile forwarding.

The handset and paired provider synthesize speech and recognize a closed
vocabulary from received audio. The provider implements the GPT Live 1.2 wire
contract locally. A courier leaves an anonymous message and a second caller
gives separate parts and labour prices in Italian. The handset must hear the
clarification before sending the second amount. The fixture summary adapter
returns a Russian report from recognized speech. PostgreSQL, the product API,
report worker, voice process, OIDC flow and built SvelteKit inbox are exercised.
This tests transport and ownership. Open-ended recognition and provider quality
require separate evaluation.

Withdrawal closes new admission during the second conversation. The existing
session must finish. A competing call and a later call must receive refusals.
Require zero remaining channels and calls, a matching new zero-expiry receipt
and local unregistered state, then stop only the lab PBX within five minutes.
Restart API and voice without replacing the data volumes. Chromium signs in
again to check both reports, their transcripts and the other member's empty
inbox. The exercise removes disposable resources. The previous route was off.
No database snapshot is restored. This single-line exercise does not certify
multi-line concurrency, a real operator's SIP headers, NAT or any L00–L04 gate.

## Run the WSL rehearsal

Use a fresh archive as in [SERVER.md](SERVER.md), on a disposable Linux Docker Engine with Compose v2 or newer and Python 3.12+. Never run the rehearsal on a deployment host. Run these inside the archive.

```sh
python3 -B checks/server_policy_test.py
python3 -B checks/test_runtime.py
python3 -B checks/pilot_runtime.py
python3 -B checks/test_server_site.py
python3 -B checks/pilot_runtime.py --site
python3 -B checks/server_prep.py test
```

The runtime test generates credentials under a private temporary directory, builds the images, runs the private Compose profile with the additional [lab overlay](../checks/pilot_lab.yaml), and removes the disposable project and its volumes even after test failures. Dependency downloads occur at build time. The separate synthetic registrar and Chromium are only included by the overlay. No host ports are published. Never combine this overlay with an existing installation. Docker build caches may remain. The final command verifies the default release still refuses an unspecified deployment profile.

The registrar independently verifies the SIP digest and records the requested expiration and subsequent zero expiry. Chromium signs in at 360 px and rolls back at 1280 px. The test also exercises a second bootstrap, replayed tickets, forged sessions without an enabled operator, stale revisions, simultaneous starts, loss of voice heartbeat, controller restart, audit records, closed egress and an empty call table. Only synthetic identifiers are used. A real registrar's response, subscription rights, incoming media, renewal and the time it retains a Contact after a crash cannot be inferred from this test.

## Private website and administration

The commercial origin is an isolated rehearsal target. No public routing, live authentication, mail delivery or carrier activation follows from running the lab. See the [domain rehearsal](DOMAIN.md) before any migration.

The optional [site overlay](../deploy/server/runtime/site.yaml) reuses the release database, witness and dedicated operator. It builds the full SvelteKit client and routes same-origin API requests to the release API. The operator-only manifest below and the closed preparation build remain available separately.

| URL on the private network | Access and effect |
| --- | --- |
| https://hellofor.me/login | Google or email where configured. Invitation entry is available here. |
| https://hellofor.me/ | Multilingual landing page. A signed-in member gets the inbox, assistant preferences, costs and task drafts. |
| https://hellofor.me/admin | Use the same session as the inbox. Manage invitations, access, inventory, configuration, mail, charges and audit. Server-side role checks protect the data even if someone loads the page directly. |
| https://hellofor.me/pilot | Follow the Asterisk link in administration. This shares the operator session. Registration and withdrawal are explicit actions on the pre-provisioned gateway. Saving an inventory or tariff record never registers a line. |

For a deployment review use both manifests in order, from the repository root. Set PILOT_KEYS as described below and use a certificate for hellofor.me. Add two independent files readable only by the API in its container. Use 32 random bytes encoded as 64 hex characters without a newline for site-proof and exactly 32 random **binary** bytes for vault-root. Keep both stable across restarts. The media control key is never shared with the site. Validate the configuration without starting services:

```sh
export PILOT_ORIGIN=https://hellofor.me
docker compose --env-file /dev/null -p cs-operator \
  -f deploy/server/runtime/compose.yaml \
  -f deploy/server/runtime/site.yaml config --quiet
```

The DNS alias exists only on the internal edge network. The web service accepts HTTPS on container port 443 with the exact Host header. A separately authorized ingress must preserve Host, Origin and cookies, verify the upstream certificate and restrict operator access. Do not expose the API or give a proxy access to the database or media network. No DNS, public tunnel or host listener is provisioned. To withdraw site access, disconnect the ingress and recreate only web and api using the base manifest, preserving both databases, ledger and key files. The base site uses port 8443 again. Revoke active sessions before switching profiles. Never run the disposable test against stored data.

The [site API](../openapi.json) and [operator extensions](../deploy/server/runtime/openapi.yaml) share one session. GET /auth/options reports configuration only. The website rejects operator tickets. Telegram, MCP, phone verification, task confirmation and call workers remain disabled.

### Historical login upgrade on the original origin

These instructions apply only to the pinned release on its original host. Do not use this installer for the new domain.

Keep the existing owner-only Access policy during migration. The [installer](../deploy/server/upgrade_login.py) checks the previous release, stopped line, TLS origin and Access challenges. Use the pinned file and checksum supplied with the release, then run `sudo python3 -IB /opt/cs-operator/upgrade_login.py install` in an interactive terminal. Do not pipe secrets, store them in history or share them in chat.

* Prepare a Google web OAuth client with the pinned release’s exact redirect URI `https://<original-host>/api/v1/auth/callback`. For a testing audience add the intended Google accounts. Use a dedicated Proton SMTP token for the selected custom-domain sender.
* Enter the existing owner's email twice. Verify the exact address before proceeding. Control of this mailbox grants administrator access. Use the same address for Google. Enter the sender, SMTP token, Google client ID and client secret. The last three inputs are hidden. The API mounts google-client, google-A and smtp-A from the root-only keys directory. Separate [relay configuration](../deploy/server/runtime/login.yaml) permits only Google token and certificate endpoints over TLS and Proton submission with required STARTTLS. The API stays on internal networks.
* The installer stops the API before recording enrollment in the existing checkpoint ledger. It applies migration 027 and owner enrollment in one database transaction. This preserves the local operator id, creates a private workspace without allocating a line, and invalidates pending tickets and old owner sessions. A failed switch restores the previous web and API images. For manual rollback while Access is still active run `sudo python3 -IB /opt/cs-operator/upgrade_login.py rollback`. This signs everyone out, clears pending authentication challenges and retains schema, identity, keys and ledger. Manual rollback checks the disabled line and Access challenges even if the application is down. The installer refuses key or address changes on rerun. If initial credentials are wrong, roll back before changing the imported provider configuration. Replacing a mounted file alone does not rotate an imported secret. Do not run the old publisher to update this installation.
* Open the homepage, sign in with the emailed code, open Settings → Sign-in methods → Connect Google, and select the same address. Sign out and sign back in via Google. Verify the inbox and admin panel using both methods. In a separate unsigned browser the admin API must deny access. Once verified, the owner can remove only this site's Access application to avoid an extra challenge. Leave DNS and the tunnel in place. Restore the owner-only Access policy before a subsequent rollback. The published proxy still disallows pilot mutations.
* To reproduce offline run `python3 offline/compose.py identity` and `python3 -B checks/pilot_runtime.py --site`. The first uses signed local identities and a test mailbox. The second seeds a synthetic email challenge and checks the release browser and database.

The --site rehearsal signs in through Chromium, creates an internal invitation and supplies a synthetic verified identity directly at the pending-session boundary. It exercises the real enrollment transaction, membership checks and persisted task drafts. It does not verify external identity, mail delivery, public routing or carrier readiness.

## Operator and deployment contract

The isolated [manifest](../deploy/server/runtime/compose.yaml) has a separate project, networks and volumes. It assumes new empty databases. It does not publish HTTP, SIP, RTP, PostgreSQL, AMI or AudioSocket. The browser entry is HTTPS at /pilot on the private web service, port 8443. The [operator OpenAPI](../deploy/server/runtime/openapi.yaml) is separate from the family application contract. Only ticket exchange, status, a versioned start or rollback and logout are exposed by this API. A future ingress must use a verified private host and certificate matching PILOT_ORIGIN. The lab browser accepts its ephemeral certificate only in the isolated test. No public DNS or tunnel is configured.

* Set PILOT_ORIGIN to a canonical HTTPS origin without a trailing slash. PILOT_KEYS is an absolute private directory outside the checkout. The host owner must restrict its parent to 0700 and grant each mounted file read access to its intended service UID. Do not put secret contents into the environment, command arguments, chat or source control. Compose file-backed secrets are read-only mounts, not encrypted storage. Use a protected host secret store.
* Supply separate random 32-byte values encoded as 64 lowercase hex characters with no newline in primary, receipt, cs_api, cs_checkpoint, cs_voice, cs_gateway and control. The first two initialize the database owners. The others are service logins or the control MAC key. Only the API sees the independent checkpoint socket. PostgreSQL uses local peer authentication for the administrative OS identity and SCRAM over dedicated Unix sockets for services. No database TCP listener exists. Never reuse these volumes for the sandbox. The two clusters on one host do not satisfy independent disaster recovery.
* cert and tls are the HTTPS certificate chain and its private key in PEM. registrar, port, username and password are restricted literal PJSIP settings for one independently assigned account. Provide each as a single value without a trailing newline. The carrier template supports UDP digest registration, a numeric port, a host name and a restricted credential alphabet. Confirm the provider's actual parameters before considering any live integration. Do not weaken validation or assume that a live provider accepts this template.
* Changing an initialization file does not rotate a PostgreSQL role. For maintenance, take the line offline, verify withdrawal independently, stop the affected role, rotate that database login through a trusted local administrator, replace the matching protected file, recreate the affected service and check authentication. Keep the prior value protected for rollback until verified. A new gateway account or password requires an offline change and fresh operator action. Automated rotation and live credential handling are outside this rehearsal.

In an already provisioned isolated project named cs-operator, the trusted local owner runs `python3 deploy/server/runtime/provision.py bootstrap operator-id` once from a private terminal. Use an explicit lowercase operator identifier. This creates a separate operator identity with no workspace. For subsequent sign-ins use the same command with `ticket` instead of `bootstrap`. A new ticket supersedes any unused one and expires in three minutes. Keep it out of shell history, URLs and logs. Enter it in the private console only. Sessions expire after 30 minutes. Use logout before leaving the console. No account is promoted through sign-up.

## Start and return to off

1. Confirm the previous state was unregistered, no other gateway owns this dedicated account, the voice heartbeat is fresh and the UI reports off. Start and confirm. The action records an intent and audit revision atomically. Only the gateway can report the resulting PJSIP state. The browser cannot supply a destination or dialplan. The gateway holds an exclusive local controller lock and consumes a fresh command once. A request accepted just before rollback can briefly register while the rollback is pending.
2. On unknown or failed status, stop. A stale heartbeat closes the local Asterisk process. Controller restart with an outstanding start fails closed. Use rollback and confirm. Verify the observed revision catches up. The off label means the local process stopped. Confirm deregistration separately at the peer, particularly after a crash. Never transfer ownership on a stale or ambiguous observation. Do not retry an uncertain start.
3. No call is answered by this profile. Asterisk has no outbound dialplan or user bridge. Paid work, public signup and the family application remain unavailable here. The voice process binds its control and AudioSocket listeners only in the media network and refuses active paid admission. This is a registration qualification stage preceding the separately authorized L02 telephone test. Do not claim a live L04 exercise or remove the default release interlock.
