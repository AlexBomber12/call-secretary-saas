# Named incoming providers · operator guide

This is an opt-in server profile. It does not change a running release. The installation utility targets the first Ehiweb account on an empty, already authenticated Telegram site. The multi-route provisioner and synthetic lab use the same Rust controller, scoped gateway views and credential selection. A SIP account is an Italian geographic DID served by the PJSIP UDP adapter. An AI account is an OpenAI project credential with an explicit Live 1.2 or Astra capability. Do not select another vendor by pointing an OpenAI key at an arbitrary URL. No automatic registration, provider failover, outgoing privilege or new public port is added.

## Reading status and costs

**Numbers** separates assignment from the gateway’s last confirmed registration. Refresh before relying on a status. Missing, mismatched and stale observations are unconfirmed. Registration alone cannot prove media or model readiness. Under **Integrations → My settings** the Google link and Telegram delivery mode belong to the signed-in member only. Email sign-in does not implicitly link Google. Linking uses an explicit owner action and the existing verified address. Reviewing status sends no test message.

Under **Costs** record a number rental from the carrier statement once per managed line and billing month. Use an opaque unique line reference of 8 to 128 ASCII letters, digits, dot, underscore or hyphen. Preview and check the number, month and EUR amount before the permanent entry. Zero requires a confirmed waiver. Each period is keyed by line, independent of ownership changes. An absent statement is unknown. The number ledger is administrator-only, separate from workspace calls. Do not book a number fee as a per-call carrier invoice or enter a USD amount in the EUR field. The system never debits customers. No account-wide balance, exchange rate, VAT, discount, forwarding charge or top-up is inferred.

Published terms checked 28 December 2026 for planning, subject to the actual statement.

