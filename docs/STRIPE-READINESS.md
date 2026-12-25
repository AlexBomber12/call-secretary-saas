# Public website and Stripe readiness

Applies to the invitation-only, free Italian pilot. This is a release checklist, not evidence that the site, account or payments have been approved. There is no checkout, paid renewal or Stripe client script.

## Public routes

Use /login for sign-in. Administration retains the protected /admin entry and the same app sign-in methods. A guest should see the homepage without any credentials form. The closed preparation build disables sign-in.

The footer links to /{language}/{document}.html. Languages are it, en and ru. Documents are support, privacy, terms, refunds and cookies. Each is a static HTML file. The support link opens the user's mail app. It does not transmit a request by itself.

## Before publishing the pilot notices

- Confirm the individual controller's public identity, address for service and contact information. The drafts name the individual operator. Confirm the contact and address requirements before publication. Never infer personal details from local accounts or publish identity documents.
- Validate the proposed lawful bases, interests, invitation source and initial notice to invited users, actual processors and sub-processors, international transfers and safeguards, support handling, deletion, backup expiry and audit retention. Confirm cleanup is running. Confirm the contact mailbox can receive replies and rights requests. Do not send sensitive content over support email.
- Inspect cookies and network calls on the actual public domain, including Cloudflare, authentication and optional integrations. If introducing non-essential tracking, block it until valid consent and provide equivalent rejection and withdrawal controls.
- Test all public paths as a signed-out visitor without scripts, on a narrow phone and with the production security policy. Confirm that no access policy blocks them. Keep admin routes protected.
- Before enabling real calls, separately assess the legal roles of the subscriber and provider, telecom obligations, speech processing, AI disclosure to both sides, refusal and erasure, sensitive data, transfers, processor contracts and the need for a data protection impact assessment. No voice feature is authorized by this checklist.

## Before charging

- Verify Stripe business eligibility in Italy. A sole proprietor is distinct from private household use. Confirm tax registration, invoicing, VAT and any sector requirements with qualified Italian advisers. Match the merchant identity, support and descriptor to the account. Add applicable registration details and another verified contact channel.
- Show the actual service, restrictions, total consumer price including applicable taxes, currency, included usage, overages or caps, activation time, billing frequency, renewal and termination dates before purchase. Obtain a separate explicit paid order. Never silently convert the pilot.
- Implement and test cancellation, statutory withdrawal where applicable, refunds and durable confirmation. For applicable EU online contracts offer the withdrawal function during the withdrawal period. Distinguish cancellation of future renewal from withdrawal. Check any request for early performance. Do not rely on email or a subscription portal alone to satisfy every obligation.
- Review accessibility, support and complaints, security and statement descriptors. Verify the actual checkout and portal in Stripe test mode before live activation. Recheck all three translations after any change.

## References

[Stripe website checklist](https://docs.stripe.com/get-started/checklist/website) · [Stripe agreement](https://stripe.com/it/legal/ssa) · [Italian online provider disclosures](https://www.normattiva.it/atto/caricaDettaglioAtto?atto.articolo.numero=7&atto.codiceRedazionale=003G0090&atto.dataPubblicazioneGazzetta=2003-04-14) · [Garante on transparency](https://www.garanteprivacy.it/diritti/diritto_essere_informati) · [Garante on cookies](https://www.garanteprivacy.it/faq/cookie) · [GDPR](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/) · [Consumer rights](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02011L0083-20260927) · [AI Act](https://eur-lex.europa.eu/eli/reg/2024/1689/oj/eng)
