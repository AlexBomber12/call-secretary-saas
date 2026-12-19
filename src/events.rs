//! Signed events to a single offline receiver. Never use a request URL as a network target.
use anyhow::{Result, ensure};
use base64::{Engine, engine::general_purpose::STANDARD};
use hmac::{Hmac, Mac};
use reqwest::{Client, redirect::Policy};
use secretary::{hash, sandbox, token};
use serde_json::{Value as V, json};
use sha2::Sha256;
use sqlx::{PgPool, Row};
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use uuid::Uuid;

const NAME: &str = "secretary.updated";
const DEST: &str = "https://receiver.example.invalid/mcp";

pub fn catalog() -> V {
    json!({"events":[{"name":NAME,"description":"A message or outbound task changed. Read the record with your own grant.","delivery":["webhook"],
    "inputSchema":{"type":"object","properties":{},"additionalProperties":false},
    "payloadSchema":{"type":"object","properties":{"kind":{"enum":["message","task"]},"id":{"type":"string","format":"uuid"},"version":{"type":"integer"}},"required":["kind","id","version"]}}]})
}

fn signer() -> Result<Hmac<Sha256>> {
    ensure!(sandbox());
    let key = std::env::var("MCP_FIXTURE_KEY")?;
    ensure!(key.len() == 64);
    Ok(Hmac::new_from_slice(key.as_bytes())?)
}

async fn send(sid: &str, id: &str, event: &V) -> Result<reqwest::Response> {
    let ts = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs();
    let body = event.to_string();
    let mut tag = signer()?;
    tag.update(format!("{id}.{ts}.{body}").as_bytes());
    let sig = STANDARD.encode(tag.finalize().into_bytes());
    let response = Client::builder()
        .no_proxy()
        .redirect(Policy::none())
        .timeout(Duration::from_secs(2))
        .build()?
        .post("http://peer:8000/event")
        .header("Content-Type", "application/json")
        .header("webhook-id", id)
        .header("webhook-timestamp", ts)
        .header("webhook-signature", format!("v1,{sig}"))
        .header("X-MCP-Subscription-Id", sid)
        .body(body)
        .send()
        .await?;
    ensure!(response.status().is_success());
    Ok(response)
}

pub async fn subscribe(pool: &PgPool, w: Uuid, g: Uuid, p: &V, add: bool) -> Result<V> {
    let d = &p["delivery"];
    ensure!(
        p["name"] == NAME
            && p["arguments"] == json!({})
            && d["mode"] == "webhook"
            && d["url"] == DEST
            && p["cursor"].is_null()
    );
    let sid = hash(&format!("{w}:{g}:{NAME}:{DEST}"));
    if !add {
        sqlx::query("delete from ai_subscriptions where ws=$1 and generation=$2")
            .bind(w)
            .bind(g)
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
    // The operator cannot enroll arbitrary endpoints. Only the ephemeral fixture key is accepted.
    let key = STANDARD.decode(
        d["secret"]
            .as_str()
            .and_then(|v| v.strip_prefix("whsec_"))
            .unwrap_or_default(),
    )?;
    let nonce = token();
    let mut supplied = Hmac::<Sha256>::new_from_slice(&key)?;
    supplied.update(nonce.as_bytes());
    let mut expected = signer()?;
    expected.update(nonce.as_bytes());
    expected.verify_slice(&supplied.finalize().into_bytes())?;
    let response = send(
        &sid,
        &token(),
        &json!({"type":"verification","challenge":nonce}),
    )
    .await?
    .json::<V>()
    .await?;
    let mut a = signer()?;
    let mut b = signer()?;
    a.update(nonce.as_bytes());
    b.update(
        response["challenge"]
            .as_str()
            .unwrap_or_default()
            .as_bytes(),
    );
    a.verify_slice(&b.finalize().into_bytes())?;
    let mut tx = pool.begin().await?;
    sqlx::query(
        "select ws from ai_grants where ws=$1 and generation=$2 and expires>now() for update",
    )
    .bind(w)
    .bind(g)
    .fetch_one(&mut *tx)
    .await?;
    sqlx::query("delete from ai_subscriptions where ws=$1 and expires<=now()")
        .bind(w)
        .execute(&mut *tx)
        .await?;
    let expiry=sqlx::query_scalar::<_,V>("insert into ai_subscriptions(ws,generation,sid,expires) select ws,generation,$3,least(expires,now()+$4::bigint*interval '1 millisecond') from ai_grants where ws=$1 and generation=$2 on conflict(ws) do update set expires=excluded.expires returning to_jsonb(expires)")
        .bind(w).bind(g).bind(&sid).bind(ttl).fetch_one(&mut *tx).await?;
    tx.commit().await?;
    Ok(json!({"id":sid,"refreshBefore":expiry,"cursor":null,"truncated":false}))
}

async fn next(pool: &PgPool) -> Result<bool> {
    let Some(row)=sqlx::query("update ai_events e set attempts=attempts+1,due=now()+interval '3 seconds' * (attempts+1) where id=(select e.id from ai_events e join ai_subscriptions s using(ws,sid) join accounts a using(ws) where not a.disabled and s.expires>now() and attempts<4 and due<=now() order by due limit 1 for update of e skip locked) returning id,sid,jsonb_build_object('eventId',id,'name','secretary.updated','timestamp',created,'data',jsonb_build_object('kind',kind,'id',item,'version',version),'cursor',null) as payload").fetch_optional(pool).await? else{return Ok(false)};
    let id: Uuid = row.get("id");
    // Persist the attempt first, then fence revocation against the bounded POST.
    let mut tx = pool.begin().await?;
    if sqlx::query("select s.ws from ai_subscriptions s join ai_events e using(ws,sid) where e.id=$1 and s.expires>clock_timestamp() for share of s")
        .bind(id).fetch_optional(&mut *tx).await?.is_none(){return Ok(true)}
    send(row.get("sid"), &id.to_string(), &row.get("payload")).await?;
    sqlx::query("delete from ai_events where id=$1")
        .bind(id)
        .execute(&mut *tx)
        .await?;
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
