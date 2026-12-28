"""Drive a fresh test-only Chromium process inside a disposable no-NIC VM."""

import os, time, subprocess, requests, websocket, json
from journey import login, post
from caller import call

assert os.environ["VM_ONLY"] == "ramfs" and os.listdir("/sys/class/net") == ["lo"]
if os.environ.get("FULL") != "yes":
    op = login(0)
    assert post(
        op, "admin/lines", did="+390600001", ingress="line1", secret_ref="sim1"
    ).ok
    invite = post(op, "admin/invitations", email="u1@example.invalid").json()["invite"]
subprocess.run(
    "openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=localhost -keyout /tmp/key -out /tmp/cert 2>/dev/null",
    shell=True,
    check=True,
)
from pathlib import Path

conf = (
    Path("/offline/nginx.conf")
    .read_text()
    .replace("/usr/share/nginx/html", "/www")
    .replace("127.0.0.11", "127.0.0.1")
    .replace("http://$backend", "http://api:8080")
)
Path("/tmp/nginx.conf").write_text(
    "user nobody; events {} http { include /etc/nginx/mime.types; " + conf + "}"
)
os.makedirs("/run/nginx", exist_ok=True)
os.makedirs("/var/log/nginx", exist_ok=True)
os.makedirs("/var/lib/nginx/tmp", exist_ok=True)
subprocess.run(["nginx", "-c", "/tmp/nginx.conf"], check=True)
chrome = subprocess.Popen(
    [
        "chromium-headless-shell",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-gpu",
        "--disable-background-networking",
        "--ignore-certificate-errors",
        "--remote-debugging-port=9222",
        "--remote-allow-origins=*",
        "--user-data-dir=/tmp/chrome",
        "https://localhost:8443",
    ],
    stderr=open("/tmp/chrome.log", "w"),
)
for _ in range(75):
    try:
        addr = requests.get("http://127.0.0.1:9222/json").json()[0][
            "webSocketDebuggerUrl"
        ]
        break
    except Exception:
        time.sleep(0.1)
else:
    print(Path("/tmp/chrome.log").read_text()[-500:])
    raise AssertionError("headless")
ws = websocket.create_connection(addr, timeout=10)


def request(method, **params):
    ws.send(json.dumps(dict(id=1, method=method, params=params)))
    while True:
        msg = json.loads(ws.recv())
        if msg.get("id") == 1:
            return msg.get("result", {})


def js(expr):
    return (
        request("Runtime.evaluate", expression=expr, returnByValue=True)
        .get("result", {})
        .get("value")
    )


def wait(expr):
    for _ in range(100):
        value = js(expr)
        if value:
            return value
        time.sleep(0.1)
    print(js("document.title"), js('document.querySelectorAll("button").length'))
    raise AssertionError("browser at step " + str(step))


def reload_page():
    started = js("performance.timeOrigin")
    request("Page.reload")
    wait(f"performance.timeOrigin > {started} && document.readyState==='complete'")


def click(selector):
    wait("document.querySelector(" + json.dumps(selector) + ")?.matches(':not(:disabled)')")
    js("document.querySelector(" + json.dumps(selector) + ").click()")
    time.sleep(0.3)


step = 0
click('header a[href="/login"]')
wait('!!document.querySelector("input[type=password]")')
for width in [360, 1280]:
    request(
        "Emulation.setDeviceMetricsOverride",
        width=width,
        height=820,
        deviceScaleFactor=1,
        mobile=False,
    )
    for lang in ["it", "en", "ru"]:
        js(
            f"""var sel=document.querySelector('header select');sel.value='{lang}';sel.dispatchEvent(new Event('change',{{bubbles:true}}))"""
        )
        time.sleep(0.1)
        assert js("document.documentElement.scrollWidth") <= width
        assert js("document.documentElement.lang") == lang
