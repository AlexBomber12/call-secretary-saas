# Mail controls

Local extension to E01–E02 and V01–V02. No outbound traffic or real credentials. See [Proton SMTP submission](https://proton.me/support/smtp-submission). The production target is smtp.protonmail.ch on port 587 with mandatory STARTTLS and authenticated submission from the matching custom-domain address. Keep the release and identity guards closed.

* M02. Operator-only selection of Postmark or Proton. Validate a single sender and fixed destinations. Test a draft without sending, bind confirmation to the operator, version, settings and credential generation. Preserve the active profile on failure. Reject stale or altered submissions.
* M03. Stage only standby credentials. Keep secrets in the API vault and out of requests, logs, receipts and client storage. Reject absent STARTTLS, invalid TLS identity and bad authentication. Test rotation and rollback with independent SMTP observations.
* M04. A test uses the saved profile and a fixed destination. Exercise a real OTP through the same transport. Prevent replay using durable action IDs. Count provider acceptance, rejection and uncertain submissions separately. A lost final acknowledgement cannot cause retry or fallback. Do not retain recipients or messages in statistics.
* M05. Run the operator and member journeys in the browser, including reload and localized controls. No production, remote SMTP or external test messages.
