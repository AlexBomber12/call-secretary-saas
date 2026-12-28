//! Dedicated Telegram transport. No inbound webhook on the public site.
use super::*;
use std::time::Duration;

pub fn bot() -> Option<i64> {
    static ID: std::sync::OnceLock<Option<i64>> = std::sync::OnceLock::new();
    *ID.get_or_init(|| {
        if runtime::site() {
            std::fs::read_to_string("/run/secrets/telegram-id")
                .ok()?
                .trim()
                .parse()
                .ok()
                .filter(|x| *x > 0)
        } else {
            None
        }
    })
}

pub async fn credential(p: &PgPool) -> Result<String> {
    let id = bot().ok_or(anyhow::anyhow!("503"))?;
    ensure!(!sqlx::query_scalar::<_,bool>("select coalesce((select (settings->>'paused')::boolean from provider_profiles where target='telegram' order by version desc limit 1),false)").fetch_one(p).await?,"503");
    let key = vault::read(p, "telegram").await?;
    ensure!(key.starts_with(&format!("{id}:")), "503");
    Ok(key)
}

async fn call(key: &str, method: &str, body: V) -> Result<V> {
    let client = reqwest::Client::builder()
        .unix_socket("/bot/bot.sock")
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .timeout(Duration::from_secs(10))
        .build()?;
    let response = client
        .post(format!("http://localhost/{method}"))
        .header("X-Bot", key)
        .json(&body)
        .send()
        .await?;
    ensure!(response.status().as_u16() == 200, "503");
    Ok(response.json().await?)
}

pub async fn name(p: &PgPool) -> Result<String> {
    let info = call(&credential(p).await?, "getMe", json!({})).await?;
    let name = field(&info["result"], "username")?;
    ensure!(
        name.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_'),
        "503"
    );
    Ok(name.to_owned())
}

pub async fn deliver(key: &str, chat: i64, text: &str) -> Delivery {
    ack(call(
        key,
        "sendMessage",
        secretary::providers::telegram(chat, text),
    )
    .await
    .ok())
}

async fn pair(p: &PgPool, key: &str, msg: &V) -> Result<()> {
    let chat = msg["chat"]["id"].as_i64().unwrap_or_default();
    if chat <= 0
        || msg["chat"]["type"] != "private"
        || msg["from"]["id"] != chat
        || msg["from"]["is_bot"] != false
    {
        return Ok(());
    }
    let Some(token) = msg["text"]
        .as_str()
        .and_then(|v| v.strip_prefix("/start "))
        .filter(|t| t.len() == 43)
    else {
        return Ok(());
    };
    let mut tx = p.begin().await?;
    let link = hash(token);
    let Some(w) = sqlx::query_scalar::<_, Uuid>(
        "delete from link_index where link=$1 and expires>clock_timestamp() returning ws",
    )
    .bind(&link)
    .fetch_optional(&mut *tx)
    .await?
    else {
        return Ok(());
    };
    scope(&mut tx, w).await?;
    let code = format!("{:06}", rand::random::<u64>() % 1_000_000);
    let changed=sqlx::query("update bindings set pending_chat=$2,link=$3 where ws=$4 and link=$1 and pilot_bot=$5 and pending_chat is null and not confirmed and revoked is null and expires>clock_timestamp()")
         .bind(link).bind(chat).bind(digest(&format!("bot/{w}/{code}"))).bind(w).bind(bot()).execute(&mut *tx).await?.rows_affected();
    tx.commit().await?;
    // Consume first. A crash or missing acknowledgement must never resend a code.
    if changed == 1 {
        deliver(key, chat, &format!("hellofor.me · {code}")).await;
    }
    Ok(())
}