print("PASS browser languages x widths")
if os.environ.get("FULL") == "yes":
    import re

    pairs = subprocess.check_output(
        [
            "psql",
            "-XAt",
            "-c",
            "select right(did,1),substring(sub,2) from assignments a join accounts u using(ws) join lines l on l.id=a.line order by did",
        ],
        text=True,
    ).splitlines()
    assert len(pairs) == 3
    for pair in pairs:
        i, identity = map(int, pair.split("|"))
        step = 10 + i
        click("form button")
        click(f"p:nth-of-type({identity + 1}) a")
        wait('document.querySelectorAll(".message").length===30')
        click("[data-more]")
        wait('document.querySelectorAll(".message").length>30')
        rendered = js(
            'Array.from(document.querySelectorAll(".message"),e=>e.innerText)'
        )
        actual = [
            (int(n), int(d))
            for text in rendered
            for n, d in re.findall(r"marker-(\d+) / desk(\d+)", text)
        ]
        own = [(n, i) for n in reversed(range(i - 1, 100, 3))]
        assert actual[: len(own)] == own
        assert len(rendered) == len(own) + {1: 2, 2: 1, 3: 0}[i]
        click(".account")
        click("[data-logout]")
        click('header a[href="/login"]')
        wait('!!document.querySelector("input[type=password]")')
    print("PASS 100 positive markers rendered in three private browser inboxes")
    chrome.terminate()
    raise SystemExit(0)
step = 1
js(
    f"""var inp=document.querySelector('input');inp.value='{invite}';inp.dispatchEvent(new Event('input',{{bubbles:true}}))"""
)
click("form button")
step = 2
click("p:nth-of-type(2) a")
step = 3
click("main > button")
step = 4
wait("document.querySelector('article h3')?.innerText.includes('1/2')")
reload_page()
for i in [1, 2]:
    step = 4 + i
    wait(f"document.querySelector('article h3')?.innerText.includes('{i}/2')")
    click("article button")
    code = wait("document.querySelector('article h2:nth-of-type(2)')?.innerText")
    call(1, code=code)
    click("nav button:last-child")
    wait("document.querySelector('article button')?.innerText.includes('проверил')")
    click("article button")
step = 7
wait("document.querySelector('article small[data-line-state=active]')?.innerText.toLowerCase().includes('активен')")
from concurrent.futures import ThreadPoolExecutor

with ThreadPoolExecutor(1) as pool:
    task = pool.submit(call, 1, None, 42)
    for _ in range(50):
        if requests.get("http://peer:8000/connections").json() == 1:
            break
        time.sleep(0.02)
    else:
        raise AssertionError("missing media")
    subprocess.run(["nginx", "-c", "/tmp/nginx.conf", "-s", "quit"], check=True)
    for _ in range(40):
        if not Path("/run/nginx/nginx.pid").exists():
            break
        time.sleep(0.02)
    assert not task.done()
    subprocess.run(["nginx", "-c", "/tmp/nginx.conf"], check=True)
    task.result()
    print("PASS web restart during RTP")
time.sleep(0.8)
click("[data-search]")
js(
    """var q=document.querySelector('form input');q.value='marker-42';q.dispatchEvent(new Event('input',{bubbles:true}))"""
)
click("form button")
step = 8
wait("document.querySelector('.message')?.innerText.includes('marker-42')")
click(".message")
click("details summary")
wait("document.querySelector('details p')?.innerText.includes('marker-42')")
step = 9
click(".account")
click("[data-page='13']")
js("window.confirm=()=>true")
wait("document.querySelector('[data-mcp=history]')?.checked===false")
click("[data-mcp=history]")
click("[data-mcp=consent]")
click("[data-mcp=issue]")
wait("document.querySelector('[data-mcp=token]')?.value.length===43")
click("[data-testid=delegate]")
click("form.delegation input[value=IT]")
for testid,text in [("trusted-number","+390200000000"),("trusted-question","Synthetic hours")]:
    js(f"(()=>{{const e=document.querySelector('[data-testid={testid}]');e.value='{text}';e.dispatchEvent(new Event('input',{{bubbles:true}}));}})()")
