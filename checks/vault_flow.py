"""Run after mail_flow inside the isolated identity VM."""
import os, time, subprocess, requests
from journey import BASE, login, post
assert os.environ["VM_ONLY"]=="ramfs" and os.listdir("/sys/class/net")==["lo"]
op=login(0)
def sql(q):
    return subprocess.check_output(["psql","-XAt","-v","ON_ERROR_STOP=1","-c",q]).decode().strip()
def status():
    return op.get(BASE+"admin/vault").json()
def switch(target,slot,version):
    data=dict(target=target,slot=slot,version=version)
    plan=post(op,"admin/config/preview",**data).json()
    assert post(op,"admin/config",**data,proof=plan["proof"]).ok
assert len(status())==10
assert {(x["target"],x["slot"]) for x in status()}=={(k,s) for k in ("realtime","telegram","google","responses","smtp") for s in "AB"}
assert all(set(x)=={"target","slot","generation","state"} for x in status())
assert requests.get(BASE+"admin/vault").status_code==401
assert sql("select count(*) from vault_values where position(convert_to('fixture-', 'utf8') in sealed)>0")=="0"
for target in ["google","realtime","telegram","responses"]:
    stage=dict(target=target,slot="B",generation=1,version=0)
    assert post(op,"admin/vault",**dict(stage,slot="A")).status_code==409
    assert post(op,"admin/vault",**stage,secret="forbidden").status_code==422
    v=dict(target=target,slot="B",version=0)
    stale=post(op,"admin/config/preview",**v).json()
    assert post(op,"admin/vault",**stage).ok
    for _ in range(60):
        slot=next(x for x in status() if x["slot"]=="B" and x["target"]==target)
        if slot["generation"]==2 and slot["state"]=="ready":break
        time.sleep(.1)
    assert slot["generation"]==2 and slot["state"]=="ready"
    assert post(op,"admin/vault",**stage).status_code==409
    assert post(op,"admin/config",**v,proof=stale["proof"]).status_code==409
    switch(target,"B",0)
    if target=="google":
        assert login(0).get(BASE+"me").ok
    switch(target,"A",1)
assert sql("select count(*) from vault_values")=="10"
assert sql("set role cs_voice; select count(*) from vault_values").splitlines()[-1]=="2"
assert sql("set role cs_api; select count(*) from vault_values").splitlines()[-1]=="8"
print("PASS encrypted slots, role separation, inactive rotation, stale preview denial and rollback x4")
sql("update vault_values set sealed=set_byte(sealed,13,get_byte(sealed,13)#1) where target='google' and slot='A'")
from journey import callback_for
s,url=callback_for(0)
assert s.get(url,allow_redirects=False).status_code==403
assert op.get(BASE+"me").ok
print("PASS selected key corruption refused without silent fallback")
