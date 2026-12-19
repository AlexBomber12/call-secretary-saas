"""Only after a successful NIC-less VM journey and personal MCP suite."""
import requests, time
import os, subprocess, concurrent.futures
from journey import login, post, BASE
from caller import call

assert os.environ["VM_ONLY"] == "ramfs" and os.listdir("/sys/class/net") == ["lo"]
op, other, member = login(0), login(0), login(1)
path = "admin/config"
def sql(q):
    return subprocess.check_output(["psql","-XAt","-c",q]).decode().strip()

def preview(v):
    r = post(op,path+"/preview",**v)
    assert r.ok, r.status_code
    return r.json()

def apply(v):
    plan = preview(v)
    assert post(op,path,**v,proof=plan["proof"]).ok
    return plan

assert member.get(BASE+path).status_code == 403
assert op.get(BASE+path).json()==[]
key = dict(target="realtime",version=0,slot="B")
assert post(member,path,**key).status_code==403
assert post(op,path+"/preview",**key,secret="forbidden").status_code==422
assert post(op,path+"/preview",**dict(key,slot="../key")).status_code==422
before = sql("select count(*) from audit")
proof = preview(key)["proof"]
assert sql("select count(*) from audit")==before and op.get(BASE+path).json()==[]
assert post(op,path,**dict(key,slot="A"),proof=proof).status_code==409
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    assert sorted(pool.map(lambda s: post(s,path,**key,proof=proof).status_code,[op,other]))==[200,409]
for target in ["google","responses","telegram"]:
    apply(dict(key,target=target))
assert login(0).get(BASE+path).ok
print("PASS operator-only provider rotation, dry run, tamper and concurrent stale write")
lines = op.get(BASE+"admin/lines").json()
line = next(x for x in lines if x["state"]=="active")
sip = dict(target="sip-"+line["id"],version=0,slot="B",host="sip.example.invalid",port=5061,transport="tls",account="desk1")
assert post(op,path+"/preview",**sip).status_code==409
assert post(op,"admin/lines",did="+390600004",ingress="line4",secret_ref="sim4").ok
new = next(x for x in op.get(BASE+"admin/lines").json() if x["ingress"]=="line4")
sip["target"]="sip-"+new["id"]
for bad in [dict(host="bad\n[auth]"),dict(port=65536),dict(transport="udp;"),dict(account="x@evil")]:
    assert post(op,path+"/preview",**(sip|bad)).status_code==422
assert "server_uri=sip:sip.example.invalid:5061" in apply(sip)["registration"]
print("PASS isolated PJSIP preview, inactive line and directive validation")
tariff=dict(target="tariff",version=0,input=4,output=8,context=2,transcription=4,summary=5,fixed=1)
assert post(op,path+"/preview",**dict(tariff,input=0)).status_code==422
assert apply(tariff)["hold"]==365
call(1,n=55)
expected = {f"fixture-{name}-{slot}" for name in ("realtime","google","responses","telegram") for slot in "AB"}
for _ in range(60):
    seen=set(requests.get("http://peer:8000/lab-slots").json())
    if seen==expected:
        break
    time.sleep(.1)
assert seen==expected
print("PASS four synthetic adapters observed both key slots")
assert sql("select hold+spent from slots where rate='synthetic-v2'")=="365"
assert sql("select count(*) from slots where rate='synthetic-v1' and spent+hold=341")=="2"
assert apply(dict(tariff,version=1,input=3))["hold"]==341
assert sql("select hold+spent from slots where rate='synthetic-v2'")=="365"
assert "forbidden" not in op.get(BASE+"admin/audit").text
print("PASS revised reservation, immutable historical cost and compensating revision")
