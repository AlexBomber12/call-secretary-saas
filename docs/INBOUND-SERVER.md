# Private inbound pilot

T04, T06, T16, T17. The existing registration-only deployment must keep refusing calls.
Only the dedicated inbound overlay may accept a receive command for the pinned active
assignment. No implicit owner, dial path, user-selected upstream or Telegram dispatch.
Check the revision before admission. Rolling back must close admission first, preserve
the current conversation, withdraw registration and retain the inbox across restarts.
A restarted gateway must never replay a pending start. Verify both the registrar and
the user-visible result independently. No production changes in this exercise.

Before provider use require an internal, disposable release rehearsal, a synthetic
caller and a separate explicit two-conversation budget. No model key in the application,
PBX, image, logs or test data. A lost provider receipt is not a reason to redial.
No real carrier, DNS changes or mobile forwarding are part of this test.
