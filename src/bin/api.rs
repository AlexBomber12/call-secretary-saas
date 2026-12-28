use anyhow::{Result, bail, ensure};
use axum::{
    Router,
    body::Bytes,
    extract::{OriginalUri, State},
    http::{HeaderMap, Method, StatusCode},
    response::{IntoResponse, Redirect, Response},
};
use secretary::{providers::*, *};
use serde_json::{Value as V, json};
use sqlx::{PgPool, Row};
use std::collections::HashMap;
use uuid::Uuid;
#[path = "../telegram.rs"]
mod bot;
#[path = "../checkpoint.rs"]
mod checkpoint;
#[path = "../delegation.rs"]
mod delegation;
#[path = "../fleet.rs"]
mod fleet;
#[path = "../invoice.rs"]
mod invoice;
#[path = "../mail.rs"]
mod mail;
#[path = "../oauth.rs"]
mod oauth;
#[path = "../operator.rs"]
mod operator;
#[path = "../outbound.rs"]
mod outbound;
#[path = "../personal.rs"]
mod personal;
#[path = "../privacy.rs"]
mod privacy;
#[path = "../signin.rs"]
mod signin;
#[path = "../sip.rs"]
mod sip;
#[path = "../smtp.rs"]
mod smtp;
#[path = "../worker.rs"]
mod worker;
#[tokio::main]
async fn main() -> Result<()> {
    secretary::providers::validate_models()?;
    let p = if sandbox() {
        pool().await?
    } else {
        let p = runtime::connect("cs_api").await?;
        if !runtime::site() {
            return operator::run(p).await;
        }
        runtime::key("site-proof")?;
        p
    };
    checkpoint::init(&p).await?;
    if runtime::site() && std::env::args().nth(1).as_deref() == Some("owner-checkpoint") {
        let owner: Uuid = sqlx::query_scalar(
            "select id from accounts where issuer='local:operator' and admin and not disabled",
        )
        .fetch_one(&p)
        .await?;
        return checkpoint::record("owner-enroll", owner).await;
    }
    let queue = p.clone();
    tokio::spawn(async move {
        loop {
            let failed = privacy::flush(&queue).await.is_err();
            if failed {
                eprintln!("restriction_receipt_pending");
            }
            tokio::time::sleep(std::time::Duration::from_secs(if failed { 15 } else { 3 })).await;
        }
    });
    vault::start(&p, false).await?;
    if bot::bot().is_some() {
        tokio::spawn(bot::poll(p.clone()));
    }
    if sandbox() || !runtime::routes().is_empty() {
        tokio::spawn(worker::run(p.clone()));
    }
    if sandbox() {
        tokio::spawn(sip::worker(p.clone()));
        tokio::spawn(outbound::observe(p.clone()));
    }
    if sandbox() && std::env::var_os("MCP_FIXTURE_KEY").is_some() {
        tokio::spawn(personal::deliver(p.clone()));
    }
    let maintenance = p.clone();
    tokio::spawn(async move {
        loop {
            if privacy::expire(&maintenance).await.is_err() {
                eprintln!("expiry_failed")
            }
            tokio::time::sleep(std::time::Duration::from_secs(60)).await
        }
    });
    axum::serve(
        tokio::net::TcpListener::bind("0.0.0.0:8080").await?,
        Router::new()
            .fallback(handler)
            .layer(axum::extract::DefaultBodyLimit::max(16384))
            .with_state(p),
    )
    .await?;
    Ok(())
}
fn reply(v: V) -> Response {
    axum::Json(v).into_response()
}
fn err(n: u16) -> Response {
    let status = StatusCode::from_u16(n).unwrap();
    (status,axum::Json(json!({"code":status.canonical_reason().unwrap_or("error"),"request_id":Uuid::new_v4()}))).into_response()
}
fn cookie(mut r: Response, k: &str) -> Response {
    r.headers_mut().insert(
        "set-cookie",
        format!(
            "__Host-cs={k}; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age={}",
            if k.is_empty() { 0 } else { 43200 }
        )
        .parse()
        .unwrap(),
    );
    r
}
async fn handler(
    State(p): State<PgPool>,
    OriginalUri(uri): OriginalUri,
    m: Method,
    h: HeaderMap,
    b: Bytes,
) -> Response {
    let mcp = uri.path() == "/api/v1/mcp/rpc" && sandbox();
    let mut r = route(p, uri, m, h, b)
        .await
        .unwrap_or_else(|e| err(e.to_string().parse().unwrap_or(503)));
    if mcp && r.status() == StatusCode::UNAUTHORIZED {
        r.headers_mut().insert("www-authenticate",format!("Bearer resource_metadata=\"{}/.well-known/oauth-protected-resource/api/v1/mcp/rpc\", scope=\"secretary\"",env("ORIGIN")).parse().unwrap());
    }
    r.headers_mut()
        .insert("cache-control", "no-store".parse().unwrap());
    r
}
fn field<'a>(v: &'a V, k: &str) -> Result<&'a str> {
    v[k].as_str()
        .filter(|s| !s.is_empty() && s.len() <= 256)
        .ok_or(anyhow::anyhow!("422"))
}
fn uuid(s: &str) -> Result<Uuid> {
    s.parse().map_err(|_| anyhow::anyhow!("404"))
}
async fn route(
    p: PgPool,
    uri: axum::http::Uri,
    m: Method,
    h: HeaderMap,
    b: Bytes,
) -> Result<Response> {
    if sandbox()
        && m == Method::GET
        && (uri.path().starts_with("/.well-known/") || uri.path() == "/oauth/client.json")
    {
        return oauth::metadata(uri.path());
    }
    let Some(path) = uri.path().strip_prefix("/api/v1/") else {
        bail!("404")
    };
    let verb = m.as_str();
    let header = |k: &str| h.get(k).and_then(|v| v.to_str().ok()).unwrap_or_default();
    let browser = hash(
        header("cookie")
            .split(';')
            .find_map(|x| x.trim().strip_prefix("__Host-cs="))
            .unwrap_or_default(),
    );
    if !sandbox() && (!runtime::site() || path == "admin/pilot") {
        return operator::route(p, path, verb, &h, b, browser).await;
    }
    if runtime::site() {
        let google = matches!(path, "auth/start" | "auth/callback");
        if (verb, path) == ("GET", "auth/options") || google || path.starts_with("auth/email/") {
            let options = signin::available(&p).await?;
            if path == "auth/options" {
                return Ok(reply(options));
            }
            ensure!(
                options[if google { "google" } else { "email" }] == true,
                "503"
            );
        }
        // No webhook, OAuth client, carrier pairing or dial actions on the private site.
        ensure!(
            matches!(
                path,
                "logout"
                    | "me"
                    | "enrollment/claim"
                    | "auth/start"
                    | "auth/callback"
                    | "auth/methods"
                    | "auth/email/start"
                    | "auth/email/verify"
                    | "costs"
                    | "tasks"
                    | "assistant"
                    | "calls"
                    | "export"
                    | "line"
                    | "line/request"
                    | "line/disconnect"
            ) || matches!(
                (verb, path),
                ("GET", "telegram/status") | ("DELETE", "telegram/link")
            ) || (bot::bot().is_some()
                && verb == "POST"
                && matches!(path, "telegram/link" | "telegram/confirm" | "telegram/test"))
                || (fleet::named()
                    && verb == "POST"
                    && matches!(path, "line/challenges" | "line/confirm"))
                || path.starts_with("admin/")
                || path.starts_with("calls/")
                || (path.starts_with("tasks/") && path.ends_with("/cancel")),
            "404"
        );
    }
    if sandbox() && path == "oauth/authorize" && verb == "GET" {
        return oauth::authorize(&p, uri.query().unwrap_or_default().as_bytes()).await;
    }
    if sandbox() && path == "oauth/token" && verb == "POST" {
        if header("content-type").split(';').next() != Some("application/x-www-form-urlencoded")
            || h.contains_key("cookie")
            || h.contains_key("authorization")
        {
            bail!("400")
        }
        return match oauth::exchange_code(&p, &b).await {
            Err(e) if e.to_string() == "400" => Ok((
                StatusCode::BAD_REQUEST,
                axum::Json(json!({"error":"invalid_grant"})),
            )
                .into_response()),
            other => other,
        };
    }
    let v: V = if b.is_empty() {
        json!({})
    } else {
        serde_json::from_slice(&b).map_err(|_| anyhow::anyhow!("422"))?
    };
    if path == "mcp/rpc" && sandbox() {
        return personal::rpc(&p, verb, &h, v).await;
    }
    if path == "openapi.json" {
        return Ok(reply(serde_json::from_str(include_str!(
            "../../openapi.json"
        ))?));
    }
    if path == "telegram/update" && verb == "POST" {
        if header("x-telegram-bot-api-secret-token") != env("BOT_WEBHOOK") {
            bail!("403")
        }
        let msg = &v["message"];
        let chat = msg["chat"]["id"].as_i64().unwrap_or_default();
        if chat <= 0 || msg["chat"]["type"] != "private" || msg["from"]["id"] != chat {
            bail!("403")
        }
        let link = hash(
            field(msg, "text")?
                .strip_prefix("/start ")
                .unwrap_or_default(),
        );
        let mut tx = p.begin().await?;
        let w: Uuid = sqlx::query_scalar(
            "delete from link_index where link=$1 and expires>now() returning ws",
        )
        .bind(&link)
        .fetch_optional(&mut *tx)
        .await?
        .ok_or(anyhow::anyhow!("403"))?;
        scope(&mut tx, w).await?;
        sqlx::query("update bindings set chat=$2,link=null where link=$1 and expires>now() and revoked is null").bind(link).bind(chat).execute(&mut *tx).await?;
        tx.commit().await?;
        return Ok(reply(json!({})));
    }
    if verb != "GET" && (header("origin") != env("ORIGIN") || header("x-csrf") != "1") {
        bail!("403")
    }
    if verb == "POST" {
        if path == "auth/email/start" {
            return mail::start(&p, &v, &browser).await;
        }
        if path == "auth/email/verify" {
            let challenge = header("cookie")
                .split(';')
                .find_map(|x| x.trim().strip_prefix("__Host-mail="))
                .unwrap_or_default();
            return mail::verify(&p, &v, challenge, &browser).await;
        }
    }
    if path == "auth/start" && verb == "POST" {
        let (key, state, pkce, nonce) = (token(), token(), token(), token());
        let linking = v["link"] == true;
        let mut t = p.begin().await?;
        if linking {
            signin::candidate(&mut t, &browser, issuer()).await?;
        }
        sqlx::query(
            "insert into flows(browser,state,nonce,pkce,invite,linking) values($1,$2,$3,$4,$5,$6)",
        )
        .bind(if linking { browser } else { hash(&key) })
        .bind(hash(&state))
        .bind(&nonce)
        .bind(&pkce)
        .bind(v["invite"].as_str().filter(|s| !s.is_empty()).map(hash))
        .bind(linking)
        .execute(&mut *t)
        .await?;
        t.commit().await?;
        let response = reply(json!({"url":login(&state,&nonce,&pkce)?}));
        return Ok(if linking {
            response
        } else {
            cookie(response, &key)
        });
    }
    if path == "auth/callback" && verb == "GET" {
        let q = url::form_urlencoded::parse(uri.query().unwrap_or("").as_bytes())
            .into_owned()
            .collect::<HashMap<_, _>>();
        let f = sqlx::query(
            "delete from flows where browser=$1 and state=$2 and expires>now() returning *",
        )
        .bind(&browser)
        .bind(hash(q.get("state").map_or("", String::as_str)))
        .fetch_optional(&p)
        .await?
        .ok_or(anyhow::anyhow!("403"))?;
        let (sub, email) = exchange(
            &p,
            q.get("code").map_or("", String::as_str),
            f.get("nonce"),
            f.get("pkce"),
        )
        .await
        .map_err(|_| anyhow::anyhow!("403"))?;
        let inv: Option<String> = f.get("invite");
        // Serialize session creation with member suspension, after the provider exchange.
        let mut callback = p.begin().await?;
        if f.get::<bool, _>("linking") {
            signin::bind(&mut callback, &browser, issuer(), &sub, &email).await?;
        }
        let u = sqlx::query("select a.* from accounts a join login_identities l on l.uid=a.id where l.issuer=$1 and l.sub=$2 for share of a")
            .bind(issuer())
            .bind(&sub)
            .fetch_optional(&mut *callback)
            .await?;
        if u.as_ref().is_some_and(|x| x.get("disabled")) {
            bail!("403")
        }
        let uid = u.as_ref().map(|x| x.get::<Uuid, _>("id"));
        let pending = uid.is_none()
            || inv.is_some()
                && u.as_ref()
                    .is_some_and(|x| x.get::<Option<Uuid>, _>("ws").is_none());
        if pending && !sqlx::query_scalar::<_,bool>("select exists(select from invites where token=$1 and email=$2 and not used and expires>now())").bind(&inv).bind(&email).fetch_one(&mut *callback).await?{bail!("403")}
        let k = token();
        sqlx::query("insert into sessions(token,uid,issuer,sub,email,invite,expires) values($1,$2,$3,$4,$5,$6,now()+make_interval(mins=>$7))").bind(hash(&k)).bind(if pending{None}else{uid}).bind(issuer()).bind(sub).bind(email).bind(inv).bind(if pending{10}else{720}).execute(&mut *callback).await?;
        callback.commit().await?;
        return Ok(cookie(Redirect::to("/").into_response(), &k));
    }
    let mut tx = p.begin().await?;
    macro_rules! exec {($q:expr $(,$b:expr)*)=>{sqlx::query($q)$(.bind($b))*.execute(&mut *tx).await?.rows_affected()}}
    macro_rules! val {($q:expr $(,$b:expr)*)=>{sqlx::query_scalar::<_,V>($q)$(.bind($b))*.fetch_optional(&mut *tx).await?.ok_or(anyhow::anyhow!("404"))?}}
    let s=sqlx::query("select s.*,a.ws,a.admin from sessions s left join accounts a on a.id=s.uid where s.token=$1 and s.expires>now() and not coalesce(a.disabled,false) for update of s").bind(&browser).fetch_optional(&mut *tx).await?.ok_or(anyhow::anyhow!("401"))?;
    let uid: Option<Uuid> = s.get("uid");
    let ws: Option<Uuid> = s.get("ws");
    let admin = s.get::<Option<bool>, _>("admin").unwrap_or(false);
    if (verb, path) == ("POST", "logout") {
        exec!("delete from sessions where token=$1", &browser);
        tx.commit().await?;
        return Ok(cookie(reply(json!({})), ""));
    }
    if (verb, path) == ("GET", "me") {
        return Ok(reply(
            json!({"pending":uid.is_none(),"workspace":ws.is_some(),"admin":admin}),
        ));
    }
    if uid.is_none() && (verb, path) == ("POST", "enrollment/claim") {
        let w:Option<Uuid>=sqlx::query_scalar("select claim(invite,issuer,sub,email) from sessions where token=$1 and expires>clock_timestamp()").bind(&browser).fetch_optional(&mut *tx).await?.flatten();
        let w = w.ok_or(anyhow::anyhow!("409"))?;
        let k = token();
        exec!(
            "update sessions set token=$1,uid=(select id from accounts where ws=$2),invite=null,expires=now()+interval '12 hours' where token=$3",
            hash(&k),
            w,
            &browser
        );
        privacy::record("claim", w).await?;
        tx.commit().await?;
        return Ok(cookie(reply(json!({"claimed":true})), &k));
    }
    if path == "enrollment/claim" {
        bail!("403")
    };
    let uid = uid.ok_or(anyhow::anyhow!("403"))?;
    if (verb, path) == ("GET", "auth/methods") {
        return Ok(reply(signin::methods(&mut tx, uid).await?));
    }
    let parts = path.split('/').collect::<Vec<_>>();
    let mut out = json!({"ok":true});
    if path.starts_with("admin/") {
        if !admin {
            bail!("403")
        }
        if verb != "GET"
            && !matches!(
                path,
                "admin/fleet/preview"
                    | "admin/config/preview"
                    | "admin/sip/preview"
                    | "admin/charges/preview"
                    | "admin/line-fees/preview"
            )
        {
            let key = header("idempotency-key");
            if key.len() < 16
                || exec!(
                    "insert into actions values($1,$2) on conflict do nothing",
                    uid,
                    hash(key)
                ) != 1
            {
                bail!("409")
            }
            if path != "admin/config"
                && path != "admin/fleet"
                && path != "admin/vault"
                && path != "admin/blocked-sessions"
                && path != "admin/sip"
                && !matches!(parts.as_slice(), ["admin", "members", _, "access"])
            {
                exec!("insert into audit(actor,action) values($1,$2)", uid, path);
            }
        }
        match (verb, parts.as_slice()) {
            ("GET", ["admin", "fleet"]) if fleet::named() => out = fleet::list(&mut tx).await?,
            ("POST", ["admin", "fleet"] | ["admin", "fleet", "preview"]) if fleet::named() => {
                let (result, released) =
                    fleet::plan(&mut tx, uid, &v, path == "admin/fleet").await?;
                if let Some(w) = released {
                    privacy::restrict(&p, tx, "disconnect", w).await?;
                    return Ok(reply(result));
                }
                out = result;
            }
            ("GET", ["admin", "mail"]) => out = mail::status(&mut tx).await?,
            ("POST", ["admin", "mail", "check"]) | ("POST", ["admin", "mail"]) => {
                out = mail::configure(&mut tx, uid, v, path == "admin/mail").await?
            }
            ("POST", ["admin", "mail", "test"]) => {
                return mail::test(&p, tx, &v).await;
            }
            ("GET", ["admin", "sip"]) if sandbox() => out = sip::list(&mut tx).await?,
            ("POST", ["admin", "sip", "preview"]) | ("POST", ["admin", "sip"]) if sandbox() => {
                out = sip::plan(&mut tx, uid, &v, path == "admin/sip").await?
            }
            ("POST", ["admin", "sip", "reconcile"]) if sandbox() => {
                sip::reconcile(&mut tx, &v).await?
            }
            ("GET", ["admin", "vault"]) => {
                out = val!(
                    "select coalesce(jsonb_agg(to_jsonb(s) order by target,slot),'[]') from vault_slots s"
                )
            }
            ("POST", ["admin", "vault"]) => {
                if fleet::named() {
                    ensure!(
                        matches!(field(&v, "target")?, "smtp" | "google" | "telegram"),
                        "409"
                    );
                }
                vault::request(&mut tx, uid, &v).await?;
            }
            ("GET", ["admin", "config"]) => {
                out = val!(
                    "select coalesce(jsonb_agg(settings || jsonb_build_object('version',version) order by target),'[]') from (select distinct on (target) target,settings,version from provider_profiles where target!='smtp' order by target,version desc)p"
                )
            }
            ("POST", ["admin", "config", "preview"]) | ("POST", ["admin", "config"]) => {
                if fleet::named() {
                    ensure!(matches!(field(&v, "target")?, "google" | "telegram"), "409");
                }
                out = profiles::plan(&mut tx, uid, v, path == "admin/config").await?;
            }
            ("GET", ["admin", "invitations"]) => {
                out = val!(
                    "select coalesce(jsonb_agg(to_jsonb(r)),'[]') from (select id,email,expires,internal from invites where not used and expires>now() order by expires desc,id)r"
                )
            }
            ("GET", ["admin", "members"]) => {
                out = val!(
                    "select coalesce(jsonb_agg(to_jsonb(r)),'[]') from (select u.id,u.email,u.disabled,u.access_version as version,l.did from accounts u left join assignments a on a.ws=u.ws and a.ended is null and not a.pooled left join lines l on l.id=a.line where not u.admin and u.ws is not null order by u.email,u.id)r"
                )
            }
            ("GET", ["admin", "integrations"]) => {
                // Deployment mode only. No credential probes or external health requests.
                out=V::Array(["Google OIDC","Asterisk PJSIP","OpenAI Realtime","OpenAI Responses","Telegram","MCP"].iter().map(|name| json!({"provider":name,"mode":if sandbox(){"synthetic"}else{"unverified"}})).collect());
            }
            ("POST", ["admin", "members", id, "access"]) => {
                let target = uuid(id)?;
                let disabled = v["disabled"].as_bool().ok_or(anyhow::anyhow!("422"))?;
                let version = v["version"].as_i64().ok_or(anyhow::anyhow!("422"))?;
                let w=sqlx::query_scalar::<_,Uuid>("update accounts set disabled=$2, access_version=access_version+1 where id=$1 and not admin and ws is not null and disabled<>$2 and access_version=$3 returning ws")
                    .bind(target).bind(disabled).bind(version).fetch_optional(&mut *tx).await?.ok_or(anyhow::anyhow!("409"))?;
                // Fence admission only for this account while the receipt commits.
                sqlx::query("select pg_advisory_xact_lock(hashtextextended($1::uuid::text,0))")
                    .bind(w)
                    .execute(&mut *tx)
                    .await?;
                let action = if disabled { "disable" } else { "enable" };
                if disabled {
                    scope(&mut tx, w).await?;
                    exec!("delete from sessions where uid=$1", target);
                    exec!("delete from ai_grants where ws=$1", w);
                    exec!("update outbound_tasks set state='unknown',version=version+1
                           where state='calling' and not exists(select from calls where id=outbound_tasks.attempt)");
                    exec!("delete from challenges where ws=$1", w);
                    exec!("delete from link_index where ws=$1", w);
                    exec!(
                        "update bindings set revoked=now(),link=null where ws=$1 and revoked is null",
                        w
                    );
                    exec!(
                        "update jobs set state=case when state='running' then 'unknown' else 'blocked' end,fence=null where ws=$1 and kind='send' and state in ('pending','running')",
                        w
                    );
                }
                exec!(
                    "insert into audit(actor,action,target) values($1,$2,$3)",
                    uid,
                    action,
                    target
                );
                if disabled {
                    privacy::restrict(&p, tx, "disable", w).await?;
                    return Ok(reply(out));
                }
                privacy::flush(&p).await?;
                privacy::record(action, w).await?;
            }
            ("POST", ["admin", "invitations"]) => {
                let k = token();
                let email = field(&v, "email")?.to_lowercase();
                let optional = v
                    .get("outbound_only")
                    .unwrap_or(&V::Bool(false))
                    .as_bool()
                    .ok_or(anyhow::anyhow!("422"))?;
                ensure!(!optional || v["internal"] == true, "422");
                if !email.ends_with("@example.invalid") && sandbox() {
                    bail!("422")
                }
                out = val!(
                    "insert into invites(token,email,internal,outbound_only) values($1,$2,$3,$4) returning jsonb_build_object('id',id)",
                    hash(&k),
                    email,
                    match v.get("internal") {
                        None => false,
                        Some(flag) => flag.as_bool().ok_or(anyhow::anyhow!("422"))?,
                    },
                    optional
                );
                out["invite"] = json!(k)
            }
            ("DELETE", ["admin", "invitations", id]) => {
                if exec!(
                    "update invites set used=true where id=$1 and not used",
                    uuid(id)?
                ) == 0
                {
                    bail!("404")
                }
            }
            ("POST", ["admin", "lines"]) => {
                ensure!(!fleet::named(), "409");
                let shared = v
                    .get("shared")
                    .unwrap_or(&V::Bool(false))
                    .as_bool()
                    .ok_or(anyhow::anyhow!("422"))?;
                ensure!(!shared || sandbox(), "403");
                exec!(
                    "insert into lines(did,ingress,secret_ref,state) values($1,$2,$3,case when $4 then 'outbound' else 'available' end)",
                    field(&v, "did")?,
                    field(&v, "ingress")?,
                    field(&v, "secret_ref")?,
                    shared
                );
            }
            ("GET", ["admin", "lines"]) => {
                out = val!(
                    "select coalesce(jsonb_agg(jsonb_build_object('id',id,'did',did,'ingress',ingress,'state',state,'registered',registered,'ver',ver) order by did),'[]') from lines"
                );
                if fleet::named() {
                    for item in out.as_array_mut().unwrap() {
                        item["registration"] = json!(fleet::registration(&mut tx, item).await?);
                    }
                }
            }
            ("POST", ["admin", "lines", id, "transition"]) => {
                if fleet::named() {
                    ensure!(!sqlx::query_scalar::<_,bool>("select exists(select from carrier_routes c join assignments a on a.id=c.pin where a.line=$1)").bind(uuid(id)?).fetch_one(&mut *tx).await?,"409");
                }
                let next = field(&v, "state")?;
                if !matches!(next, "active" | "available" | "suspended" | "retired") {
                    bail!("422")
                }
                field(&v, "reason")?;
                if exec!(
                    "update lines set state=$2 where id=$1 and ver=$3 and not exists(select from sip_changes where line=$1 and outcome in ('pending','blocked')) and ((state='active' and $2='suspended') or (state='suspended' and $2='active') or (state='quarantine' and ($2='retired' or ($2='available' and $4))))",
                    uuid(id)?,
                    next,
                    v["ver"].as_i64().unwrap_or(-1),
                    v["cancelled"] == true
                ) == 0
                {
                    bail!("409")
                }
                privacy::record("transition", uuid(id)?).await?;
            }
            ("GET", ["admin", "audit"]) => {
                out = val!(
                    "select coalesce(jsonb_agg(to_jsonb(a)),'[]') from (select * from audit order by created desc limit 100)a"
                )
            }
            ("GET", ["admin", "blocked-sessions"]) => {
                out = val!(
                    "select coalesce(jsonb_agg(to_jsonb(b)),'[]') from (select id,started,session_tag,encode(sha256(fence::text::bytea),'hex') as proof from slots where state='blocked' and media_started order by started limit 100)b"
                )
            }
            ("POST", ["admin", "blocked-sessions"]) => {
                if field(&v, "closure")? != "confirmed" {
                    bail!("422")
                }
                let target = uuid(field(&v, "id")?)?;
                let proof = field(&v, "proof")?;
                if exec!(
                    "update slots set state='closed' where id=$1 and state='blocked' and media_started and encode(sha256(fence::text::bytea),'hex')=$2",
                    target,
                    proof
                ) != 1
                {
                    bail!("409")
                }
                exec!(
                    "insert into audit(actor,action,target) values($1,'remote_closure_confirmed',$2)",
                    uid,
                    target
                );
            }
            ("GET", ["admin", "health"]) => {
                out = val!(
                    "select jsonb_build_object('active',count(*) filter(where state='active'),'blocked',count(*) filter(where state='blocked'),'failures',(select count(*) from events),'uncertain',(select count(*) from jobs where state in ('blocked','unknown'))) from slots"
                )
            }
            ("GET", ["admin", "line-fees"]) if fleet::named() => {
                out = val!(
                    "select coalesce(jsonb_agg(jsonb_build_object('line',line,'amount',amount,'period',to_char(period,'YYYY-MM'),'currency','EUR') order by period desc,line),'[]') from line_fees"
                )
            }
            ("POST", ["admin", "line-fees"] | ["admin", "line-fees", "preview"])
                if fleet::named() =>
            {
                out = invoice::line_fee(&mut tx, uid, &v, path == "admin/line-fees").await?
            }
            ("GET", ["admin", "charges"]) => {
                out = val!(
                    "select coalesce(jsonb_agg(to_jsonb(c)-'ws' order by started desc,id),'[]') from (select * from charges where state='closed' order by started desc,id limit 100)c"
                )
            }
            ("POST", ["admin", "charges", "preview"]) | ("POST", ["admin", "charges"]) => {
                out = invoice::plan(&mut tx, uid, &v, path == "admin/charges").await?
            }
            ("GET", ["admin", "usage"]) => {
                out = val!(
                    "select jsonb_build_object('held',coalesce(sum(hold),0),'spent',coalesce(sum(spent),0),'currency','EUR') from slots"
                )
            }
            _ => bail!("404"),
        }
    } else {
        let w = ws.ok_or(anyhow::anyhow!("403"))?;
        scope(&mut tx, w).await?;
        match (verb, parts.as_slice()) {
            ("GET", ["oauth", "request"]) | ("POST", ["oauth", "consent"]) if sandbox() => {
                let ticket = header("cookie")
                    .split(';')
                    .find_map(|x| x.trim().strip_prefix("__Host-connect="))
                    .unwrap_or_default();
                out = oauth::consent(&mut tx, w, &browser, ticket, (verb == "POST").then_some(&v))
                    .await?;
            }
            ("GET" | "POST", ["mcp", "delegation"]) if sandbox() => {
                out = delegation::settings(&mut tx, w, (verb == "POST").then_some(&v)).await?;
            }
            ("GET", ["mcp"]) if sandbox() => {
                out = val!(
                    "select jsonb_build_object('history',coalesce((select history from ai_grants where ws=$1 and expires>now() and not exists(select from oauth_secrets where ws=$1 and kind='code')),false),'active',exists(select from ai_grants where ws=$1 and expires>now() and not exists(select from oauth_secrets where ws=$1 and kind='code')),'expires',(select expires from ai_grants where ws=$1 and expires>now()),'subscribed',exists(select from ai_subscriptions where ws=$1 and expires>now()))",
                    w
                );
            }
            ("POST", ["mcp"]) | ("DELETE", ["mcp"]) if sandbox() => {
                if verb == "POST" && v["consent"] != true {
                    bail!("422")
                }
                sqlx::query("select pg_advisory_xact_lock(hashtextextended($1::uuid::text,1))")
                    .bind(w)
                    .fetch_one(&mut *tx)
                    .await?;
                if verb == "POST"
                    && !sqlx::query_scalar::<_, bool>(
                        "select exists(select from assignments where ws=$1 and ended is null and not pooled) or exists(select from optional_coverage where ws=$1)",
                    )
                    .bind(w)
                    .fetch_one(&mut *tx)
                    .await?
                {
                    bail!("403")
                }
                let history = verb == "POST" && oauth::history(&v)?;
                let removed = exec!("delete from ai_grants where ws=$1", w);
                if verb == "DELETE" {
                    if removed > 0 {
                        privacy::restrict(&p, tx, "ai_revoke", w).await?;
                    } else {
                        tx.commit().await?;
                        privacy::flush(&p).await?;
                    }
                    return Ok(reply(out));
                }
                if removed > 0 {
                    privacy::record("ai_revoke", w).await?;
                }
                if verb == "POST" {
                    let secret = token();
                    exec!(
                        "insert into ai_grants(ws,digest,expires,history) values($1,$2,now()+interval '24 hours',$3)",
                        w,
                        hash(&secret),
                        history
                    );
                    out = json!({"token":secret});
                }
            }
            ("GET", ["costs"]) => {
                out = val!(
                    "select jsonb_build_object('line_optional',exists(select from optional_coverage where ws=$1),'internal',exists(select from internal_subscriptions where ws=$1 and ended is null),'input',coalesce(sum(input),0),'output',coalesce(sum(output),0),'receipts',coalesce(sum(receipts),0),'active_ms',sum(active_ms),'live_usd',sum(live_usd),'astra_usd',sum(astra_usd),'unpriced',coalesce(sum(unpriced),0),'reserved_eur',coalesce(sum(reserved_eur),0),'estimate',coalesce(sum(estimate),0),'invoiced',coalesce(sum(invoiced),0),'carrier',coalesce(sum(carrier),0),'openai',coalesce(sum(openai),0),'budget',coalesce(sum(budget),0),'currency','EUR') from charges where ws=$1",
                    w
                )
            }
            ("GET", ["tasks"]) => {
                out = val!(
                    "select coalesce(jsonb_agg(to_jsonb(r)-'source_call'-'source_task' || jsonb_strip_nulls(jsonb_build_object('source_call',r.source_call,'source_task',r.source_task)) order by r.created desc,r.id desc),'[]')
                     from (select f.*,t.source_call,t.source_task from task_feedback f join outbound_tasks t using(id)
                     where t.ws=$1 and ($2::uuid is null or (f.created,f.id)<(select created,id from outbound_tasks where ws=$1 and id=$2))
                     order by f.created desc,f.id desc limit 30)r",
                    w,match header("x-cursor"){""=>None,s=>Some(uuid(s)?)}
                );
            }
            ("POST", ["tasks"]) => {
                ensure!(
                    sandbox() || field(&v, "destination")?.starts_with('+'),
                    "422"
                );
                out = personal::create(&mut tx, w, &v, None).await?;
            }
            ("POST", ["tasks", id, "confirm"]) if sandbox() => {
                let request = outbound::approve(&mut tx, w, uuid(id)?, &v, None).await?;
                tx.commit().await?;
                tokio::spawn(outbound::dispatch(p, w, request));
                return Ok(reply(out));
            }
            ("POST", ["tasks", id, "cancel"]) => {
                if exec!(
                    "update outbound_tasks set state='cancelled',version=version+1 where id=$1 and version=$2 and state='draft'",
                    uuid(id)?,
                    v["version"].as_i64().unwrap_or(-1)
                ) != 1
                {
                    bail!("409")
                }
            }
            ("GET", ["line"]) => {
                out = val!(
                    "select jsonb_build_object('did',l.did,'state',l.state,'direct',a.direct,'verified',c.verified is not null and c.browser=$2 and c.expires>now(),'linked',exists(select from bindings where confirmed and revoked is null)) from assignments a join lines l on l.id=a.line left join challenges c on c.assignment=a.id where a.ws=$1 and a.ended is null and not a.pooled",
                    w,
                    &browser
                );
                if fleet::named() && out.is_object() {
                    out["registration"] = json!(fleet::registration(&mut tx, &out).await?);
                }
            }
            ("POST", ["line", "request"]) => {
                sqlx::query("select pg_advisory_xact_lock(hashtextextended($1::uuid::text,0))")
                    .bind(w)
                    .execute(&mut *tx)
                    .await?;
                ensure!(exec!(
                    "with pick as (select id from lines where state='available'
                       and exists(select from optional_coverage where ws=$1)
                       and not exists(select from assignments where ws=$1 and ended is null)
                       order by did limit 1 for update skip locked),
                     lease as (update lines set state='pending',ver=ver+1 from pick where lines.id=pick.id
                       returning lines.id,lines.ver)
                     insert into assignments(line,ws,ver) select id,$1,ver from lease", w
                ) == 1, "409");
            }
            ("POST", ["line", "challenges"]) => {
                use rand::Rng;
                let code = format!("{:06}", rand::thread_rng().gen_range(0..1000000));
                if exec!(
                    "insert into challenges(ws,assignment,ver,browser,digest,expires) select a.ws,a.id,a.ver,$2,$3,now()+interval '5 minutes' from assignments a join lines l on a.line=l.id where a.ws=$1 and a.ended is null and l.state='pending' on conflict(ws) do update set digest=$3,browser=$2,verified=null,attempts=3,expires=excluded.expires where challenges.expires<now()+interval '4 minutes'",
                    w,
                    &browser,
                    verification_digest(w, &code)?
                ) == 0
                {
                    bail!("429")
                }
                out = json!({"code":code})
            }
            ("POST", ["line", "confirm"]) => {
                let forwarded = v["forwarded"].as_bool().ok_or(anyhow::anyhow!("422"))?;
                let line=sqlx::query_scalar::<_,Uuid>("update assignments a set direct=true from challenges c where a.id=c.assignment and a.ver=c.ver and a.direct=$1 and a.ended is null and c.browser=$2 and c.verified is not null and c.expires>now() returning a.line").bind(forwarded).bind(&browser).fetch_optional(&mut *tx).await?.ok_or(anyhow::anyhow!("409"))?;
                exec!("delete from challenges");
                if forwarded
                    && exec!(
                        "update lines set state='active' where id=$1 and state='pending'",
                        line
                    ) == 0
                {
                    bail!("409")
                }
            }
            ("GET", ["assistant"]) => {
                out = val!("select settings||jsonb_build_object('version',v) from assistants")
            }
            ("PATCH", ["assistant"]) => {
                if !["marin", "cedar"].contains(&field(&v, "voice")?)
                    || !matches!(v["language"].as_str(), Some("it" | "en" | "ru"))
                    || !matches!(
                        v["summary"].as_str(),
                        Some("it" | "en" | "ru" | "de" | "fr" | "es")
                    )
                    || field(&v, "name")?.chars().count() > 40
                    || v["greeting"].as_str().is_none_or(|s| s.len() > 256)
                    || !v["enabled"].is_boolean()
                    || !(1..=30).contains(&v["days"].as_i64().unwrap_or(0))
                {
                    bail!("422")
                }
                if exec!(
                    "update assistants set settings=$1,v=v+1 where v=$2",
                    &v,
                    v["version"].as_i64().unwrap_or(-1)
                ) == 0
                {
                    bail!("409")
                }
            }
            ("GET", ["calls"]) | ("POST", ["export"]) => {
                let cursor = header("x-cursor");
                let search = header("x-search");
                if search.len() > 512 {
                    bail!("422")
                }
                let query = url::form_urlencoded::parse(format!("q={search}").as_bytes())
                    .next()
                    .unwrap()
                    .1
                    .into_owned();
                out = val!(
                    "select coalesce(jsonb_agg(to_jsonb(r)),'[]') from (select id,started,outcome,summary,right(caller,2) as suffix from calls where ($1::uuid is null or arrival<(select arrival from calls where id=$1)) and strpos(lower(coalesce(summary,'')),lower($2))>0 order by arrival desc limit 30)r",
                    if cursor.is_empty() {
                        None
                    } else {
                        Some(uuid(cursor)?)
                    },
                    query
                )
            }
            ("GET", ["calls", id]) => {
                out = val!(
                    "select jsonb_build_object('id',id,'started',started,'outcome',outcome,'summary',summary,'caller',caller,'transcript',(select jsonb_agg(body order by seq) from utterances where id=$1)) from calls where id=$1",
                    uuid(id)?
                )
            }
            ("DELETE", ["calls", id]) => {
                if exec!(
                    "delete from calls where id=$1 and ended is not null",
                    uuid(id)?
                ) == 0
                {
                    bail!("404")
                }
                privacy::record("delete", uuid(id)?).await?;
            }
            ("GET", ["telegram", "status"]) if runtime::site() => {
                out = bot::status(&p, &mut tx, w, &browser).await?
            }
            ("POST", ["telegram", "test"]) if runtime::site() => return bot::test(&p, tx, w).await,
            ("POST", ["telegram", "link"]) => {
                let name = if runtime::site() {
                    Some(bot::name(&p).await?)
                } else {
                    None
                };
                sqlx::query("select pg_advisory_xact_lock(hashtextextended($1::uuid::text,1))")
                    .bind(w)
                    .execute(&mut *tx)
                    .await?;
                exec!(
                    "delete from link_index where ws=$1 and expires<=clock_timestamp()",
                    w
                );
                exec!(
                    "update bindings set revoked=clock_timestamp(),link=null where revoked is null and not confirmed and expires<=clock_timestamp()"
                );
                if val!("select to_jsonb(exists(select from bindings where revoked is null))")
                    == true
                {
                    bail!("409")
                }
                let t = token();
                exec!(
                    "insert into link_index values($1,$2,now()+interval '5 minutes')",
                    hash(&t),
                    w
                );
                exec!(
                    "insert into bindings(ws,browser,link,expires) values($1,$2,$3,now()+interval '5 minutes')",
                    w,
                    &browser,
                    hash(&t)
                );
                out = if let Some(name) = name {
                    exec!(
                        "update bindings set pilot_bot=$1 where ws=$2 and link=$3",
                        bot::bot(),
                        w,
                        hash(&t)
                    );
                    json!({"url":format!("https://t.me/{name}?start={t}")})
                } else {
                    json!({"token":t})
                }
            }
            ("POST", ["telegram", "confirm"]) if runtime::site() => {
                let accepted = bot::confirm(&mut tx, w, &browser, &v).await?;
                tx.commit().await?;
                ensure!(accepted, "409");
                return Ok(reply(out));
            }
            ("POST", ["telegram", "confirm"]) => {
                if exec!(
                    "update bindings set confirmed=true,full_text=$2 where chat is not null and not confirmed and browser=$1 and revoked is null and expires>now()",
                    &browser,
                    v["full"] == true
                ) == 0
                {
                    bail!("409")
                }
            }
            ("DELETE", ["telegram", "link"]) | ("POST", ["line", "disconnect"]) => {
                if verb == "POST" {
                    sqlx::query("select pg_advisory_xact_lock(hashtextextended($1::uuid::text,0))")
                        .bind(w)
                        .execute(&mut *tx)
                        .await?;
                    ensure!(!sqlx::query_scalar::<_,bool>("select exists(select from assignments where ws=$1 and ended is null and pooled)").bind(w).fetch_one(&mut *tx).await?, "409");
                    exec!(
                        "update lines set state='quarantine' where id in(select line from assignments where ws=$1 and ended is null and not pooled)",
                        w
                    );
                    exec!(
                        "update assignments set ended=now() where ws=$1 and ended is null and not pooled",
                        w
                    );
                    sqlx::query("select pg_advisory_xact_lock(hashtextextended($1::uuid::text,1))")
                        .bind(w)
                        .execute(&mut *tx)
                        .await?;
                    exec!("delete from challenges");
                    exec!("delete from ai_grants where ws=$1", w);
                }
                if verb == "DELETE" {
                    exec!(
                        "select pg_advisory_xact_lock(hashtextextended($1::uuid::text,1))",
                        w
                    );
                }
                exec!("delete from link_index where ws=$1", w);
                exec!("update bindings set revoked=now(),link=null where revoked is null");
                exec!(
                    "update jobs set state=case when state='running' then 'unknown' else 'blocked' end,fence=null where ws=$1 and kind='send' and state in ('pending','running')",
                    w
                );
                privacy::restrict(
                    &p,
                    tx,
                    if verb == "POST" {
                        "disconnect"
                    } else {
                        "revoke"
                    },
                    w,
                )
                .await?;
                return Ok(reply(out));
            }
            _ => bail!("404"),
        }
    }
    tx.commit().await?;
    Ok(reply(out))
}
