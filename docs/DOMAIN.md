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

## Cutover prerequisites

- Verify the apex zone, existing records, operator identity and rollback path before making changes. Preserve unrelated mail records. Keep the approved support mailbox until a verified replacement exists.
- Issue an origin certificate matching the new name and verify SNI, Host, local trust and the deny-by-default tunnel fallback. Configure owner-only protection on /admin, /pilot, /api/v1/admin and /api/v1/operator before making any routes public. Check the public homepage, /login and all 15 localized document paths independently.
- Verify Google ownership and consent branding and register the exact redirect URI https://hellofor.me/api/v1/auth/callback. Reauthenticate on the new origin. Never forward cookies, login codes or OAuth query strings between origins. Verify email delivery and the separate support mailbox without changing the configured SMTP identity during tests.
- Recheck published legal information, payment account URLs and any third-party clients before enabling a paid service. No changes to Stripe or real registrations are part of rehearsal.
- The historical publish and upgrade commands in deploy/server pin earlier archives, domains and certificate paths. They cannot deploy this revision. Preserve those tools with their original releases for rollback. Use the verified domain release below. Never replace the old route during staging.

## Owner-operated migration from the ticket site

Only the pinned ticket installation is supported. Run the new `deploy/server/domain_release.py` from a verified, root-owned release in /opt/cs-operator, using sudo python3 -IB. The script loads the existing installer only after verifying its hash. Leave the old DNS, owner Access application, tunnel, certificate, images and token intact for rollback.

1. Run with `check` to verify the existing images, stopped line and protected paths. This does not switch services.
2. With the default install mode use a separate remotely managed tunnel and owner-only Access application for the apex. For shared tunnel mode follow the alternative below. Match `python3 -B deploy/server/publish.py preview` with your own existing allowlist instead of the example owner. Use HTTPS to site-origin on port 443, both HTTP Host Header and Origin Server Name hellofor.me, CA Pool /etc/site.crt, certificate verification enabled. Leave the connector installation to the script. Verify that an anonymous request for /admin is challenged before installing. Do not remove the existing domain's route.
3. Prepare the Google web client, authorized redirect, testing audience and a dedicated SMTP token for the verified sending address. Run with `install` on a private interactive terminal. Enter the new tunnel UUID, then only its token when prompted, not a shell command. The first owner email becomes the login identity. Confirm it carefully. SMTP and Google credentials must match any previously staged files. Never transmit tokens, API keys or login codes through chat.
4. Sign in by email first. In settings, connect Google for the same verified email. Confirm sign-in from a fresh session. The site remains locked against calls. Check the real public pages and admin challenge separately.
5. The switch briefly interrupts the original website. Automatic rollback covers failures during cutover. If interrupted or if owner verification fails, run with `rollback` from the same directory. It restores the previous API, site and connector, invalidates sessions and retains additive database changes. DNS and Access are not modified by the installer. Restore old operator access with the original procedure. Do not run any carrier commands.

## Shared tunnel alternative for the same operator

Use `reuse` instead of `install` after the same check. Keep the original application destinations and add the same four protected paths under hellofor.me with the same single-owner policy before routing. Leave the root, login and callback public. Confirm the anonymous challenges. Remove only the two confirmed apex parking addresses. Add an additional published route to the existing tunnel with the HTTPS, Host, SNI and CA settings above. Do not change the existing route or install another connector.

The existing token is mounted directly from site-v1/connector. Keep site-v1 even after success. No token prompt or DNS changes occur in reuse mode. Only one origin certificate and website are active at a time. Expect an origin error on the inactive hostname. The old route is for rollback, not redirection. Rollback uses the same command as above. Use the verified transactional sender for Proton submission and test inbox delivery and Google linking manually. No carrier operations are part of this procedure.

## Recovery when the previous public hostname is already retired

Only after separately confirming the old DNS and ingress have been removed, use
`retired` instead of `check` and `reuse` in an interactive owner terminal. This
mode requires the previous name to return EAI_NONAME, verifies the previous
local TLS origin, service images and disabled line, then checks the new Access
challenge before prompts and again before switching. It refuses to overwrite a
pending switch. Run in tmux to survive a lost client. Reattach to the original
session before considering another run. Never log the interactive inputs.

Rollback in this mode restores the old local site and API with the connector
stopped. The previous hostname is not publicly restored. The additive database
changes remain. After fixing the cause, the same retired mode accepts the
stopped connector. Keep site-v1 and its protected connector file.

## Lean+ web-only update

For an existing, healthy hellofor.me installation from 99641ee only.
Use a root-owned, digest-verified release under /opt/cs-operator on SERVER.
Keep the directory and both web images until rollback is no longer needed.
In a persistent terminal, run from that release:

    sudo python3 -IB deploy/server/web_release.py install

This requires the pilot line to be off. It checks the current origin, Google and
email availability and the public Access challenges, then builds only the web
image. Expect brief HTTP unavailability while the web container is replaced.
There are no credential prompts, schema changes or tunnel, DNS or PBX updates.
A failed replacement triggers a restore of the previous web image. After a
hard interruption, or for a manual rollback, use the same release directory:

    sudo python3 -IB deploy/server/web_release.py rollback

The recovery receipt binds this operation to the previous images, off-line
revision and unchanged dependency container IDs. If any changed, inspect the
deployment before proceeding. Do not run a domain migration for a UI rollback.
Afterwards reload the page, open the examples and sign in. Settings, operator
access (for administrators) and sign out are under the profile icon.
