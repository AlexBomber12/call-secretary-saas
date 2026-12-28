# Operating the family lab

Use the isolated [lab](LAB.md) and its separate synthetic operator identity. Open Management after signing in. The release rehearsal has no enabled login or initial administrator. The operator has no authority to read a member's messages or tasks, create a personal AI grant or select a member's delivery destination.

| Panel | Operator workflow |
|---|---|
| Access | Invite a verified identity using the matching email. Hand off the one-time value privately in the lab. If lost, revoke the outstanding invitation and issue another. Check pending entries after reload. Suspend a member to end sessions, disable Telegram and MCP, and stop new calls. An admitted call may finish. The line remains reserved. Restoring access requires a fresh login and new grants. |
| Numbers | Enter only a pre-provisioned DID, trusted ingress and credential reference. Never enter a SIP password. Check state before suspending or resuming a route. Record the reason on the specific line. Before returning a quarantined number to the pool, verify forwarding has been cancelled and check the matching number. Only one number can be confirmed at a time. Refreshing or switching panels clears confirmation. Placing an entry in inventory does not purchase a number, configure PJSIP or verify the carrier. |
| Integrations | Inspect provider modes, select a prepared key, pause work, stage SIP registration parameters or revise a test tariff. These modes do not certify provider health. Members control their own Telegram and [AI connections](MCP.md). |
| Asterisk | Review saved and active PJSIP revisions, check local registration, preview a change, apply or roll back, and reconcile uncertain results. See [gateway safety and limits](ASTERISK.md). |
| Audit | Inspect operator actions and operational counters. Investigate uncertain delivery with independent evidence. Do not retry an ambiguous Telegram acceptance or change the recipient. |

## Provider controls

Use Management → Integrations. Choose the service or line, inspect the current revision, edit, check changes and review the proposed revision. Saving requires confirmation. Reopen after saving and check the audit trail. A conflicting save returns 409. The preview is bound to the operator, values, version and applicable line state. Restore a previous configuration by entering its values again and saving as a new revision. Version zero uses the defaults.

* Google OIDC, OpenAI Realtime, OpenAI Responses and Telegram each have their own A/B selection. Credentials stay off the website. Switching changes the selection for the next credential lookup. The server cannot rotate an upstream credential or verify a provider's acceptance offline. Keep the same OIDC client and bot identity. Never change bot identity behind existing bindings.
* In the lab both slots are synthetic. The locked release import contract uses read-only /run/secrets/{target}-{slot} files with targets google, realtime, responses and telegram. Only the voice role needs realtime. Missing or malformed selected credentials cause failure, with no automatic switch back. Do not mount real files in this lab. Provisioning a real root key per role, upstream validation, emergency login recovery, rotation overlap and backup rollback protection remain pilot prerequisites. A saved slot does not prove a valid credential is mounted.
* To rotate a key in the lab, select the standby slot and choose Replace standby key. Check that the key revision increases and the status reads Stored. Refresh if the import is still pending. This does not switch traffic. Review and save the profile to activate the new slot. Keep the old one until the new credential has been verified. See [storage and rollback](IDENTITY-VAULT.md).
* Pause Realtime to reject new assistant admissions. Pause Responses or Telegram to leave queued jobs pending without taking attempts. Running work may finish. Previously ambiguous outcomes stay blocked. Check the backlog and retention before resuming. Google sign-in has no pause switch.
* Select an available or suspended number for a SIP draft. Supply the registrar DNS name, port, transport and a lowercase account label. The preview references a transport and a per-line auth section by name. Saving does not change the inventory, endpoint identification, authentication material, registration or running gateway. Open the separate Asterisk panel for application. Only the fixed synthetic registrar is enabled. Do not paste passwords or arbitrary PJSIP directives.
* Rates use integer micro-EUR per thousand synthetic units. The lab bounds are 24,000 input, 24,000 output, 12,000 context, 8,000 transcription and 4,000 summary units plus one fixed charge. The baseline rates are 3, 8, 2, 4, 5 and 1. Rate version synthetic-v1 is the default. Profile revision 1 produces synthetic-v2. Each reservation preserves its rate and original amount. Over-budget or invalid quotes fail. Do not use this exercise as pricing evidence for paid calls or carrier billing.

If a change conflicts with a more recent update, reload and verify the current member or line before deciding again. Never edit database rows to bypass a hold. See [SERVER prerequisites](SERVER.md) before considering installation.

## Email

Open Management → Mail for a separate [Proton SMTP check, token rotation, test and rollback](SMTP.md). A test uses the saved sender and profile. Checking a draft never submits a message. The transport is synthetic in the lab.

## Cost review

In Settings, a member sees lifetime totals for their workspace. The operator's Costs panel covers the 100 latest closed slots, without the caller, member address, workspace ID or messages. Identify the slot by its full UUID. Use only a synthetic invoice line assigned to that slot. Never guess from a timestamp. Select OpenAI or carrier, enter an opaque line ID of 8 to 128 ASCII letters, digits, dots, underscores or hyphens and the amount in EUR. For €0.000405 type 0.000405 or 0,000405. The API still uses integer millionths of EUR. Check the preview and confirm the exact slot, provider and amount. Reopen to verify the result. Changes require a new preview. Duplicate lines and a second invoice for the same provider and slot are rejected.

For managed incoming service see [supplier accounting](PROVIDER-ADMIN.md#reading-status-and-costs) for USD usage, the independent EUR reserve and monthly number rental. A dash means no amount recorded.

A receipt counts reported input and output tokens from Realtime or Responses. Missing reports leave those units unknown. Zero reported units does not imply free service. Rates and estimates remain unchanged. Admission uses the larger of the reservation plus settled estimate and the combined invoice amount per slot, by original UTC start day and month. Separate categories, missing usage, taxes, credits and automatic vendor matching still need qualification. There is no automatic debit, refund or invoice import.

The operator entry is permanent in the lab. If mistaken, stop further reconciliation and retain the history. Do not edit the database or use the second provider to compensate. Corrections, older history navigation, retention and independent evidence linking a provider item to a call are required before real billing.

## Internal service in the synthetic lab

In Invitations, select Internal plan before issuing an invitation for a sponsored account. Check the pending invitation for the €0 label. Leave it unchecked for an ordinary lab account. To correct a pending invitation, revoke it and issue a new one. Existing accounts keep their terms. Sponsorship grants no operator privileges or AI permissions.

OpenAPI 1.13 adds optional boolean `internal` to operator invitation issuance. Only a successful claim creates a versioned €0 monthly subscription with no scheduled end. The member sees the plan beside costs. Supplier charges remain metered and technical admission limits still apply. The plan records terms only. There is no checkout, paid renewal or charging. Forwarding inventory is still required by this lab's claim flow.

Apply migrations 019 and 020 in order while old APIs are stopped. Keep 020 and its rows across a binary rollback. Follow the [MCP rollback precautions](MCP.md) before starting older code. Restoring a backup clears invite credentials and disables accounts. A subscription alone never enables sign-in. Exercise migration and capacity rollback with `cd web && node sql.mjs`, then run the offline journey against the API.
