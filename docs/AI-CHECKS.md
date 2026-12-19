# Operator and personal AI regression record

19 December 2026. Use the [lab prerequisites](LAB.md) and [closed rehearsal](SERVER.md). All data synthetic. Application revision b01ada80f1a2f63c5f192216e42495d350c7ba6e. Revision a773ea2bc4f85da43055b60ff0a4aa70b85682a2 changes only three browser presence checks. Later documentation commits do not change runtime code.

| Local command | Result | Observation |
|---|---|---|
| python checks/run.py fast | PASS | [12 checks](evidence/ai-fast.json) including the locked release guard, generated types, Svelte and six viewport tests. |
| python checks/run.py mcp faults | PASS | [Both suites](evidence/ai-mcp-faults.json). Personal message access and task changes, signed callback challenge, lost acknowledgement, unsubscribe, expiry, suspension and disconnect. Separate fault suite includes ambiguous Telegram acceptance, no resend, scoped isolation and two restore points. |
| python checks/run.py browser full | FAIL browser, PASS full | [Initial result](evidence/ai-browser-full.json). Chromium returned a DOM object across the debugging interface at step 9. The Python wait did not recognize its presence after reload. The independent full run completed 100 valid calls, 33 overlapping triples, 200 foreign denials and two swapped media rejections. All 100 markers matched the private browser inboxes. No cross-user exposure observed. |
| python checks/run.py browser | PASS | [Rerun on a773ea2](evidence/ai-browser.json). Evaluate existence in the page and return booleans. Same consent, key length, reload, non-disclosure and revoke expectations. Member suspension persisted across reload, with separate operator and member views. |
| python3 checks/server_prep.py test | PASS | [Compose probes](evidence/ai-server.txt) on a clean local archive in WSL. Services had no external route. Release binaries refused to serve live traffic, the site remained closed and Asterisk was unregistered. Lab project removed, temporary engine and relay stopped. |

Initial operator and MCP probes failed before implementation. A subsequent grant read failed under the restricted database role. An independent read-only Codex review identified the row-lock permission requirement. The limited permission and revocation ordering were checked with the real local database and synthetic event receiver.

The [original T01–T17 matrix](EVIDENCE.md) records its own baseline. This is a targeted regression run. Hosted OAuth, real AI wake-up, live provider configuration and dialing are BLOCKED pending implementation and separate authorization. L01 has partial inventory only. All L00–L04 gates remain open.
