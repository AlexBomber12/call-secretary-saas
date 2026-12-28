"""End-to-end tests against the isolated signed OIDC peer and mail sink."""
import time
import requests
from journey import BASE, ORIGIN, login, post, callback_for


def cookies(s):
    for c in s.cookies:
        c.secure = False
    return s


def finish_google(s, who):
    url = post(s, "auth/start", link=True).json()["url"]
    cb = s.get(url.replace(ORIGIN, "http://peer:8000") + "&who=" + str(who), allow_redirects=False)
    return cb.headers["Location"].replace(ORIGIN, "http://api:8080")


def mail(s, n, **args):
    sink = "http://peer:8000/test-mail"
    count = len(requests.get(sink).json())
    address = f"u{n}@example.invalid"
    assert post(s, "auth/email/start", email=address, **args).ok
    for _ in range(50):
        box = requests.get(sink).json()
        if len(box) == count + 1:
            assert box[-1]["email"] == address
            return box[-1]["code"]
        time.sleep(.1)
    raise AssertionError("mail not received")


def verify(s, code):
    r = post(cookies(s), "auth/email/verify", code=code)
    cookies(s)
    return r.status_code


def invite(n):
    return post(op, "admin/invitations", email=f"u{n}@example.invalid",
                internal=True, outbound_only=True).json()["invite"]


for _ in range(80):
    try:
        if requests.get(BASE+"me").status_code == 401 and requests.get("http://peer:8000/keys").ok:
            break
    except requests.RequestException:
        pass
    time.sleep(.3)
op = login(0)
assert post(requests.Session(),"auth/start",link=True).status_code == 403
member = requests.Session()
assert verify(member,mail(member,61,invite=invite(61))) == 200
assert post(member,"enrollment/claim").ok
cookies(member)
before = member.get(BASE+"assistant").json()
s, callback = callback_for(61)
assert s.get(callback,allow_redirects=False).status_code == 403
bad = finish_google(member,62)
assert member.get(bad,allow_redirects=False).status_code == 403
good = finish_google(member,61)
assert requests.get(good,allow_redirects=False).status_code == 403
old = requests.Session()
old.cookies.update(member.cookies)
assert member.get(good,allow_redirects=False).status_code == 303
assert old.get(BASE+"me").status_code == 401
assert old.get(good,allow_redirects=False).status_code == 403
linked = login(61)
assert linked.get(BASE+"assistant").json() == before
assert linked.get(BASE+"admin/members").status_code == 403
assert linked.get(BASE+"auth/methods").json() == {"email":True,"google":True,"address":"u61@example.invalid"}
assert post(linked,"auth/start",link=True).status_code == 403
member2 = login(62,invite(62))
assert post(member2,"enrollment/claim").ok
cookies(member2)
code = mail(member2,62,link=True)
stolen = requests.Session()
for c in member2.cookies:
    if c.name == "__Host-mail":
        stolen.cookies.set_cookie(c)
assert verify(stolen,code)==403
assert verify(member2,code)==200
assert verify(member2,code)==403
assert member2.get(BASE+"auth/methods").json()["email"]
assert member2.get(BASE+"admin/members").status_code==403
# PostgreSQL compares issued to wall time. WSL can step it backwards while
# a monotonic sleep is in progress. Never retry a rejected code request.
started = time.monotonic()
eligible = time.time() + 61
sink = "http://peer:8000/test-mail"
delivered = len(requests.get(sink).json())
early = requests.Session()
assert post(early, "auth/email/start", email="u62@example.invalid").ok
time.sleep(61)
while time.time() < eligible:
    assert time.monotonic() - started < 90, "mailbox clock did not advance"
    time.sleep(.1)
assert len(requests.get(sink).json()) == delivered, "cooldown bypass"
assert time.monotonic() - started >= 61
again = requests.Session()
assert verify(again, mail(again,62)) == 200
assert again.get(BASE+"assistant").json() == member2.get(BASE+"assistant").json()
assert again.get(BASE+"admin/members").status_code==403
assert post(op,"admin/members/"+next(x["id"] for x in op.get(BASE+"admin/members").json() if x["email"]=="u61@example.invalid")+"/access",disabled=True,version=0).ok
assert linked.get(BASE+"me").status_code == 401
s, callback = callback_for(61)
assert s.get(callback,allow_redirects=False).status_code == 403
print("PASS explicit two-way login linking, no implicit email match, replay, rotation, scope and suspension")

# Exercise the MIME sender and both subjects against the isolated SMTP peer.
draft = dict(provider="proton", sender="login@example.invalid", slot="B", version=0)
proof = post(op, "admin/mail/check", **draft).json()["proof"]
assert post(op, "admin/mail", **draft, proof=proof).ok
assert post(op, "admin/mail/test", version=1).json()["outcome"] == "accepted"
fresh = requests.Session()
assert verify(fresh, mail(fresh, 63, invite=invite(63))) == 200
assert requests.get("http://peer:8000/test-mail").json()[-1]["contract"] == "proton-smtp"
print("PASS branded SMTP test and sign-in messages")
