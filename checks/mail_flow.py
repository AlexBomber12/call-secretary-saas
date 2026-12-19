"""Private NIC-less VM only. Read synthetic mail directly from the isolated sink."""
import concurrent.futures, os, requests, subprocess, time
from journey import BASE, login, post

assert os.environ["VM_ONLY"]=="ramfs" and os.listdir("/sys/class/net")==["lo"]
op=login(0)
address="member@example.invalid"
def sql(query):
    return subprocess.check_output(["psql","-XAt","-v","ON_ERROR_STOP=1","-c",query]).decode().strip()

def start(email=address,invite=""):
    s=requests.Session()
    r=post(s,"auth/email/start",email=email,invite=invite)
    assert r.status_code==200 and r.json()=={"ok":True}
    for c in s.cookies:
        c.secure=False
    return s

def inbox():
    return requests.get("http://peer:8000/test-mail").json()

def latest(n):
    for _ in range(40):
        messages=inbox()
        if len(messages)==n:
            code=messages[-1]["code"]
            assert len(code)==6 and code.isdigit()
            return code
        time.sleep(.05)
    raise AssertionError("mail count")

def verify(s,code):
    return post(s,"auth/email/verify",code=code).status_code

def advance():
    sql("update mail_codes set issued=now()-interval '61 seconds'")

assert post(op,"admin/lines",did="+390600001",ingress="line1",secret_ref="sim1").ok
start()
start("u0@example.invalid")
invite=post(op,"admin/invitations",email=address).json()["invite"]
start("other@example.invalid",invite)
assert inbox()==[]
s=start(invite=invite)
code=latest(1)
assert inbox()[-1]["contract"]=="postmark-email"
print("PASS local recipient, sender, authentication and transactional email wire contract")
import sys
display=subprocess.run([sys.executable,"/checks/manual.py","mail"],input=address+"\n",text=True,capture_output=True)
assert display.returncode==0 and code in display.stdout
print("PASS terminal-only synthetic mailbox lookup")
assert verify(requests.Session(),code)==403
start(invite=invite)
assert len(inbox())==1
wrong="000000" if code!="000000" else "111111"
for _ in range(5):
    assert verify(s,wrong)==403
assert verify(s,code)==403
advance()
s=start(invite=invite)
code=latest(2)
sql("update mail_codes set expires=now()-interval '1 second'")
assert verify(s,code)==403
advance()
s=start(invite=invite)
code=latest(3)
advance()
fresh=start(invite=invite)
next_code=latest(4)
assert verify(s,code)==403
def twin(_):
    client=requests.Session()
    client.cookies.update(fresh.cookies)
    return verify(client,next_code),client
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    results=list(pool.map(twin,range(2)))
assert sorted(x[0] for x in results)==[200,403]
s=next(c for status,c in results if status==200)
for c in s.cookies:
    c.secure=False
assert s.get(BASE+"me").json()["pending"]
assert post(s,"enrollment/claim").ok
for c in s.cookies:
    c.secure=False
assert s.get(BASE+"line").json()["did"]=="+390600001"
assert not s.get(BASE+"me").json()["admin"]
assert s.get(BASE+"admin/vault").status_code==403
assert post(s,"admin/vault",target="google",slot="B",version=0,generation=1).status_code==403
assert post(s,"logout").ok
advance()
s=start()
assert verify(s,latest(5))==200
for c in s.cookies:
    c.secure=False
assert s.get(BASE+"line").json()["did"]=="+390600001"
advance()
start()
assert len(inbox())==5
# The sixth request above must remain blocked. Advance the fixture window for SMTP.
assert sql("select sends from mail_codes where email='member@example.invalid'")=="5"
sql("update mail_codes set window_start=now()-interval '61 minutes'")
from smtp_flow import exercise
exercise(op,s,start,advance,verify,inbox,latest)
m=op.get(BASE+"admin/members").json()[0]
assert post(op,"admin/members/"+m["id"]+"/access",disabled=True,version=0).ok
assert s.get(BASE+"me").status_code==401
rev=post(op,"admin/invitations",email="rev@example.invalid").json()
r=start("rev@example.invalid",rev["invite"])
c=latest(7)
sql("update invites set used=true")
assert verify(r,c)==403
print("PASS email invitation, neutral denial, browser binding, expiry, attempt cap, resend and single-use race")
print("PASS transactional claim, returning email login, role isolation, suspension and invite revocation")
