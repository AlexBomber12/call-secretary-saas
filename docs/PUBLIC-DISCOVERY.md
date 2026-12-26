# Public discovery

Scope: the invitation-only, free web pilot with calling disabled. Keep the existing Russian root and use /it/ and /en/ as stable localized links. Public URL language wins over device preferences. Restore the private preference after authentication. Public support, privacy, terms, cancellation and cookie pages each have three translations. Never generate searchable documents from account, invitation, conversation or operator data.

## Verification

From web/ with Node 24, npm ci and Playwright Chromium installed (or BROWSER_PATH set to local Chrome):

```sh
npm ci --prefix qa --ignore-scripts --no-audit
VITE_SERVER_SITE=1 npm run build
npm run discovery
npm run lighthouse
python3 -B ../checks/test_discovery.py
sh qa/proxy.sh
```

The proxy smoke test requires the pinned Nginx image already cached in Docker, the OpenSSL command and a Linux shell. It runs without a network or published ports and creates a temporary self-signed certificate. The other audits use loopback and an anonymous fixture. Lighthouse reports stay in test-results. Its Best Practices score includes the intentional authentication challenge on /api/v1/me. Do not mask HTTP failures. CI checks the 18-URL allowlist, language links, canonical URLs, crawlable HTML without JavaScript, structured data, sign-in isolation, axe and Lighthouse SEO and accessibility. Run the normal browser suite on a fresh default build, and the closed suite on a fresh VITE_SERVER_PREP=1 build. Neither publishes the pilot sitemap.

## Release boundary

Only the full site has a prerendered index.html and a separate app.html for login, admin and pilot. Never ship this build behind the old catch-all. A previous pilot can mount its own proxy configuration over the image. During a separately authorized release, generate a **new** file using python3 deploy/server/discovery_proxy.py EXISTING.cfg CANDIDATE.cfg. It refuses to overwrite an existing file or rewrite unrecognized guards. Review the diff, retain the pilot method restriction, validate in isolation and bind the candidate read-only with the candidate image. Preserve old image and mount together for rollback. The original web release helper is pinned to older images and does not perform this migration. Do not change Access, provider credentials or telephony.

Verify HTTPS response codes and types on /robots.txt and /sitemap.xml. Compare the public documents against the local allowlist. Check a missing URL returns 404, private paths stay protected, and no search engine receives a challenge on public pages. Verify the domain separately in Google Search Console and Bing Webmaster Tools, submit https://hellofor.me/sitemap.xml once it is available, then inspect each homepage. Check canonical selection, crawl failures and impressions by language. Measure AI citations separately with a dated set of independent questions. Do not equate Lighthouse, crawler traffic or a submitted sitemap with actual inclusion.

Public pages use the same content for people and crawlers. No new tracking, fabricated endorsements or implied live calls. No special crawler-specific training policy has been introduced. Public robots rules are advisory. Authentication and operator authorization remain mandatory.

References: [Google AI search guidance](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide), [Google sitemap submission](https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap), [OpenAI crawlers](https://developers.openai.com/api/docs/bots).
## Measuring invitation requests

Use the verified release under /opt/cs-operator/hello-discovery-v1 (root only).
Run deploy/server/interest_release.py with sudo python3 -IB and one argument.
The install command builds the website, starts the isolated cs-interest worker,
and replaces only the web service. A failed cutover attempts to restore the
previous web image and proxy. The rollback command requires the saved images
and unchanged dependencies. Keep the release and worker for retention even
after rollback. Never rerun install over an interrupted release.

- count shows totals by optional preference and language. This measures unique
  unverified email addresses in a rolling 90-day window. It cannot measure
  unique people, conversion rate or willingness to pay.
- contacts is for the owner in a private terminal only. Do not copy addresses
  into tickets, analytics or logs. There is no public list or automated mailing.
- forget reads one address from standard input. After sudo -v, use a silent
  read into a shell variable, pipe it to the command and unset the variable.
  Follow the privacy notice for withdrawal and use only for invitation requests.

The worker stores the normalized email, language, preference, consent version
and timestamp in /opt/cs-operator/interest-v1/data. It expires entries at startup
and hourly. Duplicates do not extend retention. No address verification,
account creation, marketing opt-in or call is triggered. Monitor worker health
and investigate sustained HTTP 429 or 503 responses. The service caps intake
at 500 new addresses in 24 hours and 10,000 retained entries. The proxy trusts
the Cloudflare client IP header only behind the existing isolated tunnel.

Run node checks/interest.mjs and python3 -B checks/test_interest_release.py.
On an isolated Linux Docker host with the pinned images cached, OpenSSL and a
full site build, run python3 -B checks/interest_proxy.py as root. The test
generates a temporary certificate and checks the upgraded proxy against the
real worker with a synthetic address.

After publication, verify the hellofor.me domain in Google Search Console
and submit https://hellofor.me/sitemap.xml. Import the verified property in
Bing Webmaster Tools and check the sitemap there. No paid integration or
in-page analytics script is required.