- [Ehiweb VivaVox Free](https://www.ehiweb.it/voip/numero-voip-gratis/) gives a 30-day trial, then requires a top-up to continue. Expect a €1 deduction for an incoming-only month. Ehiweb describes a €2 outgoing-spend threshold with ambiguous wording at exactly €2. Confirm against the statement. No separate per-minute incoming charge is published there. [VivaVox International](https://www.ehiweb.it/voip/tariffa-vivavox-international/) domestic outgoing rates do not apply to incoming calls.
- [OpenAI Standard](https://developers.openai.com/api/docs/pricing) audio-only GPT Live 1.2 costs $0.05 per minute, metered by provider seconds. Astra 6.3 short-context text costs $8 per million uncached input tokens, $40 output, $0.40 cached reads and $10 for 30-minute writes. [Cache details](https://developers.openai.com/api/docs/guides/prompt-caching) are subsets of the input count. Missing cache counters are treated as zero only below the documented 1,024-token minimum with no reported cache activity. No video, delegation, long-context or extended cache pricing is assumed.
- New named inbound calls pin `openai-standard-2026-12` on admission. Keep prior versions when adding rates. The API reports millionths of USD rounded up per priced component, using final Live usage and a single eligible report receipt. Invalid or missing usage and historical calls stay unpriced. A deliberately skipped report with no speech costs zero. An unusable report may still incur a charge. An incomplete subtotal is never a full cost. The API also retains EUR millionths for initial reserves, invoice evidence and conservative budget usage. Historical and pending amounts must not be added to actuals.
- Example for offline verification in `python3 checks/managed_upgrade.py` — 60 seconds plus 1,000 input tokens (200 cached reads, 100 writes) and 120 output tokens yields $0.050000 + $0.011480. A €0.20 reserve and a €0.042 invoice remain separate.

## Operator workflow

1. Open **Admin → Numbers → Manage lines** or **Integrations → Manage lines**. Select the carrier and its ingress. Review the current status. Select **Настроить линию**. The protected line panel uses Russian labels. Member access uses the ordinary website session. An operator session must also have the administrator role.
2. Disable incoming calls and wait for an acknowledged stop. The panel refuses edits during a call, activation, shutdown or loss of the gateway. A stale page cannot authorize a different recipient.
3. Choose a server-staged SIP account for that number and separate OpenAI credentials for voice and reporting. **Основной** identifies the original connection for that role. A generation name identifies a specific secret version. Never put the secret, login, email or number in the name.
4. Review the supplier rates and the separate admission reserve. Enter reserve values in euros, with a decimal point or comma and up to six decimal places. For 0.003 EUR enter 0.003. The maximum for the 245-second window is base + 5 × SIP + 245 × voice + report. Allowed range €0.000001 to €0.20. Changing the reserve changes admission policy only. The original amount is retained after invoice reconciliation.
5. Review the exact changes and apply. The gateway stays off. After a fresh status, choose the separate receive action only when authorized. A registered contact alone cannot establish forwarding. On rejection turn the line off. After a confirmed withdrawal, choose **Вернуть настройки** and the previous version, check the diff and apply. This creates a new revision. Ownership and past calls stay unchanged. Never blindly resubmit a timed-out activation.
6. Replace a credential on every route before retiring its generation. **Вывести ключ из использования** disables future selection, including restoration from history. It cannot revoke an actual provider credential. Revoke at the provider separately once the last dependent call and report are settled. The original installation fallback is reserved and cannot be retired this way.
7. For an ownership change select **Отвязать номер**. This quarantines the DID, revokes the old Telegram and AI bindings and blocks delayed sends. Prior calls stay private. Confirm that the previous carrier forwarding has actually been removed before assigning the number to an eligible workspace. Assignment creates a fresh identity and version. Until both owner checks finish, Asterisk accepts verification digits only. No pending-route speech, call record, model request, charge or notification is created by those checks.
8. The new recipient opens their cabinet and requests a fresh six-digit code. During an authorized verification they first dial the dedicated number and enter the digits, then confirm in the originating browser. With a new code, repeat through the original forwarded number and confirm the second result. The second check is owner-attested. It cannot prove SIM ownership. The original installed direct owner uses the separate explicit bootstrap path. Never mark forwarding verified from a SIP registration alone.

## Secret custody

Keep the credential directory outside the release source. It must be an owner-only directory on a trusted local filesystem. The API reads only a sanitized catalog. Each gateway sees its own accounts. Only the model relay can select model keys. Credential files are plaintext host secrets under privileged custody. Keep backups encrypted. No password is accepted through web forms or stored in PostgreSQL.

Use the included importer from an authorized private terminal. Provide the input by protected file descriptor, never by command-line arguments, browser, chat or shell history. The supplied folder must be the same private release directory used in preparation. Supply the complete set of allowed ingresses. A synthetic example of the input shape follows.

```json
{
  "sip": [
    {"id":"desk-v2","ingress":"ehiweb","registrar":"sip.example.invalid","port":5060,"username":"synthetic","password":"synthetic-only-value"}
  ],
  "openai": [
    {"id":"project-v2","roles":["live","report"],"key":"sk-synthetic-only-placeholder"}
  ]
}
```

```sh
python3 -IB deploy/server/runtime/inventory.py "$PRIVATE_RELEASE" ehiweb < "$PRIVATE_INPUT"
```

Use a new ID for every change. Imports append generations. Each reader gets a read-only directory. The importer atomically replaces each consumer snapshot before exposing new handles in the catalog. There is no request to a provider. Registration and model usage remain separate actions. Grant SIP endpoints only for the number and operator permitted by the deployment. Alternate accounts in this inventory cannot reuse one registrar, port and username on different ingresses. Check out-of-band bootstrap accounts separately.

## Release boundary

The existing continuous installer has an explicit **prepare-managed** option for the reviewed, empty Telegram baseline. It produces a separate controller login, a verification key, reader directories and the overlay in [managed.yaml](../deploy/server/runtime/managed.yaml). Preserve the initial carrier, PostgreSQL and witness. Check the baseline and signed-in owner before staging. The legacy prepare mode remains separate. Never run either installer over another named deployment.

Apply migrations 029 and 030 before starting the new API and voice binaries. Both the upgrade from backend 028 to Telegram and the upgrade from Telegram to incoming service include them. For an existing managed site on 029, keep registrations disabled, verify no active slots or outstanding work, stop API and voice, apply 030_supplier_usage.sql as database owner in a single transaction with errors fatal, then update both services and web together. Roll back to known images with the additive schema retained. Never rerun initial provisioning over an installed site. During a stopped upgrade, existing inbox entries retain their previous sort order. New calls use an internal admission sequence for the cabinet, MCP and Telegram delivery status. Original timestamps and opaque UUID cursors remain unchanged. The installation then runs inbound.sql, continuous.sql, assigned.sql and fleet.sql. Initial provisioning uses a fresh per-gateway login delivered via private psql stdin. The API cannot change the route revision until the gateway and voice process have acknowledged the disabled configuration. Rollback requires a stopped, drained, exact route and known previous images. An unexpected image, extra route, outstanding job, pending slot, unknown withdrawal or stale gateway requires operator investigation. Retain the additive database structures, ownership history, suppression witness and provider receipts. Rollback does not restore a previous owner. Production rollout, carrier registration, actual OpenAI requests and public calls require separate authorization.

## Offline evidence

Run in a disposable Linux Docker environment from repository root.

```sh
python3 -B checks/test_provider_inventory.py
python3 -B checks/test_continuous.py
python3 -B checks/managed_upgrade.py
python3 -Bu checks/pilot_runtime.py --managed
python3 -Bu checks/pilot_runtime.py --managed-telegram
python3 -Bu checks/pilot_runtime.py --assigned
python3 -Bu checks/pilot_runtime.py --continuous
```

- Partial coverage of T04, T09, V04 and V07. Use two synthetic registrars, a separate administrator, four members and an unrelated draft. Reject foreign, stale, malformed, duplicate and busy requests. Observe the actual registrar's accepted credential generation and withdrawal. Reject access to other users' call IDs after reassignment. Preserve the old messages. The test reuses the registered contact to emulate forwarding, without claiming public carrier verification.
- Provider selection and cost snapshots. Match the preview to the admitted reservation and the selected generation to actual Live and report adapter invocations. The OpenAI client constructs its credentials locally. Its external transports are replaced by isolated peers. Semantic voice quality and actual supplier invoices are outside this check.
- L04 preparation and partial V16 coverage. Check permissions before startup, readiness and rollback on a disposable database. Run the separate continuous profile to exercise restart, active-call withdrawal, synthetic Telegram ambiguity and closed-profile rollback. The additional managed Telegram run seeds a confirmed previous binding before release, requires its revocation, then pairs the new user through the website. Only the new workspace can have an outgoing notification. The synthetic bot throttles the first delivery and verifies the bounded retry. This does not certify the physical SERVER, the end-to-end live route or all product acceptance gates.
