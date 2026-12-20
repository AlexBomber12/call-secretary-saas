"""Synthetic client, no Internet and no bearer output."""

import subprocess
import os, requests, secrets, hashlib, base64, urllib.parse as u
from journey import BASE, ORIGIN, login, post

assert os.environ["VM_ONLY"] == "ramfs" and os.listdir("/sys/class/net") == ["lo"]
a, b = login(1), login(2)
rpc = BASE + "mcp/rpc"
root = "http://api:8080/.well-known/"
resource = ORIGIN + "/api/v1/mcp/rpc"
assert (
    requests.get(root + "oauth-protected-resource/api/v1/mcp/rpc").json()["resource"]
    == resource
)
meta = requests.get(root + "oauth-authorization-server").json()
assert meta["issuer"] == ORIGIN and meta["code_challenge_methods_supported"] == ["S256"]
assert meta["authorization_response_iss_parameter_supported"]


def messages(key):
    return requests.post(
        rpc,
        headers={"Authorization": "Bearer " + key},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "list_messages", "arguments": {}},
        },
    )


assert "resource_metadata" in messages("invalid").headers["WWW-Authenticate"]
client = ORIGIN + "/oauth/client.json"
callback = ORIGIN + "/connector_platform_oauth_redirect"
verifier = secrets.token_urlsafe(40)
challenge = (
    base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    .decode()
    .rstrip("=")
)
base = dict(client_id=client, resource=resource)
params = dict(
    base,
    response_type="code",
    redirect_uri=callback,
    state=secrets.token_urlsafe(),
    code_challenge=challenge,
    code_challenge_method="S256",
    scope="secretary",
)


def start(s, **changes):
    return s.get(
        BASE + "oauth/authorize", params=params | changes, allow_redirects=False
    )


for bad in [
    dict(redirect_uri=callback + ".bad"),
    dict(resource=ORIGIN),
    dict(scope="admin"),
    dict(code_challenge_method="plain"),
    dict(client_id="https://bad.invalid"),
]:
    assert start(a, **bad).status_code == 400


def consent(s, allow=True, **options):
    assert start(s).status_code == 303
    for c in s.cookies:
        c.secure = False
    q = s.get(BASE + "oauth/request").json()
    assert q["pending"] and q["client"] == client
    assert (
        post(
            b if s is a else a, "oauth/consent", ticket=q["ticket"], allow=True
        ).status_code
        == 403
    )
    r = post(s, "oauth/consent", ticket=q["ticket"], allow=allow, **options)
    assert r.ok, r.status_code
    assert post(s, "oauth/consent", ticket=q["ticket"], allow=allow).status_code == 403
    url = r.json()["url"]
    assert url.startswith(callback + "?")
    v = u.parse_qs(u.urlsplit(url).query)
    assert v["state"] == [params["state"]] and v["iss"] == [ORIGIN]
    return v


assert consent(a, False)["error"] == ["access_denied"]


def exchange(**kw):
    return requests.post(BASE + "oauth/token", data=base | kw)


def grant(s, **options):
    v = consent(s, **options)
    f = dict(
        grant_type="authorization_code",
        code=v["code"][0],
        code_verifier=verifier,
        redirect_uri=callback,
    )
    assert exchange(**dict(f, code_verifier=verifier + "x")).status_code == 400
    assert exchange(**dict(f, resource=ORIGIN)).status_code == 400
    t = exchange(**f)
    assert t.ok, t.status_code
    assert exchange(**f).status_code == 400
    return t.json()


narrow = grant(a)
assert "error" in messages(narrow["access_token"]).json()
assert a.get(BASE + "mcp").json()["history"] is False
t = grant(a, history=True)
assert a.get(BASE + "mcp").json()["history"] is True
assert "marker-8" in messages(t["access_token"]).text
other = grant(b, history=True)
assert "marker-8" not in messages(other["access_token"]).text
print(
    "PASS OAuth discovery, state, consent, PKCE, client and audience binding, code replay and isolation"
)


def renew(token):
    return exchange(grant_type="refresh_token", refresh_token=token["refresh_token"])


subprocess.run(["psql","-Xq","-v","ON_ERROR_STOP=1","-c","update ai_grants set access_until=now()-interval '1 second'"],check=True)
assert messages(t["access_token"]).status_code == 401
new = renew(t).json()
assert messages(t["access_token"]).status_code == 401
assert messages(new["access_token"]).ok
assert renew(t).status_code == 400
assert messages(new["access_token"]).status_code == 401
assert b.delete(BASE + "mcp", headers={"Origin": ORIGIN, "X-CSRF": "1"}).ok
assert renew(other).status_code == 400
assert messages(other["access_token"]).status_code == 401
print("PASS refresh rotation, replay containment and website revocation")
