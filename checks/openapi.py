import json

schemas = {}
for row in """Me pending:b workspace:b admin:b
Assistant name language summary voice greeting enabled:b days:i version:i
Call id:u started outcome summary:n
Detail id:u started outcome summary:n transcript:a caller:n
BlockedSession id:u started proof session_tag:n
Closure id:u proof closure
Line did state direct:b verified:b linked:b registration:?
Member id:u email did:n disabled:b version:i
Access disabled:b version:i
Invitation id:u email expires internal:b
Integration provider mode
SipStatus line:u did ingress state ver:i epoch:i active:i previous:j draft:i outcome healthy:b registered:b
SipRequest line:u epoch:i version:i action
SipApply line:u epoch:i version:i action proof
SipRetry line:u epoch:i
SipPlan before:i after:i epoch:i config proof
MailDraft provider sender slot version:i
MailApply provider sender slot version:i proof
MailProfile provider sender slot version:i accepted:i rejected:i blocked:i unknown:i
MailProof proof
MailTest version:i
MailResult outcome
Slot target slot generation:i state
Rotation target slot version:i generation:i
Profile target version:i slot? paused:b? host? port:i? account? transport? input:i? output:i? context:i? transcription:i? summary:i? fixed:i?
Apply target version:i slot? paused:b? host? port:i? account? transport? input:i? output:i? context:i? transcription:i? summary:i? fixed:i? proof
Preview proof hold:i registration version:i
Invite email internal:b? outbound_only:b?
Issued invite id:u
Inventory did ingress secret_ref shared:b?
Transition state reason ver:i cancelled:b?
Start invite? link:b?
Methods email:b google:b address
OAuthPending pending:b client ticket
Decision ticket allow:b history:b?
EmailStart email invite? link:b?
EmailVerify code
URL url
Challenge code
Confirm forwarded:b
Consent full:b
Link token
Grant active:b subscribed:b expires:n history:b
Permission number question booking:b?
Delegation generation:u permissions:a revision:u enabled:b countries:a daily_calls:i daily_micro_eur:i used_calls:i used_micro_eur:i
DelegationEdit generation:u? permissions:a revision:u enabled:b countries:a daily_calls:i daily_micro_eur:i
Authorize consent:b history:b?
Task id:u booking:b resolution:n source_task:u? source_call:u? created version:i title state call_id:n result:n destination chat_required:b subscribed:b
TaskDraft title idempotency_key:u destination? source_call:u? source_task:u? booking:b?
SavedTask id:u title state version:i destination booking:b?
ApproveTask version:i destination booking:b?
Cancel version:i
Health active:i blocked:i failures:i uncertain:i
Usage held:i spent:i currency
Totals internal:b line_optional:b input:i output:i receipts:i active_ms:j live_usd:j astra_usd:j unpriced:i reserved_eur:i estimate:i invoiced:i carrier:i openai:i budget:i currency
Charge id:u state started rate price_book:n input:i output:i receipts:i active_ms:j live_usd:j astra_usd:j unpriced:i reserved_eur:i estimate:i invoiced:i carrier:i openai:i budget:i currency
LineFee line:u period amount:i currency
FeeRequest line:u period amount:i currency reference
FeeApply line:u period amount:i currency reference proof
FeePlan proof
Invoice id:u provider reference amount:i currency
InvoiceApply id:u provider reference amount:i currency proof
InvoicePlan budget:i invoiced:i proof
Error code request_id:u
Status ok:b?
Claim claimed:b
Number id:u did state ver:i registered:n ingress registration:?
Audit id:u action created""".splitlines():
    n, *fields = row.split()
    p = {}
    required = []
    for f in fields:
        k, _, t = f.rstrip("?").partition(":")
        p[k] = dict(
            type={
                "i": "integer",
                "b": "boolean",
                "n": ["string", "null"],
                "j": ["integer", "null"],
                "a": ["array", "null"],
            }.get(t, "string")
        )
        if t == "u":
            p[k]["format"] = "uuid"
        if t == "a":
            p[k]["items"] = dict(type="string")
        if not f.endswith("?"):
            required.append(k)
    schemas[n] = dict(type="object", properties=p, required=required)


