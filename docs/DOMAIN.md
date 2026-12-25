# hellofor.me domain rehearsal

The intended origin is https://hellofor.me with no www prefix. Do not follow links to the live domain to run these checks. The site test resolves the apex inside a disposable Docker network. No public service or customer data is needed.

## Offline checks

Run from the repository root in an isolated Linux lab with Docker Compose and Python.

```sh
python3 -B checks/test_server_site.py
python3 -B deploy/server/test_publish.py
python3 -B deploy/server/publish.py preview
python3 -B checks/plugin.py --origin https://hellofor.me
python3 -B checks/pilot_runtime.py --site
python3 -B offline/compose.py identity
```

The preview prints an example only. The placeholder owner must never be used in a real policy. The plugin build writes an archive locally and does not install it. The site profile does not expose MCP or enable live calls. The OAuth scope and tool names are stable. Existing plugin installations should be assessed separately for reauthorization.

## Separate future cutover

- Verify the apex zone, existing records, operator identity and rollback path before making changes. Preserve unrelated mail records. Keep the approved support mailbox until a verified replacement exists.
- Issue an origin certificate matching the new name and verify SNI, Host, local trust and the deny-by-default tunnel fallback. Configure owner-only protection on /admin, /pilot, /api/v1/admin and /api/v1/operator before making any routes public. Check the public homepage, /login and all 15 localized document paths independently.
- Verify Google ownership and consent branding and register the exact redirect URI https://hellofor.me/api/v1/auth/callback. Reauthenticate on the new origin. Never forward cookies, login codes or OAuth query strings between origins. Verify email delivery and the separate support mailbox without changing the configured SMTP identity during tests.
- Recheck published legal information, payment account URLs and any third-party clients before enabling a paid service. No changes to Stripe or real registrations are part of rehearsal.
- The historical publish and upgrade commands in deploy/server pin earlier archives, domains and certificate paths. They cannot deploy this revision. Preserve those tools with their original releases for rollback. Prepare a separately approved release and migration before changing the existing installation. Do not repoint the old tunnel or reuse old cloud state.