click("[data-testid=save-delegation]")
wait("document.querySelector('[data-testid=delegation-status]')?.dataset.enabled==='true'")
reload_page()
click(".account")
click("[data-page='13']")
wait("document.querySelector('[data-testid=trusted-question]')?.value==='Synthetic hours'")
click("[data-testid=delegate]")
click("[data-testid=save-delegation]")
wait("document.querySelector('[data-testid=delegation-status]')?.dataset.enabled==='false'")
print("PASS delegation persisted and disabled through browser and real API")
reload_page()
wait("document.querySelector('nav') !== null")
click(".account")
click("[data-page='13']")
wait("document.querySelector('[data-mcp=revoke]') !== null")
assert not js("!!document.querySelector('[data-mcp=token]')")
js("window.confirm=()=>true")
click("[data-mcp=revoke]")
wait("document.querySelector('[data-mcp=consent]') !== null")
print("PASS explicit MCP consent, one-time reveal and browser revocation")
click(".danger")
wait("!document.body.innerText.includes('+390600001')")
print(
    "PASS browser enrollment, reload, DTMF x2, skipped Telegram, search, detail, disconnect"
)
step = 15
click(".account")
click("[data-logout]")
click('header a[href="/login"]')
click("form button")
click("p:nth-of-type(1) a")
wait(
    'document.querySelector("[data-admin=members]")?.innerText.includes("u1@example.invalid")'
)
assert not js("document.body.innerText.includes('marker-42')")
js("window.confirm=()=>true")
click("[data-member]")
wait("document.querySelector('[data-member]')?.dataset.member==='disabled'")
reload_page()
wait("document.querySelector('[data-member]')?.dataset.member==='disabled'")
js("window.confirm=()=>true")
click("[data-member]")
wait("document.querySelector('[data-member]')?.dataset.member==='enabled'")
click("[data-panel=integrations]")
wait("document.body.innerText.includes('OpenAI Realtime')")
assert not js("document.body.innerText.includes('marker-42')")
step = 16
def select_value(selector, value):
    js(f"""var sel=document.querySelector('{selector}'); sel.value='{value}'; sel.dispatchEvent(new Event('change',{{bubbles:true}}))""")
    time.sleep(.2)

select_value("[data-config=slot]", "B")
click("[data-config=preview]")
wait("document.querySelector('[data-config=apply]') !== null")
select_value("[data-config=slot]", "A")
assert js("document.querySelector('[data-config=apply]') === null")
select_value("[data-config=slot]", "B")
click("[data-config=rotate]")
wait("document.querySelector('[data-config=generation]')?.dataset.generation==='2'")
assert js("document.querySelector('[data-config=apply]') === null")
click("[data-config=pause]")
click("[data-config=preview]")
click("[data-config=apply]")
wait("document.querySelector('[data-config=version]')?.innerText.includes('v1')")
reload_page()
click("[data-panel=integrations]")
wait("document.querySelector('[data-config=slot]')?.value==='B'")
assert js("document.querySelector('[data-config=pause]').checked")
assert js("document.querySelector('[data-config=rotate]')===null")
assert js("document.querySelector('[data-config=generation]').dataset.generation==='2'")
print("PASS operator vault replacement, activation and no active-slot overwrite")
select_value("[data-config=target]", "tariff")
click("[data-config=preview]")
wait("document.querySelector('[data-config=hold]')?.innerText.includes('341')")
print("PASS operator key preview invalidation, apply, reload and tariff quote")
click("[data-panel=charges]")
wait("document.querySelector('[data-charge]')!==null")
assert js("document.querySelector('[data-bill-call]').value.length===36")
assert not js("document.body.innerText.includes('marker-42')")
js("""for(const [k,v] of [['reference','receipt-demo-001'],['amount','0.000405']]){
 const el=document.querySelector('[data-invoice='+k+']'); el.value=v; el.dispatchEvent(new Event('input',{bubbles:true}))
}""")
select_value("[data-bill-provider]", "carrier")
assert js("document.querySelector('[data-invoice=reference]').value===''")
select_value("[data-bill-provider]", "openai")
js("""for(const [k,v] of [['reference','receipt-demo-001'],['amount','0.000405']]){
 const el=document.querySelector('[data-invoice='+k+']'); el.value=v; el.dispatchEvent(new Event('input',{bubbles:true}))
}""")
click("[data-invoice=preview]")
wait("!!document.querySelector('[data-invoice=apply]')")
js("window.confirm=()=>true")
click("[data-invoice=apply]")
wait("document.querySelector('[data-charge]')?.dataset.charge==='405'")
reload_page()
click("[data-panel=charges]")
wait("document.querySelector('[data-charge]')?.dataset.charge==='405'")
print("PASS operator invoice preview, confirmation and reload without message content")
for width in (360, 1280):
    request(
        "Emulation.setDeviceMetricsOverride",
        width=width,
        height=820,
        deviceScaleFactor=1,
        mobile=False,
    )
    for panel in ("access", "numbers", "integrations", "mail", "charges", "audit"):
        click("[data-panel=" + panel + "]")
        assert js("document.documentElement.scrollWidth") <= width