pub async fn poll(p: PgPool) {
    let mut offset = 0_i64;
    loop {
        tokio::time::sleep(Duration::from_secs(1)).await;
        let result = async {
            if !sqlx::query_scalar::<_, bool>(
                "select exists(select from link_index where expires>now())",
            )
            .fetch_one(&p)
            .await?
            {
                // After a week of inactivity Telegram may randomize update IDs.
                // Re-reading an old /start is safe: its claim was consumed in SQL.
                offset = 0;
                return Ok::<_, anyhow::Error>(());
            }
            let key = credential(&p).await?;
            let reply = call(
                &key,
                "getUpdates",
                json!({"offset":offset,"limit":20,"timeout":5,"allowed_updates":["message"]}),
            )
            .await?;
            let updates = reply["result"]
                .as_array()
                .ok_or(anyhow::anyhow!("updates"))?;
            for update in updates {
                let Some(id) = update["update_id"]
                    .as_i64()
                    .filter(|i| *i >= offset && *i < i64::MAX)
                else {
                    continue;
                };
                pair(&p, &key, &update["message"]).await?;
                offset = id + 1;
            }
            Ok(())
        }
        .await;
        if result.is_err() {
            tokio::time::sleep(Duration::from_secs(6)).await;
        }
    }
}

pub async fn status(p: &PgPool, tx: &mut Tx, w: Uuid, browser: &str) -> Result<V> {
    if bot().is_none() {
        // Old sites may have no Telegram migration. Revocation still works.
        let linked = sqlx::query_scalar::<_, bool>(
            "select exists(select from bindings where ws=$1 and confirmed and revoked is null)",
        )
        .bind(w)
        .fetch_one(&mut **tx)
        .await?;
        return Ok(json!({"available":false,"linked":linked}));
    }
    let mut status=sqlx::query_scalar::<_,V>("select jsonb_build_object('linked',confirmed,'full',full_text,'pending',not confirmed,'same',browser=$2,'current',pilot_bot=$3,
      'delivery',(select j.state from jobs j join outbox o on o.id=j.id and o.ws=j.ws join calls c on c.id=j.id where o.ws=b.ws and o.binding=b.id order by c.arrival desc limit 1))
      from bindings b where ws=$1 and revoked is null and (confirmed or expires>clock_timestamp())")
      .bind(w).bind(browser).bind(bot()).fetch_optional(&mut **tx).await?.unwrap_or(json!({}));
    status["available"] =
        json!(std::path::Path::new("/bot/bot.sock").exists() && credential(p).await.is_ok());
    Ok(status)
}

pub async fn confirm(tx: &mut Tx, w: Uuid, browser: &str, v: &V) -> Result<bool> {
    let code = field(v, "code")?;
    ensure!(
        code.len() == 6 && code.bytes().all(|x| x.is_ascii_digit()) && v["full"].is_boolean(),
        "422"
    );
    let matched=sqlx::query_scalar::<_,bool>("update bindings set proof_attempts=proof_attempts+1 where ws=$1 and browser=$2 and not confirmed and revoked is null and expires>clock_timestamp() and pilot_bot=$3 and pending_chat is not null and proof_attempts<5 returning link=$4")
        .bind(w).bind(browser).bind(bot()).bind(digest(&format!("bot/{w}/{code}"))).fetch_optional(&mut **tx).await?;
    if matched != Some(true) {
        return Ok(false);
    }
    let row=sqlx::query("update bindings set confirmed=true,chat=pending_chat,pending_chat=null,link=null,full_text=$2 where ws=$1 and browser=$3 and not confirmed and revoked is null and expires>clock_timestamp()")
       .bind(w).bind(v["full"]==true).bind(browser).execute(&mut **tx).await.map_err(|_|anyhow::anyhow!("409"))?;
    Ok(row.rows_affected() == 1)
}

pub async fn test(p: &PgPool, mut tx: Tx, w: Uuid) -> Result<Response> {
    let key = credential(p).await?;
    let chat=sqlx::query_scalar::<_,i64>("update bindings set tested_at=clock_timestamp() where ws=$1 and pilot_bot=$2 and confirmed and revoked is null and (tested_at is null or tested_at<now()-interval '1 minute') returning chat")
        .bind(w).bind(bot()).fetch_optional(&mut *tx).await?.ok_or(anyhow::anyhow!("429"))?;
    tx.commit().await?;
    let state = match deliver(&key, chat, "hellofor.me · Telegram ✓").await {
        Delivery::Sent => "sent",
        Delivery::Unknown => "unknown",
        _ => "blocked",
    };
    Ok(reply(json!({"state":state})))
}
