# ADR-08 · WhatsApp voice feasibility

Status deferred. Reserve a channel identity and consent boundary now. No WhatsApp SDK, public webhook, personal account automation or call is part of this phase.

## Supported design space

| Request | Proposed behavior |
|---|---|
| A customer calls an enrolled business on WhatsApp | Resolve the approved business sender and verified provider account to an active assignment. Disclose automation, answer within approved scope and save a private result |
| A business asks Lea to call a customer on WhatsApp | Require both service authorization and valid recipient permission for this business sender. Recheck before dialing |
| Someone calls a family member's ordinary personal WhatsApp | No supported interception is assumed. The Business Calling integration cannot be sold as personal missed-call forwarding |
| Lea is asked to cold-call a restaurant found online via WhatsApp | Reject without applicable prior permission. Never switch to a paid telephone call silently |
| A caller requests a bridge to the public telephone network | Reject. Keep WhatsApp and telephone legs distinct |

[Meta's Business Platform overview](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview) describes the business channel. [Twilio's calling guide](https://www.twilio.com/docs/voice/whatsapp-business-calling) requires an approved messaging-capable sender and describes country restrictions, inbound calls, prior permission for business-initiated calls and the PSTN bridge prohibition. Italy was absent from its outbound sender exclusions at review. This is a feasibility signal only. Check both endpoints and the actual account again before qualification.

[WhatsApp Business Solution Terms](https://www.whatsapp.com/legal/business-solution-terms/) impose additional conditions on AI providers and describe regional exceptions tied to user number country codes. A business number in Italy does not establish eligibility of every use case or recipient. Require current terms, provider confirmation of the proposed AI service and jurisdiction-specific review before promising availability. Evaluate a business reception workflow separately from a general personal assistant.

## Two adapter options

1. A managed calling provider terminates WhatsApp signaling and exposes a voice application. Faster qualification, extra provider and routing dependencies. Confirm AI media compatibility and pricing explicitly.
2. A supported SIP integration terminates at a dedicated secure edge. [360dialog SIP configuration](https://docs.360dialog.com/docs/messaging/calling/how-to-configure-calling-api/using-session-initiation-protocol) describes mandatory TLS and SRTP key exchange options. Qualify codec, certificates, NAT, ICE, media and termination evidence in isolation. Existing Asterisk configuration alone proves none of these.

Reuse the session, task, accounting and delivery lifecycle. Keep provider-specific media negotiation outside the generic call interface. Define capability lookup by provider account, business sender, recipient class, direction and region with version and expiry. Store a separate permission record keyed by workspace, sender, recipient and purpose with source evidence, granted_at, expires_at, revoked_at and applicable call window. Missing or stale evidence denies outbound. Never infer permission from a contact, an AI grant, a chat message or a different channel. No permission request is sent automatically.

## Qualification sequence

Run V19 offline with two synthetic senders, overlapping recipient identifiers, expired grants, revocation between scheduling and dialing, duplicate callbacks, missing BYE and wrong workspace. Count outbound attempts at the independent mock. Check cost attribution and disallow fallback. Before any separately authorized pilot verify account onboarding, platform terms, data processing, permission windows, rates, recipient limits, supported countries and callback authenticity again. Start with one inbound business endpoint. Qualify outbound separately with an explicitly consenting test recipient. No consumer account credentials or unofficial client emulation.
