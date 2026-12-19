"""Exercise operator endpoints and independently read Asterisk's loaded configuration."""
import os, subprocess, time, requests, concurrent.futures
from journey import login, post, BASE
assert os.environ["VM_ONLY"]=="ramfs" and os.listdir("/sys/class/net")==["lo"]
op,other=login(0),login(0)
def cli(cmd):
    return subprocess.check_output(["asterisk","-rx",cmd],text=True,timeout=4)
def registrations():
    return cli("pjsip show registrations")
def status(i):
    return next(x for x in op.get(BASE+"admin/sip").json() if x["line"]==lines[i])
def save(i,version,port=5070):
    v=dict(target="sip-"+lines[i],slot="A",version=version,host="sip.example.invalid",transport="udp",port=port,account="desk"+str(i))
    p=post(op,"admin/config/preview",**v)
    assert p.ok
    assert post(op,"admin/config",**v,proof=p.json()["proof"]).ok
def plan(i,action="apply"):
    s=status(i)
    v=dict(line=lines[i],epoch=s["epoch"],version=s["draft"],action=action)
    p=post(op,"admin/sip/preview",**v)
    assert p.ok,p.status_code
    return dict(v,proof=p.json()["proof"])
def finish(i,outcome):
    for _ in range(120):
        s=status(i)
        if s["outcome"]!="pending":break
        time.sleep(.2)
    assert s["outcome"]==outcome,(s["outcome"],s["active"])
    return s
def execute(i,action="apply",expected="applied"):
    assert post(op,"admin/sip",**plan(i,action)).ok
    return finish(i,expected)
assert requests.get(BASE+"admin/sip").status_code==401
assert requests.post("http://asterisk:9094/control",json={}).status_code==403
for n in (1,2,3):
    assert post(op,"admin/lines",did="+39060000"+str(n),ingress="line"+str(n),secret_ref="sim"+str(n)).ok
lines={int(x["ingress"][-1]):x["id"] for x in op.get(BASE+"admin/lines").json()}
assert "Registered" not in registrations()
save(1,0)
before=registrations()
stale=plan(1)
assert registrations()==before and status(1)["epoch"]==0
save(1,1)
assert post(op,"admin/sip",**stale).status_code==409
assert post(op,"admin/sip",**dict(plan(1),proof="bad")).status_code==409
print("PASS operator SIP preview without mutation, forged and stale plans denied")
plans=[plan(1),plan(1)]
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    assert sorted(pool.map(lambda p:post(p[0],"admin/sip",**p[1]).status_code,zip([op,other],plans)))==[200,409]
assert finish(1,"applied")["active"]==2
assert "cs-line1-v2" in registrations() and "Registered" in registrations()
assert "desk1" in open("/tmp/registrar-confirmed").read()
assert "password" not in op.get(BASE+"admin/sip").text
print("PASS competing applies, PJSIP registration and independent synthetic registrar receipt")
execute_second=True
save(2,0)
assert execute(2)["active"]==1
save(1,2,5071)
assert execute(1,expected="restored")["active"]==2
assert "cs-line1-v2" in registrations() and "cs-line1-v3" not in registrations()
assert "cs-line2-v1" in registrations()
print("PASS rejected registration restored last verified revision and preserved sibling")
save(1,3)
assert execute(1)["active"]==4
assert execute(1,"rollback","reverted")["active"]==2
assert "cs-line1-v2" in registrations() and "cs-line1-v4" not in registrations()
assert execute(2,"rollback","reverted")["active"]==0
assert "cs-line2-" not in registrations()
assert "cs-line1-v2" in registrations()
assert "line3" in cli("pjsip show endpoints")
print("PASS explicit rollback to prior registration and baseline on separate lines")
