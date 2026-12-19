# Offline family beta

The owner explicitly changed repository visibility to public after v1.1. The original review and specification remain intact. Public source does not authorize public registration, external messages, hosting, remote builds, carrier access or deployment. Only synthetic identifiers may appear in tests. Future images belong under ghcr.io/alexbomber12.

Verified main cdd92284c72f35869f05adf37893b44afe608cc4 before branching. Reference main and pinned bdc88c7ce877efe0338f5172b04ca7ec548becf2 match via git ls-remote. Read-only inspection found sip.py:29 busy lock, runtime.py:35–37 global lock and startup recovery, routing.py:11 one ingress, sip_audio.py:44–48 streaming conversion and storage.py:433–449 plus telegram.py:278–388 snapshot revocation, fencing and backoff. No installed version or runtime timing inferred. Empty database only.

## Decisions and adversaries

* A browser may forge IDs, roles, state and callback data. Bind a random browser transaction to PKCE and a nonce. Resolve issuer and subject before workspace. A pending session has no read authority. Lock invitation then free inventory, rollback on exhaustion. No fourth default.
* A caller controls headers, audio and instructions. Only the gateway supplies the route via a private control channel. Reject disagreement before reserving. Match one binary UUID once. Challenge speech never enters history. No tools or contacts.
* Web serves static assets. API owns sessions and workers. Voice admits and finalizes directly in PostgreSQL. A short serialized admission transaction is acceptable at three lines. Never hold it during media or provider waits. Persist immutable ownership and binding IDs. Expired uncertain work blocks reuse. An ambiguous send stays visible for manual review.
* Scope every private transaction using a local setting. Treat runtime code, host and database administrators as trusted. An application operator gets projections only. No raw media files, request logs, token URLs or content metrics. No inbound public ports beyond a future protected HTTPS origin and separate carrier edge.
* An old backup can undo revocation. Keep recovered copies offline, invalidate all authority and fence old jobs before inspection. Require independent complete suppression evidence before resuming. Binary rollback changes only the affected route after drain. Never migrate legacy data.
* Independent test oracle and required failure cases are the T rows in SPEC.md. Run python checks/matrix.py to inspect the coverage map. Pass --run with one or more offline test IDs to execute the selected suites after lab preparation. A row is open until all its conditions have evidence. L00–L04 remain pending separate authorization.
