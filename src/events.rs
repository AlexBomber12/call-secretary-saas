//! A subscription identifies a receiver. No caller-supplied chat ID, redirects or proxy.
use anyhow::{Result, anyhow, ensure};
use base64::{Engine, engine::general_purpose::STANDARD};
use hmac::{Hmac, Mac};
use reqwest::{Client, redirect::Policy};
use secretary::{hash, sandbox, scope, token, vault};
use serde_json::{Value as V, json};
use sha2::Sha256;
use sqlx::{PgPool, Row};
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use subtle::ConstantTimeEq;
use uuid::Uuid;

const NAME: &str = "secretary.updated";
const RESULT: &str = "task.result";
const DEST: &str = "https://receiver.example.invalid/mcp";

pub fn catalog(history: bool) -> V {
    let id = json!({"type":"string","format":"uuid"});
    let payload = json!({"type":"object","properties":{"kind":{"enum":["message","task"]},"id":id,"version":{"type":"integer"}},"required":["kind","id","version"],"additionalProperties":false});
    let mut task = payload.clone();
    task["properties"]["kind"] = json!({"enum":["task"]});
    let mut result = json!({"events":[
      {"name":NAME,"description":"General updates, excluding tasks routed to individual chats.","delivery":["webhook"],
       "inputSchema":{"type":"object","properties":{},"additionalProperties":false},"payloadSchema":payload},
      {"name":RESULT,"description":"Monitor this numbered task in its originating chat. Use the creation idempotency_key as reference. On delivery call get_task with data.id and report the latest reply or uncertainty here. Never redial.","delivery":["webhook"],
       "inputSchema":{"type":"object","properties":{"task_id":id,"reference":id},"required":["task_id","reference"],"additionalProperties":false},"payloadSchema":task}
    ]});
    if !history {
        result["events"]
            .as_array_mut()
            .unwrap()
            .retain(|e| e["name"] == RESULT);
    }
    result
}

fn fixture() -> Result<Vec<u8>> {
    ensure!(sandbox());
    let key = std::env::var("MCP_FIXTURE_KEY")?;
    ensure!(key.len() == 64);
    Ok(key.into_bytes())
}

fn key(secret: &str) -> Result<Vec<u8>> {
    let bytes = STANDARD.decode(secret.strip_prefix("whsec_").ok_or(anyhow!("format"))?)?;
    ensure!((24..=64).contains(&bytes.len()));
    Ok(bytes)
}

fn signature(k: &[u8], msg: &str) -> Result<String> {
    let mut mac = Hmac::<Sha256>::new_from_slice(k)?;
    mac.update(msg.as_bytes());
    Ok(format!(
        "v1,{}",
        STANDARD.encode(mac.finalize().into_bytes())
    ))
}

fn public_ip(ip: std::net::Ipv4Addr) -> bool {
    let [a, b, c, _] = ip.octets();
    !matches!(a, 0 | 10 | 127 | 224..=255)
        && !matches!(
            (a, b),
            (100, 64..=127) | (169, 254) | (172, 16..=31) | (192, 168) | (198, 18..=19)
        )
        && !matches!(
            (a, b, c),
            (192, 0, _) | (192, 88, 99) | (198, 51, 100) | (203, 0, 113)
        )
}

