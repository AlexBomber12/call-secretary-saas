#!/bin/sh
# From web/ after a site build, using only the local, pinned server image.
set -eu
image=$(awk '/^FROM nginx:.* AS web[[:space:]]*$/ {print $2}' ../deploy/server/Dockerfile)
test -n "$image"
tmp=$(mktemp -d)
trap 'rm -f "$tmp/cert" "$tmp/tls"; rmdir "$tmp"' EXIT
(cd "$tmp" && "${OPENSSL:-openssl}" req -new -x509 -nodes -days 1 -newkey rsa:2048 -subj /CN=hellofor.me -keyout tls -out cert 2>/dev/null)
docker run --pull never --network none --rm --entrypoint sh \
  -v "$PWD/build:/srv/site:ro" -v "$PWD/../deploy/server/runtime/site.cfg:/etc/nginx/nginx.conf:ro" \
  -v "$tmp:/run/secrets:ro" "$image" -ec '
 trap "cat /tmp/log" EXIT
 nginx -t
 nginx
 get() { wget -S -O- --no-check-certificate --header="Host: hellofor.me" "https://127.0.0.1$1" 2>/tmp/log; }
 get / > /tmp/home
 grep -q "<h1" /tmp/home
 get /robots.txt | grep -q "Sitemap:"
 grep -qi "Content-Type: text/plain" /tmp/log
 get /sitemap.xml | grep -q "<urlset"
 grep -qi "Content-Type: .*xml" /tmp/log
 for l in en it; do get /$l/ | grep -q "lang=\"$l\""; done
 for path in /login /admin /pilot; do
  get "$path" > /tmp/shell
  cmp /tmp/shell /srv/site/app.html
  grep -qi "X-Robots-Tag: noindex" /tmp/log
 done
 for path in /missing-page /app.html; do
  if get "$path" > /dev/null; then exit 1; fi
  grep -q "404" /tmp/log
 done
 trap - EXIT
 echo "PASS public routes, types, private shells, 404"
'