for kind in ("LineFee","FeeRequest","FeeApply"):
    schemas[kind]["properties"]["period"].update(pattern=r"^20[0-9]{2}-(0[1-9]|1[0-2])$",description="Statement month, one record per managed line. No future months.")
    schemas[kind]["properties"]["amount"].update(minimum=0,maximum=1000000000,description="Statement amount in millionths of EUR. Zero only for a confirmed waiver.")
    schemas[kind]["properties"]["currency"].update(enum=["EUR"])
for kind in ("Line","Number"):
    schemas[kind]["properties"]["registration"].update(enum=["off","registered","pending","unknown"],description="Fresh gateway status independent of number assignment.")
for kind in ("Charge","Totals"):
    for price in ("live_usd","astra_usd"):
        schemas[kind]["properties"][price].update(description="Estimated cost in millionths of USD from priced receipts only. Null when unavailable. Never add to EUR invoices.")
    schemas[kind]["properties"]["unpriced"].update(description="Count of calls with incomplete or unsupported receipt pricing.")
    schemas[kind]["properties"]["reserved_eur"].update(description="Initial reservation in millionths of EUR, independent of price-book estimates.")
schemas["Closure"]["properties"]["closure"]["enum"]=["confirmed"]
schemas["Assistant"]["properties"]["language"].update(enum=["it","ru","en"],description="Fallback opening language for an unrecognized or hidden number. The speaker can change language during the call.")
schemas["Assistant"]["properties"]["summary"].update(enum=["it","ru","en","de","fr","es"],description="Independent language of future summaries.")
for kind in ("TaskDraft","SavedTask","Task","ApproveTask"):
    schemas[kind]["properties"]["destination"].update(pattern="^(700|[+][1-9][0-9]{6,14})$",description="Test extension 700 or canonical international number. The isolated lab routes every number to local PJSIP only.")
for kind in ("Delegation","DelegationEdit"):
    props=schemas[kind]["properties"]
    props["permissions"]=dict(type="array",items={"$ref":"#/components/schemas/Permission"},maxItems=12,uniqueItems=True)
    props["countries"]=dict(type="array",items=dict(type="string",enum=["IT","CH","FR","DE","CA"]),uniqueItems=True)
    props["daily_calls"].update(minimum=1, maximum=10)
    props["daily_micro_eur"].update(minimum=1, maximum=200000)
    schemas[kind]["additionalProperties"]=False
schemas["ApproveTask"]["additionalProperties"] = False
schemas["Task"]["properties"]["resolution"]["enum"]=["confirmed","proposed","unverified",None]
schemas["Task"]["properties"]["state"]["enum"] = ["draft","cancelled","calling","completed","partial","unknown","removed"]


def content(n):
    ref = {"$ref": "#/components/schemas/" + n.removesuffix("[]")}
    return {
        "application/json": {
            "schema": dict(type="array", items=ref) if n.endswith("[]") else ref
        }
    }