async fn transport(url: &str) -> Result<(Client, String)> {
    let builder = Client::builder()
        .no_proxy()
        .redirect(Policy::none())
        .timeout(Duration::from_secs(2));
    if sandbox() {
        let path = match url {
            DEST => "event",
            "https://receiver.example.invalid/chat/a" => "chat/a",
            "https://receiver.example.invalid/chat/b" => "chat/b",
            _ => anyhow::bail!("fixture only"),
        };
        return Ok((builder.build()?, format!("http://peer:8000/{path}")));
    }
    // A future operator must configure the exact verified receiver host. Re-resolve
    // and pin each connection. Never follow a callback to an internal address.
    let parsed = reqwest::Url::parse(url)?;
    let host = parsed.domain().ok_or(anyhow!("host"))?;
    ensure!(
        parsed.scheme() == "https"
            && parsed.username().is_empty()
            && parsed.password().is_none()
            && parsed.fragment().is_none()
            && parsed.port_or_known_default() == Some(443)
            && host == std::env::var("MCP_CALLBACK_HOST")?
    );
    let mut ips = vec![];
    for addr in
        tokio::time::timeout(Duration::from_secs(1), tokio::net::lookup_host((host, 443))).await??
    {
        if let std::net::IpAddr::V4(ip) = addr.ip() {
            ensure!(public_ip(ip));
            ips.push(addr);
        }
    }
    ensure!(!ips.is_empty());
    Ok((
        builder
            .https_only(true)
            .resolve_to_addrs(host, &ips)
            .build()?,
        parsed.to_string(),
    ))
}

struct Receiver {
    url: String,
    key: Vec<u8>,
    previous: Option<Vec<u8>>,
}
impl Receiver {
    async fn stored(sid: &str, data: Option<Vec<u8>>, old: Option<Vec<u8>>) -> Result<Self> {
        let Some(data) = data else {
            return Ok(Self {
                url: DEST.into(),
                key: fixture()?,
                previous: None,
            });
        };
        let (url, secret): (String, String) =
            serde_json::from_str(&vault::open_callback(sid, data).await?)?;
        let previous = if let Some(old) = old {
            let (prior, s): (String, String) =
                serde_json::from_str(&vault::open_callback(sid, old).await?)?;
            ensure!(prior == url);
            Some(key(&s)?)
        } else {
            None
        };
        Ok(Self {
            url,
            key: key(&secret)?,
            previous,
        })
    }
    async fn send(&self, sid: &str, id: &str, event: &V) -> Result<reqwest::Response> {
        let (client, url) = transport(&self.url).await?;
        let ts = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs();
        let body = event.to_string();
        let msg = format!("{id}.{ts}.{body}");
        let mut sig = signature(&self.key, &msg)?;
        if let Some(old) = &self.previous {
            sig.push(' ');
            sig.push_str(&signature(old, &msg)?);
        }
        Ok(client
            .post(url)
            .header("Content-Type", "application/json")
            .header("webhook-id", id)
            .header("webhook-timestamp", ts)
            .header("webhook-signature", sig)
            .header("X-MCP-Subscription-Id", sid)
            .body(body)
            .send()
            .await?)
    }
}

