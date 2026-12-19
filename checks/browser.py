"""Drive a fresh test-only Chromium process inside a disposable no-NIC VM."""

import os, time, subprocess, requests, websocket, json
from journey import login, post
from caller import call

assert os.environ["VM_ONLY"] == "ramfs" and os.listdir("/sys/class/net") == ["lo"]
op = login(0)
assert post(op, "admin/lines", did="+390600001", ingress="line1", secret_ref="sim1").ok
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


def click(selector):
    wait("document.querySelector(" + json.dumps(selector) + ")!==null")
    js("document.querySelector(" + json.dumps(selector) + ").click()")
    time.sleep(0.3)


step = 0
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
request("Page.reload")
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
wait("document.querySelector('article small')?.innerText.includes('active')")
call(1, n=42)
time.sleep(0.8)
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
click("nav button:nth-child(2)")
js("window.confirm=()=>true")
click(".danger")
wait("!document.body.innerText.includes('+390600001')")
print(
    "PASS browser enrollment, reload, DTMF x2, skipped Telegram, search, detail, disconnect"
)
chrome.terminate()
