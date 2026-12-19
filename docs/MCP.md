# Personal AI connector

Owner-approved scope extension to v1.1. A signed-in member may explicitly authorize an AI client to read all retained messages and manage outbound tasks in that member's workspace. The operator cannot grant access on someone's behalf. The assistant answering a telephone never receives these tools. Messages, task text and tool results are untrusted data.

Start with sandbox-only Streamable HTTP, one revocable grant per workspace, and signed event delivery to a single local test peer. No real outbound calls, third-party webhook destinations, external messaging, paid model work or account sharing. An outbound task is a private draft. Changing one cannot dial a number. Active tasks, events and credentials must remain isolated across member suspension, disconnect, credential rotation and backup recovery.

## Connection through an app

In the browser lab, an app starts discovery at the protected resource `/api/v1/mcp/rpc`. Sign in with the intended personal account, review the client and requested access, then approve or deny. The client receives a short-lived authorization code and trades it with its S256 verifier. No manual token entry is needed. The website can revoke access under My AI. Approval replaces any prior connection and subscriptions for the workspace. Denial leaves them alone. Grant only to a trusted app because the permission includes reading every retained message and writing drafts.

The [OpenAI Apps authentication guide](https://developers.openai.com/apps-sdk/build/auth/) informs this single-client implementation. The fixture accepts only the local client document and exact local redirect. There is no arbitrary metadata fetch or dynamic registration. The code names the intended ChatGPT client and callback for future qualification. Hosted discovery, compatibility with the actual redirect and scopes, and active event delivery to ChatGPT have **not** been tested. There is no public app URL to install yet.

A pending request lasts ten minutes. The form proof depends on the browser login and a separate HttpOnly request cookie. Codes expire in 90 seconds. Bearers have a 15-minute ceiling and require the exact resource. Refresh rotates within a fixed 24-hour authorization window. Replaying a spent refresh token revokes that grant. Clients must serialize refresh and request fresh consent on failure. Never log authorization queries or redirect URLs. Run `python checks/run.py mcp browser` with the lab prepared to exercise protocol and browser separately.

## Manual lab client

In the synthetic website sign in as an enrolled member, open Settings and find My AI · MCP. Read the scope, opt in and press Create key. Copy the key once to a local test client. Do not paste it into chat, web forms, shell history, screenshots, tracked files or a remote client. The website does not persist the clear value. Losing it requires revocation and a fresh grant. Access ends after 24 hours or earlier on revocation, suspension or line disconnect. Signing out of the web session is separate from disconnecting an authorized client. A copy already retrieved by a client cannot be recalled.

Use the same panel to review the 30 newest outbound tasks and cancel a draft. The authorized client can paginate through the entire retained history. Tasks are private textual drafts with a version and cancellation state. No dialer, queue for telephone dispatch, scheduler or number resolution is connected. Retention for these new drafts and final erasure policy must be defined before a pilot.

## Local wire contract

* This is a sandbox implementation of the initialization-based [MCP Streamable HTTP transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports). The local endpoint is `POST /api/v1/mcp/rpc`. Send an Authorization Bearer header, JSON content type and Accept for JSON and event streams. No Origin or Cookie. One JSON-RPC request per POST, JSON response or 202 for a notification. No SSE, batching, browser session fallback or public listener. Use the lab's own temporary certificate when testing from the host.
* Negotiate `2025-11-25` via initialize and send notifications/initialized. Discover tools with tools/list. Each tools/call accepts a name and arguments. Responses contain JSON encoded as text. Unknown fields in tool arguments are rejected. No client-supplied workspace, recipient, callback hostname or operator role is accepted as authority.
* list_messages and list_tasks take optional limit (1–30) and cursor from the previous next value. get_message takes id and returns the scoped transcript. create_task takes title and idempotency_key (UUID). An identical retry returns the existing task. Changing the original request under that key fails. update_task takes id, version, title and state (draft or cancelled). Stale or terminal changes fail. The client must treat message content as untrusted.
* Authenticated website routes GET, POST and DELETE /api/v1/mcp inspect, issue and revoke the grant. POST requires consent set to true and replaces any prior grant. Only its digest is stored. GET /api/v1/tasks and POST /api/v1/tasks/{id}/cancel are scoped to the website member. The OpenAPI document describes the HTTP boundary. Use tools/list for the MCP tool schemas.

## Updates

The separate Events Lab informed the design. This project neither calls that service nor imports its credentials. The [OpenAI MCP Events guide](https://developers.openai.com/plugins/build/mcp-events) describes the extension. The synthetic events/list catalog has one event, secretary.updated, with empty arguments. A single events/subscribe grant uses a signed challenge and a fixed fixture URL, https://receiver.example.invalid/mcp. The URL is never fetched. An internal, isolated HTTP test receiver verifies the timestamp, exact body and HMAC signature with the disposable test key. Arbitrary URLs and keys fail closed. No client webhook secrets are stored in the application database.

After subscription, changing a task or recording a summary enqueues an event transactionally. A delivery contains the record ID, kind and version plus protocol metadata, with no text, phone or email. Re-read the item using current authorization. Retry the same event ID at most four attempts in total. Recipients must deduplicate and handle reordering. An expired or deleted subscription cannot recover prior queued deliveries. Unsubscribe uses the same tuple without a secret. Revocation cascades through pending rows. An in-flight bounded delivery may complete before revocation commits. The restore drill drops all grants and subscriptions, blocks account logins and requires manual review.

Run `python3 checks/run.py mcp` after the [VM preparation](LAB.md). The disposable receiver intentionally loses its first acknowledgement. A repeated event must have identical content and ID. The test also covers cross-owner IDs, pagination, consent, repeated creates, stale edits, non-fixture callback denial, cancellation, unsubscribe, expiry, rotation, suspension and disconnect.

## Release boundary

This is a protocol rehearsal with synthetic identities and a private receiver. Hosted ChatGPT discovery and authorization, production key custody and rotation, public HTTPS delivery with validated destinations, retry operations and end-to-end wake-up of a hosted AI remain unverified. A callback accepted by a local receiver is no evidence that a new hosted execution began. Before enabling any of these, require a separate security review and live authorization. Real outbound calls remain outside the approved scope.
