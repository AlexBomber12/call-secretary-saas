# Mailbox identity and provider secrets

Extension to v1.1 T02, T03, T08, T14 and T17. Synthetic lab only. No public mailbox, real keys or deployment.

E01. A new invited member can choose a six-digit mailbox code instead of Google. Use the existing pending session and transactional claim path. Subsequent sign-in needs no invitation. Do not join accounts by matching address, admit administrators or bypass suspension. Existing Google users keep Google sign-in.
E02. A code is valid for one request in the initiating browser, for five minutes and at most five guesses. Keep only a keyed verifier. Rate-limit sends and make start responses neutral. Recheck invitation and membership at verification. A fresh code invalidates its predecessor. Two simultaneous submissions can issue at most one session. Clear pending code state on isolated restore.
V01. Keep wrapping keys outside PostgreSQL. Separate voice and API decryption authority. Never put the secret value in browser requests, logs, audit or a configuration projection. Reject changed ciphertext and substitution between slots. Test with disposable material.
V02. Stage only an inactive provider credential. Require an operator, reject stale revisions, invalidate previews after replacement and activate using existing versioned controls. Roll back to the untouched slot as a new profile revision. Never replay a delivery on key change. Release must remain interlocked.