print(
    "PASS operator panel, suspension across reload, isolated integration view and mobile widths"
)
step = 17
assert post(op,"admin/lines",did="+390600002",ingress="line2",secret_ref="sim2").ok
step=18
js("window.confirm=()=>true")
click("[data-panel=asterisk]")
wait("document.querySelector('[data-sip=edit]')!==null")
click("[data-sip=edit]")
wait("document.querySelector('[data-config=target]')?.value.startsWith('sip-')")
js("""var a=document.querySelector('[data-sip=account]');a.value='desk2';a.dispatchEvent(new Event('input',{bubbles:true}))""")
click("[data-config=preview]")
click("[data-config=apply]")
wait("document.querySelector('[data-config=version]')?.innerText.includes('v1')")
click("[data-panel=asterisk]")
click("[data-sip=apply]")
wait("document.querySelector('[data-sip=plan]')?.innerText.includes('127.0.0.1:5070')")
assert js("!document.body.innerText.includes('password=')")
click("[data-sip=confirm]")
wait("document.querySelector('[data-outcome=applied]')!==null")
reload_page()
js("window.confirm=()=>true")
click("[data-panel=asterisk]")
click("[data-sip=rollback]")
click("[data-sip=confirm]")
wait("document.querySelector('[data-outcome=reverted]')!==null")
assert js("document.documentElement.scrollWidth")<=1280
print("PASS operator SIP draft, effective preview, Asterisk registration, reload and rollback")
step=19
click("[data-panel=mail]")
select_value("[data-mail=provider]", "proton")
select_value("[data-mail=slot]", "B")
click("[data-mail=rotate]")
wait("document.querySelector('[data-mail=generation]')?.dataset.revision==='2'")
click("[data-mail=check]")
wait("!!document.querySelector('[data-mail=apply]')")
select_value("[data-mail=slot]", "A")
assert js("!document.querySelector('[data-mail=apply]')")
select_value("[data-mail=slot]", "B")
click("[data-mail=check]")
click("[data-mail=apply]")
wait("document.querySelector('[data-mail=active]')?.dataset.version==='1'")
reload_page()
js("window.confirm=()=>true")
click("[data-panel=mail]")
wait("document.querySelector('[data-mail=provider]')?.value==='proton'")
assert not js("!!document.querySelector('[data-mail=rotate]')")
click("[data-mail=test]")
wait("document.querySelector('[data-mail=result]')?.dataset.outcome==='accepted'")
assert not js("document.body.innerText.includes('fixture-smtp')")
print("PASS operator SMTP staging, proof invalidation, activation, reload and test acceptance")
step=17
address="browser@example.invalid"
inv=post(op,"admin/invitations",email=address).json()["invite"]
click(".account")
click("[data-logout]")
click('header a[href="/login"]')
def fill(selector,value):
    wait("document.querySelector("+json.dumps(selector)+")!==null")
    js(f"""var el=document.querySelector({json.dumps(selector)});el.value={json.dumps(value)};el.dispatchEvent(new Event('input',{{bubbles:true}}))""")
fill("form input",inv)
click("[data-email=open]")
fill("[data-email=address]",address)
click("[data-email=start]")
wait("document.querySelector('[data-email=code]')!==null")
for _ in range(40):
    box=requests.get("http://peer:8000/test-mail").json()
    if box: break
    time.sleep(.1)
assert box[-1]["email"]==address
assert box[-1]["contract"]=="proton-smtp"
assert box[-1]["code"] not in js("document.body.innerText")
fill("[data-email=code]",box[-1]["code"])
assert js("document.querySelector('[data-email=code]').checkValidity()")
click("[data-email=verify]")
click("main > button")
wait("document.body.innerText.includes('+390600002')")
reload_page()
wait("document.body.innerText.includes('+390600002')")
print("PASS browser email code, assignment and authenticated reload")
step=19
from urllib.parse import urlencode
import secrets,base64,hashlib
origin="https://localhost:8443"
pkce=base64.urlsafe_b64encode(hashlib.sha256(secrets.token_bytes(40)).digest()).decode().rstrip("=")
query=urlencode(dict(client_id=origin+"/oauth/client.json",redirect_uri=origin+"/connector_platform_oauth_redirect",
 resource=origin+"/api/v1/mcp/rpc",scope="secretary",code_challenge_method="S256",code_challenge=pkce,state=secrets.token_urlsafe(),response_type="code"))
request("Page.navigate",url=origin+"/api/v1/oauth/authorize?"+query)
wait("document.querySelector('[data-oauth=deny]')!==null")
wait("document.querySelector('[data-oauth=history]')?.checked===false")
click("[data-oauth=allow]")
wait("location.pathname==='/connector_platform_oauth_redirect' && new URLSearchParams(location.search).has('code')")
assert js("!location.href.includes('access_token')")
print("PASS signed-in browser reviewed personal OAuth scope and returned only a code to the local client")
chrome.terminate()
