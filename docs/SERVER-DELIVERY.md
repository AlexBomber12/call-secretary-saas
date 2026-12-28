# Server delivery and repeatable inbound operation

See [continuous incoming calls](CONTINUOUS.md) for the optional persistent registration, provider-managed spending and Telegram v1 upgrade. The original profiles below remain available.

T08/T13/T16/T17. A member can link one private Telegram account from settings,
prove possession in the initiating session, test, choose generic alerts or reports
and revoke. No recipient is inferred. No public webhook or bot key in a browser.
Use the call-time binding only, never a later replacement. No retroactive disclosure.
A missing acknowledgement is terminal unknown. Only explicit rate limits permit
bounded retries. Without a bot the inbox still works. Check with an isolated Bot API
peer and its independent request history, browser reload, restart, duplicate and
foreign updates, lost replies and withdrawal. Never contact Telegram in tests.

Keep the single-use paid harness intact. A separate service profile must persist
provider limits and receipt state through restarts, deny exhausted budgets and retain
uncertain claims. Existing admission policy and verified invoice evidence govern
euro amounts. Never equate a duration with an invoice. No authorization for live
deployment, external messages, carrier registration or paid tests.

## Telegram-only owner release on backend-028

This upgrade expects the invitation site at 2da0c6a, backend-028,
the existing tunnel, an unprovisioned Telegram vault and a closed line.
It rebuilds only the API, website and a dedicated Bot API relay. Neither
voice nor the carrier gateway is replaced. No incoming route, model key,
webhook, domain change or call is needed to pair or send a test.

Verify the pinned source archive and extract into the private root-owned
/opt/cs-operator/telegram-v1/src directory. Run deploy/server/telegram_release.py
with python3 -IB as root. Use prepare at a terminal with the token for a new
bot used only by this installation. It verifies getMe and getWebhookInfo.
Do not start a parallel poller. Run install under systemd to survive a lost
SSH connection. Check the hello-telegram-v1 journal before any repeat. The
temporary secret is outside the build tree. On installer exit its file is
truncated and stays mounted. On success the encrypted slot survives restarts.
If interrupted between preparation and launch, protect the bootstrap file
and repeat preparation only when no service is running and no receipt exists.

Before switching, the installer checks that existing services are unchanged,
saves old images, and requires zero calls and an idle gateway. It applies only
runtime/telegram.sql. The relay must authenticate through its Unix socket.
Wait for READY before pairing. Confirm the test marker in the actual private
chat. A successful getMe does not establish delivery.

A failed cutover attempts to restore the previous API and website. A failed
build before recovery.json permits fresh preparation. After that receipt exists,
inspect the journal and release state before intervening. Manual rollback is
limited to this untouched pilot. Disconnect all linked chats and cancel outstanding
links or wait for their expiry first. Run the same script with rollback. It retains
additive columns and the vault. If there are unresolved bindings or provider
changes, reconcile them before reverting. Do not retry an uncertain send.

## Member controls

In your profile open Settings → Telegram → Connect Telegram. Follow the bot link
in your own private chat, tap Start, then enter the six digits on the original
website within five minutes. Do not share links or codes. The link can be used
only once. After five incorrect guesses, cancel and generate a new link. If the
page was reloaded before you opened the bot, cancel and restart pairing.

The default notification contains a generic notice, a short reference and a link
to the authenticated inbox. Check “Include the report text” during pairing only
if you want the summary sent to Telegram. No raw transcript or audio is attached.
Use “Send a test” to send one content-free marker (once per minute per binding).
Disconnect from settings at any time. To change the destination or report preference,
disconnect and pair again. Disconnection does not withdraw already accepted messages
or in-flight requests. Previously queued reports cannot be redirected.

## Operator controls