paths = {}
for row in """post auth/start URL Start
get oauth/request OAuthPending
post oauth/consent URL Decision
post auth/email/start Status EmailStart
post auth/email/verify Status EmailVerify
get auth/callback
get auth/methods Methods
post logout
get me Me
post enrollment/claim Claim
get line Line
post line/request
post line/challenges Challenge
post line/confirm Status Confirm
post line/disconnect
get assistant Assistant
patch assistant Status Assistant
get calls Call[]
get calls/{id} Detail
delete calls/{id}
post export Call[]
post telegram/link Link
delete telegram/link
post telegram/confirm Status Consent
get mcp Grant
get mcp/delegation Delegation
post mcp/delegation Delegation DelegationEdit
post mcp Link Authorize
delete mcp
get tasks Task[]
post tasks SavedTask TaskDraft
post tasks/{id}/confirm Status ApproveTask
post tasks/{id}/cancel Status Cancel
get admin/members Member[]
post admin/members/{id}/access Status Access
get admin/integrations Integration[]
get admin/config Profile[]
get admin/sip SipStatus[]
post admin/sip/preview SipPlan SipRequest
post admin/sip SipPlan SipApply
post admin/sip/reconcile Status SipRetry
get admin/mail MailProfile
post admin/mail/check MailProof MailDraft
post admin/mail MailProof MailApply
post admin/mail/test MailResult MailTest
get admin/vault Slot[]
post admin/vault Status Rotation
post admin/config/preview Preview Profile
post admin/config Preview Apply
get admin/invitations Invitation[]
post admin/invitations Issued Invite
delete admin/invitations/{id}
get admin/lines Number[]
post admin/lines Status Inventory
post admin/lines/{id}/transition Status Transition
get admin/health Health
get admin/blocked-sessions BlockedSession[]
post admin/blocked-sessions Status Closure
get costs Totals
get admin/line-fees LineFee[]
post admin/line-fees/preview FeePlan FeeRequest
post admin/line-fees FeePlan FeeApply
get admin/charges Charge[]
post admin/charges/preview InvoicePlan Invoice
post admin/charges InvoicePlan InvoiceApply
get admin/usage Usage
get admin/audit Audit[]""".splitlines():
    m, path, *body = row.split()
    params = []

    def param(name, where="header", required=True):
        params.append(
            {
                "name": name,
                "in": where,
                "required": required,
                "schema": {"type": "string"},
            }
        )

    if "{id}" in path:
        param("id", "path")
    if m != "get":
        param("X-CSRF")
    if path.startswith("admin") and path not in ("admin/config/preview","admin/sip/preview","admin/charges/preview","admin/line-fees/preview") and m != "get":
        param("Idempotency-Key")
    if path in ["calls", "export"]:
        param("X-Search", required=False)
    if path in ["calls", "export", "tasks"]:
        param("X-Cursor", required=False)
    res = {"default": dict(description="Error", content=content("Error"))}
    if path == "auth/callback":
        param("code", "query")
        param("state", "query")
        res["303"] = dict(description="Browser redirect")
    else:
        res["200"] = dict(
            description="Success", content=content(body[0] if body else "Status")
        )
    op = dict(parameters=params, responses=res)
    if len(body) > 1:
        op["requestBody"] = dict(content=content(body[1]), required=True)
    paths.setdefault("/" + path, {})[m] = op
paths["/mcp/rpc"] = {
    "post": {
        "description": "Sandbox MCP Streamable HTTP. No browser cookies or Origin. See docs/MCP.md.",
        "security": [{"personalGrant": []}],
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["jsonrpc", "method"],
                        "properties": {
                            "jsonrpc": {"const": "2.0"},
                            "method": {"type": "string"},
                            "params": {"type": "object"},
                        },
                    }
                }
            },
        },
        "responses": {
            "200": {"description": "JSON-RPC response"},
            "202": {"description": "Notification accepted"},
            "401": {"description": "Grant unavailable"},
            "403": {"description": "Browser requests forbidden"},
        },
    }
}
paths["/oauth/authorize"]={"get":{"parameters":[{"name":k,"in":"query","required":True,"schema":{"type":"string"}} for k in ("client_id","state","redirect_uri","code_challenge","code_challenge_method","resource","scope","response_type")],"responses":{"303":{"description":"Consent through website"},"400":{"description":"Invalid authorization request"}}}}
paths["/oauth/token"]={"post":{"requestBody":{"required":True,"content":{"application/x-www-form-urlencoded":{"schema":{"type":"object","required":["grant_type","client_id","resource"],"properties":{k:{"type":"string"} for k in ("grant_type","client_id","resource","redirect_uri","code","code_verifier","refresh_token")}}}}},"responses":{"200":{"description":"Bearer and rotating refresh token"},"400":{"description":"Invalid grant"}}}}
with open("openapi.json", "w", encoding="utf8", newline="\n") as f:
    json.dump(
        dict(
            openapi="3.1.0",
            info=dict(title="hellofor.me", version="1.20.0"),
            servers=[dict(url="/api/v1")],
            paths=paths,
            components=dict(
                schemas=schemas,
                securitySchemes={"personalGrant": {"type": "http", "scheme": "bearer"}},
            ),
        ),
        f,
        indent=2,
    )
    f.write("\n")