pub async fn subscribe(pool: &PgPool, w: Uuid, g: Uuid, p: &V, add: bool) -> Result<V> {
    let d = &p["delivery"];
    let url = d["url"].as_str().ok_or(anyhow!("url"))?;
    ensure!(url.len() <= 2048 && d["mode"] == "webhook" && p["cursor"].is_null());
    let args = &p["arguments"];
    let task = if p["name"] == RESULT {
        ensure!(args.as_object().is_some_and(|o| o.len() == 2) && url != DEST);
        let id: Uuid = serde_json::from_value(args["task_id"].clone())?;
        let reference: Uuid = serde_json::from_value(args["reference"].clone())?;
        Some((id, reference))
    } else {
        ensure!(p["name"] == NAME && args == &json!({}) && url == DEST && sandbox());
        None
    };
    let sid = if task.is_none() {
        hash(&format!("{w}:{g}:{NAME}:{DEST}"))
    } else {
        hash(&json!([w, g, p["name"], task, url]).to_string())
    };
    if !add {
        sqlx::query("delete from ai_subscriptions where ws=$1 and generation=$2 and sid=$3")
            .bind(w)
            .bind(g)
            .bind(&sid)
            .execute(pool)
            .await?;
        return Ok(json!({}));
    }
    let ttl = p
        .get("ttlMs")
        .filter(|v| !v.is_null())
        .map_or(86400000, |v| v.as_i64().unwrap_or(0))
        .min(86400000);
    ensure!(ttl > 0);
    let secret = d["secret"].as_str().ok_or(anyhow!("secret"))?;
    let supplied = key(secret)?;
    if let Some((id, reference)) = task {
        let mut tx = pool.begin().await?;
        scope(&mut tx, w).await?;
        sqlx::query("select 1 from outbound_tasks where id=$1 and dedupe=$2 and origin_generation=$3
          and (state='draft' or exists(select from ai_subscriptions where sid=$4 and expires>now()))
          and not exists(select from ai_subscriptions where ws=$5 and task=$1 and sid<>$4 and expires>now())")
          .bind(id).bind(reference).bind(g).bind(&sid).bind(w).fetch_one(&mut *tx).await?;
        tx.commit().await?;
    } else {
        let challenge = token();
        let mut mac = Hmac::<Sha256>::new_from_slice(&fixture()?)?;
        mac.update(challenge.as_bytes());
        let mut proof = Hmac::<Sha256>::new_from_slice(&supplied)?;
        proof.update(challenge.as_bytes());
        mac.verify_slice(&proof.finalize().into_bytes())?;
    }
    // A refresh can reuse only the same verified grant, task, URL and key.
    // Compare the encrypted snapshot again on update to fence concurrent rotation.
    if task.is_some()
        && let Some(data) = sqlx::query_scalar::<_, Vec<u8>>(
            "select callback from ai_subscriptions where ws=$1 and generation=$2 and sid=$3
             and verified_at>clock_timestamp()-interval '60 seconds' and expires>clock_timestamp()")
             .bind(w).bind(g).bind(&sid).fetch_optional(pool).await?
        && bool::from(vault::open_callback(&sid, data.clone()).await?.as_bytes()
            .ct_eq(json!([url,secret]).to_string().as_bytes()))
        && let Some(expiry) = sqlx::query_scalar::<_,V>(
            "update ai_subscriptions s set expires=least(g.expires,clock_timestamp()+$5::bigint*interval '1 millisecond')
             from ai_grants g where s.ws=$1 and s.generation=$2 and s.sid=$3 and s.callback=$4
             and s.verified_at>clock_timestamp()-interval '60 seconds' and s.expires>clock_timestamp()
             and g.ws=s.ws and g.generation=s.generation and g.expires>clock_timestamp()
             and (g.access_until is null or g.access_until>clock_timestamp()) returning to_jsonb(s.expires)")
             .bind(w).bind(g).bind(&sid).bind(data).bind(ttl).fetch_optional(pool).await?
    {
        return Ok(json!({"id":sid,"refreshBefore":expiry,"cursor":null,"truncated":false}));
    }
    let receiver = Receiver {
        url: url.into(),
        key: supplied,
        previous: None,
    };
    let nonce = token();
    let mut response = receiver
        .send(
            &sid,
            &token(),
            &json!({"type":"verification","challenge":nonce}),
        )
        .await?;
    ensure!(response.status().is_success());
    let mut body = Vec::new();
    while let Some(bytes) = response.chunk().await? {
        ensure!(body.len() + bytes.len() <= 4096);
        body.extend_from_slice(&bytes);
    }
    let echoed = serde_json::from_slice::<V>(&body)?;
    ensure!(bool::from(
        echoed["challenge"]
            .as_str()
            .ok_or(anyhow!("challenge"))?
            .as_bytes()
            .ct_eq(nonce.as_bytes())
    ));
    let mut tx = pool.begin().await?;
    scope(&mut tx, w).await?;
    sqlx::query("select ws from ai_grants where ws=$1 and generation=$2 and expires>clock_timestamp() and (access_until is null or access_until>clock_timestamp()) for update")
        .bind(w).bind(g).fetch_one(&mut *tx).await?;
    sqlx::query("delete from ai_subscriptions where ws=$1 and expires<=clock_timestamp()")
        .bind(w)
        .execute(&mut *tx)
        .await?;
    let sealed = if let Some((id, reference)) = task {
        sqlx::query("select id from outbound_tasks where id=$1 and dedupe=$2 and origin_generation=$3
            and (state='draft' or exists(select from ai_subscriptions where sid=$4 and expires>clock_timestamp())) for update")
           .bind(id).bind(reference).bind(g).bind(&sid).fetch_one(&mut *tx).await?;
        let clear = json!([url, secret]).to_string();
        let existing = sqlx::query_scalar::<_, Vec<u8>>(
            "select callback from ai_subscriptions where sid=$1 for update",
        )
        .bind(&sid)
        .fetch_optional(&mut *tx)
        .await?;
        if let Some(data) = existing
            && bool::from(
                vault::open_callback(&sid, data.clone())
                    .await?
                    .as_bytes()
                    .ct_eq(clear.as_bytes()),
            )
        {
            Some(data)
        } else {
            Some(vault::seal_callback(&sid, &clear).await?)
        }
    } else {
        None
    };
    let expiry=sqlx::query_scalar::<_,V>("insert into ai_subscriptions as s(ws,generation,sid,expires,task,callback,verified_at)
       select ws,generation,$3,least(expires,clock_timestamp()+$4::bigint*interval '1 millisecond'),$5,$6,clock_timestamp()
       from ai_grants where ws=$1 and generation=$2 on conflict(sid) do update set expires=excluded.expires,verified_at=excluded.verified_at,
       previous=case when s.callback is distinct from excluded.callback then s.callback else s.previous end,
       rotate_until=case when s.callback is distinct from excluded.callback then now()+interval '60 seconds' else s.rotate_until end,
       callback=excluded.callback returning to_jsonb(expires)")
        .bind(w).bind(g).bind(&sid).bind(ttl).bind(task.map(|t|t.0)).bind(sealed).fetch_one(&mut *tx).await?;
    tx.commit().await?;
    Ok(json!({"id":sid,"refreshBefore":expiry,"cursor":null,"truncated":false}))
}

async fn next(pool: &PgPool) -> Result<bool> {
    let Some(id)=sqlx::query_scalar::<_,Uuid>("update ai_events e set attempts=attempts+1,
        due=now()+interval '3 seconds'*(1<<attempts) where id=(select e.id from ai_events e
        join ai_subscriptions s using(ws,sid) join accounts a using(ws)
        where not a.disabled and s.expires>now() and attempts<4 and due<=now() order by due limit 1 for update of e skip locked) returning id")
        .fetch_optional(pool).await? else{return Ok(false)};
    let mut tx = pool.begin().await?;
    let Some(row)=sqlx::query("select s.sid,s.callback,case when s.rotate_until>now() then s.previous end as old,
       jsonb_build_object('eventId',e.id,'name',case when s.task is null then 'secretary.updated' else 'task.result' end,
       'timestamp',e.created,'data',jsonb_build_object('kind',kind,'id',item,'version',version),'cursor',null) as payload
       from ai_subscriptions s join ai_events e using(ws,sid) join ai_grants g using(ws,generation) join accounts a using(ws)
       where e.id=$1 and not a.disabled and s.expires>clock_timestamp() and g.expires>clock_timestamp()
       and (s.task is null or (e.kind='task' and e.item=s.task)) for share of s,g")
       .bind(id).fetch_optional(&mut *tx).await? else{return Ok(true)};
    let sid = row.get("sid");
    let receiver = Receiver::stored(sid, row.get("callback"), row.get("old")).await?;
    let status = receiver
        .send(sid, &id.to_string(), &row.get("payload"))
        .await?
        .status();
    if status.as_u16() == 410 {
        sqlx::query("delete from ai_subscriptions where sid=$1")
            .bind(sid)
            .execute(&mut *tx)
            .await?;
    } else if status.is_success() || status.as_u16() == 413 {
        sqlx::query("delete from ai_events where id=$1")
            .bind(id)
            .execute(&mut *tx)
            .await?;
    }
    tx.commit().await?;
    Ok(true)
}
pub async fn deliver(pool: PgPool) {
    loop {
        if !matches!(next(&pool).await, Ok(true)) {
            tokio::time::sleep(Duration::from_millis(300)).await;
        }
    }
}
