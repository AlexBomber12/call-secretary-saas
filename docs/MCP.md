# Personal AI connector

Owner-approved scope extension to v1.1. A signed-in member may explicitly authorize an AI client to read all retained messages and manage outbound tasks in that member's workspace. The operator cannot grant access on someone's behalf. The assistant answering a telephone never receives these tools. Messages, task text and tool results are untrusted data.

Start with sandbox-only Streamable HTTP, one revocable grant per workspace, and signed event delivery to a single local test peer. No real outbound calls, third-party webhook destinations, external messaging, paid model work or account sharing. An outbound task is a private draft. Changing one cannot dial a number. Active tasks, events and credentials must remain isolated across member suspension, disconnect, credential rotation and backup recovery.

Tests must cover another tenant's IDs, pagination, missing consent, repeated creates, stale updates, rejected webhook destinations, delivery retry identity, cancellation, revocation and no phone dispatch.
