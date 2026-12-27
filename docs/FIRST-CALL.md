# Single incoming qualification

Prepare the owner's explicitly selected Ehiweb line while registration stays off.
Do not start a provider connection or publish a control route during preparation.
Only the supplied test caller should reach the synthetic exchange. Caller ID is
a traffic filter, never identity proof. No public number forwarding.

Run `python3 -B checks/pilot_runtime.py --first-call` on an isolated Docker engine.
Use real API, web, voice, database and Asterisk with local peers only. Check
the owner session with an existing workspace, a confirmed Telegram test,
expiry, wrong and hidden caller rejection before answer, one conversation,
automatic withdrawal, successful report, notification, restart, non-member
denial and rejection of a second attempt. Never drop the delivery ledger.
A live run requires separate carrier and paid model authorization.

## Preparation boundary

The owner runs `deploy/server/first_stage.py stage` only from a verified archive
under /opt/cs-operator/first-v1/src on SERVER. The previously installed
telegram-v1 release stays active. The script checks the operator, bot identity,
test attempt, full-report preference and container IDs, checks both internal
networks and model secret boundaries, and builds four local images. It saves
the candidate manifest and image IDs outside the source tree. No `compose up`,
database migration, public proxy edit, SIP packet, OpenAI or Telegram request
is part of staging. Existing services keep their own image tags. If staging
fails, inspect the unit log and leave the running installation alone.
A tested_at value records a request. The recipient must independently confirm
actual receipt. Check the user wants the full summary sent to Telegram.

## Separate qualification gates

1. Confirm the dedicated Ehiweb account has no other registration owner. First
   qualify a registration and withdrawal with the rejection-only dialplan. The
   public site continues to allow only GET on the line controller. An explicit
   approval for SIP is required even if no call will be answered.
2. Before installing the candidate verify its saved image IDs and existing
   deployment again. Obtain explicit authorization for the dedicated provider
   key, one call, one report, external delivery and the spending ceiling.
   Never reuse a previous lab budget. Apply the inbound and first-call SQL only
   with the controller off and with a recovery path for the old containers.
   First-call SQL expects subject, did, caller, ingress, assignment and bot
   as private psql variables. The assignment and ingress must match the validated
   inbound pin. The allowlisted test caller is distinct from the direct DID.
   No implicit recipient, number forwarding or real customer content.
3. Before arming require a fresh empty model ledger with limits 1 1, one
   dedicated model key, a verified Telegram binding, both model sockets, a
   fresh gateway observation and a heartbeat. The internal 200000 micro-EUR
   hold is the installation's admission ceiling. It does not cap an external
   invoice. The existing PBX maximum is 245 seconds. Keep the deliberate
   test under 30 seconds. Use only a consenting participant and fictional facts.
4. Only revision 1 is admissible. Time is checked on admission. While idle,
   gateway observations and voice pulses close an expired window. Admission
   consumes the permit and closes the route in the same transaction. An
   active channel drains before withdrawal. The marker survives restarts.
   A failed or expired window requires reconciliation, never automatic rearm.
5. Check expiry zero, no active channels, call outcome, one live receipt,
   one report receipt, a private inbox entry and matching Telegram reference.
   If a message acknowledgement is uncertain, check the intended chat without
   sending again. Keep the ledger, workspace, binding and call state intact.

The isolated rehearsal cannot establish provider registration policy, contact
parameter preservation, actual number formats, RTP through household NAT or
the live invoice. Keep those gates open. Never change the existing Vodafone
route or publish SIP or media ports as a fallback.