This profile is optional. It is not installed on the live site by these tests.
Keep the registration-only stack closed until a separate rollout is authorized.
Use a *new dedicated bot*, not the previous installation's bot. It must not be used by
another poller or webhook. The Bot API contracts are [getUpdates](https://core.telegram.org/bots/api#getupdates),
[sendMessage](https://core.telegram.org/bots/api#sendmessage) and
[private deep links](https://core.telegram.org/bots/features#deep-linking).
No public webhook, domain change, manually entered chat ID or Telegram login is needed.

After approval, provision the following private files in the server secret directory.
Never use Git, chat, shell arguments or environment variables to carry credentials.

| File | Contents |
| --- | --- |
| telegram-id | Numeric ID of the dedicated bot, matching its token prefix |
| telegram-A | Initial token, encrypted by the API vault on first provision |
| telegram-B | Empty inactive file until rotation |
| model-key | Dedicated OpenAI project key, visible to the model relay only |
| model-limits | Two positive integers separated by a space. Maximum new calls in rolling 24-hour and 30-day windows, in that order. No default. |

For the separate incoming profile, with the route off apply runtime/inbound.sql
under the database owner. For Telegram also apply runtime/telegram.sql. The latter
lets a failed, never provisioned Telegram slot initialize on the next boot.
Ensure both the API and
the voice release are current. From deploy/server/runtime the opt-in manifests
are compose.yaml, site.yaml, inbound.yaml, services.yaml, telegram.yaml and
standalone-bot.yaml with the telegram profile for a new installation. An existing
Telegram release already defines the bot. Its upgrade inherits that definition
and omits standalone-bot.yaml. Preserve identity, tunnel, gateway, site lock
and credential overlays. This list describes composition, not a command to
replace an existing deployment. Omit telegram.yaml, standalone-bot.yaml and the telegram profile
if notifications are not desired. The service processes have separate IPC mounts
and no inbound ports. Only their code may contact fixed HTTPS/WSS provider origins.
The bridge is not a network-level destination allowlist. Keep egress policies
and spending limits in place.

Administration → Integrations uses the existing Telegram provider profile.
To rotate, provision a replacement token for the same bot in the inactive file,
refresh its secret mount, import that slot via the vault and preview/apply the
new profile. A file edit alone does not replace an encrypted active value.
An empty slot is not a usable credential. Pause the provider during maintenance.
Recheck with an authorized private test before enabling delivery. Changing the
bot identity requires revocation and new pairing. A pause holds queued deliveries,
while revocation blocks them. A lost acknowledgement becomes unknown and requires
manual review. Do not replay. An explicit 429 can retry up to four total attempts.

## Budget and recovery

The persistent model service stores a unique claim per call and role in
model_usage/usage.sqlite before provider access. Retain the volume on upgrade.
Only a matching live attempt within 24 hours permits one report. A crash or
an incomplete receipt retains the claim. Inspect unresolved claims with a
read-only query on the protected ledger. It contains usage, no transcript or key.

```sql
SELECT call, role, issued FROM attempts WHERE receipt IS NULL ORDER BY issued;
```

These limits count attempts, not dollars. The PBX limits the call to 245 seconds.
The separately authorized lab pair retains the 50-second input cap and single-use
marker. Keep monetary admission limits and the line hold consistent with the
approved provider tariff before enabling traffic. The operator previews and records
verified EUR charges in micro-euros. The reservation clears only after separate
positive OpenAI and carrier entries for a closed inbound slot. No automatic release
from duration alone. If a carrier does not itemize charges or the amount is zero,
leave the hold unresolved. Do not invent a charge.

For rollback, pause Telegram, disconnect affected recipients, withdraw incoming
admission and wait for expiry zero and idle media. Keep the database, vault,
witness and usage volume. Restore the registration-only application manifests
with no receive command or bot worker. Do not drop columns or replay unknown jobs.

## Offline verification

Use a dedicated Linux Docker daemon with a clean archive. Only image builds
fetch dependencies. The release rehearsal uses private Docker networks, mock
Bot API traffic over a private Unix socket, synthetic sessions and no real key.

```sh
python3 -B checks/test_telegram_release.py
python3 -B checks/telegram_model.py
python3 -B checks/pilot_runtime.py --telegram-only
python3 -B checks/test_services.py
python3 -B checks/service_boot.py
python3 -B checks/pilot_runtime.py --inbound-telegram
python3 -B checks/pilot_runtime.py --inbound
python3 -B checks/pilot_runtime.py --site
```

The boot check also builds the real service images and starts them without a
network, independently from the peers. A mock acceptance or a successful boot
does not qualify real Telegram delivery, carrier routing or live billing.
