import json

schemas = {}
for row in """Me pending:b workspace:b admin:b
Assistant name language summary voice greeting enabled:b days:i version:i
Call id:u started outcome summary:n
Detail id:u started outcome summary:n transcript:a
Line did state direct:b verified:b linked:b
Member id:u email did:n disabled:b version:i
Access disabled:b version:i
Invitation id:u email expires
Integration provider mode
Invite email
Issued invite id:u
Inventory did ingress secret_ref
Transition state reason ver:i cancelled:b?
Start invite?
URL url
Challenge code
Confirm forwarded:b
Consent full:b
Link token
Health active:i blocked:i failures:i uncertain:i
Usage held:i spent:i currency
Error code request_id:u
Status ok:b?
Claim claimed:b
Number id:u did state ver:i registered:n ingress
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


def content(n):
    ref = {"$ref": "#/components/schemas/" + n.removesuffix("[]")}
    return {
        "application/json": {
            "schema": dict(type="array", items=ref) if n.endswith("[]") else ref
        }
    }


paths = {}
for row in """post auth/start URL Start
get auth/callback
post logout
get me Me
post enrollment/claim Claim
get line Line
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
get admin/members Member[]
post admin/members/{id}/access Status Access
get admin/integrations Integration[]
get admin/invitations Invitation[]
post admin/invitations Issued Invite
delete admin/invitations/{id}
get admin/lines Number[]
post admin/lines Status Inventory
post admin/lines/{id}/transition Status Transition
get admin/health Health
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
    if path.startswith("admin") and m != "get":
        param("Idempotency-Key")
    if path in ["calls", "export"]:
        param("X-Search", required=False)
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
with open("openapi.json", "w", encoding="utf8", newline="\n") as f:
    json.dump(
        dict(
            openapi="3.1.0",
            info=dict(title="Family Secretary", version="1.0.0"),
            servers=[dict(url="/api/v1")],
            paths=paths,
            components=dict(schemas=schemas),
        ),
        f,
        indent=2,
    )
    f.write("\n")
