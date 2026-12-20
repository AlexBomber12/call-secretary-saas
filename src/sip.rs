use super::*;
use anyhow::{anyhow, ensure};
use hmac::{Hmac, Mac};
use sha2::Sha256;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

fn now() -> Result<u64> {
    Ok(SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs())
}
pub(super) async fn gateway(command: Option<V>) -> Result<V> {
    ensure!(sandbox());
    let nonce = token();
    let mut req = json!({"at":now()?,"nonce":nonce});
    if let Some(q) = command.as_ref() {
        req["command"] = q.clone();
    }
    let raw = serde_json::to_vec(&req)?;
    let key = std::env::var("PBX_KEY")?;
    ensure!(key.len() == 64);
    let mut signer = Hmac::<Sha256>::new_from_slice(key.as_bytes())?;
    let mut verifier = signer.clone();
    signer.update(&raw);
    let response = reqwest::Client::builder()
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .timeout(Duration::from_secs(if command.is_some() { 16 } else { 2 }))
        .build()?
        .post("http://asterisk:9094/control")
        .header("X-Proof", format!("{:x}", signer.finalize().into_bytes()))
        .body(raw)
        .send()
        .await?
        .error_for_status()?;
    let h = response
        .headers()
        .get("x-proof")
        .ok_or(anyhow!("unsigned"))?
        .to_str()?;
    ensure!(h.len() == 64 && h.is_ascii() && response.content_length().is_some_and(|n| n <= 2048));
    let tag = (0..64)
        .step_by(2)
        .map(|i| u8::from_str_radix(&h[i..i + 2], 16))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let bytes = response.bytes().await?;
    verifier.update(&bytes);
    verifier.verify_slice(&tag)?;
    let data: V = serde_json::from_slice(&bytes)?;
    ensure!(data["nonce"] == nonce);
    Ok(data)
}
fn matches_head(status: &V, s: &V) -> bool {
    let key = s["ingress"].as_str().unwrap_or("");
    status["healthy"] == true
        && status["heads"][key].as_i64().unwrap_or(0) == s["epoch"].as_i64().unwrap_or(-1)
        && status["versions"][key].as_i64().unwrap_or(0) == s["active"].as_i64().unwrap_or(-1)
}
pub async fn list(t: &mut Tx) -> Result<V> {
    let mut rows: Vec<V> = sqlx::query_scalar("select to_jsonb(s) from sip_status s order by did")
        .fetch_all(&mut **t)
        .await?;
    let status = gateway(None).await.unwrap_or_default();
    for r in &mut rows {
        let ingress = field(r, "ingress")?;
        let supported = matches!(ingress, "line1" | "line2" | "line3")
            && r["did"] == format!("+39060000{}", &ingress[4..]);
        r["healthy"] = json!(supported && matches_head(&status, r));
        r["registered"] = json!(r["healthy"] == true && r["active"] != 0);
    }
    Ok(V::Array(rows))
}

pub async fn plan(t: &mut Tx, uid: Uuid, v: &V, apply: bool) -> Result<V> {
    let line = uuid(field(v, "line")?)?;
    let action = field(v, "action")?;
    ensure!(
        matches!(action, "apply" | "rollback")
            && v.as_object()
                .is_some_and(|o| o.len() == if apply { 5 } else { 4 }),
        "422"
    );
    sqlx::query("select id from lines where id=$1 for update")
        .bind(line)
        .fetch_optional(&mut **t)
        .await?
        .ok_or(anyhow!("404"))?;
    let s: V = sqlx::query_scalar("select to_jsonb(s) from sip_status s where line=$1")
        .bind(line)
        .fetch_one(&mut **t)
        .await?;
    let ingress = field(&s, "ingress")?;
    ensure!(
        matches!(ingress, "line1" | "line2" | "line3")
            && s["did"] == format!("+39060000{}", &ingress[4..]),
        "422"
    );
    ensure!(
        matches!(field(&s, "state")?, "available" | "suspended")
            && s["epoch"] == v["epoch"]
            && s["draft"] == v["version"]
            && s["outcome"] != "blocked"
            && s["outcome"] != "pending",
        "409"
    );
    ensure!(!sqlx::query_scalar::<_,bool>("select exists(select from assignments a join slots b using(ws) where a.line=$1 and a.ended is null and b.state in ('active','blocked'))").bind(line).fetch_one(&mut **t).await?,"409");
    let target = if action == "apply" {
        &s["draft"]
    } else {
        &s["previous"]
    };
    let revision = target.as_i64().ok_or(anyhow!("409"))?;
    ensure!(target != &s["active"], "409");
    let mut config = V::Null;
    let mut preview = String::new();
    if revision > 0 {
        config = sqlx::query_scalar(
            "select settings from provider_profiles where target=$1 and version=$2",
        )
        .bind(format!("sip-{line}"))
        .bind(revision)
        .fetch_one(&mut **t)
        .await?;
        ensure!(
            config["host"] == "sip.example.invalid"
                && config["transport"] == "udp"
                && matches!(config["port"].as_u64(), Some(5070 | 5071)),
            "422"
        );
        config["revision"] = json!(revision);
        let account = field(&config, "account")?;
        let port = config["port"].as_i64().ok_or(anyhow!("422"))?;
        let slot = field(&config, "slot")?;
        preview = format!(
            "[cs-{ingress}-v{revision}]\ntype=registration\ntransport=transport\nserver_uri=sip:127.0.0.1:{port}\nclient_uri=sip:{account}@127.0.0.1:{port}\ncontact_user={ingress}\n; slot {slot}"
        );
    }
    let epoch = s["epoch"].as_i64().ok_or(anyhow!("409"))? + 1;
    let proof = digest(&json!(["sip-v1", uid, s, action, config]).to_string());
    ensure!(matches_head(&gateway(None).await?, &s), "409");
    if apply {
        ensure!(v["proof"] == proof, "409");
        let id = Uuid::new_v4();
        let command = json!({"id":id,"action":action,"line":ingress,"epoch":epoch,"before":s["active"],"revision":revision,"profile":config,"deadline":now()?+30});
        sqlx::query("insert into sip_changes(id,line,epoch,actor,prior_state,active,previous,command,outcome) values($1,$2,$3,$4,$5,$6,$7,$8,'pending')")
 .bind(id).bind(line).bind(epoch).bind(uid).bind(field(&s,"state")?).bind(s["active"].as_i64()).bind(s["previous"].as_i64()).bind(command).execute(&mut **t).await?;
        sqlx::query("update lines set state='maintenance' where id=$1")
            .bind(line)
            .execute(&mut **t)
            .await?;
        sqlx::query("insert into audit(actor,action,target) values($1,$2,$3)")
            .bind(uid)
            .bind(format!("sip/{action}/{epoch}/v{revision}"))
            .bind(line)
            .execute(&mut **t)
            .await?;
    }
    Ok(json!({"proof":proof,"before":s["active"],"after":revision,"config":preview,"epoch":epoch}))
}

pub async fn reconcile(t: &mut Tx, v: &V) -> Result<()> {
    let n=sqlx::query("update sip_changes set outcome='pending',attempts=0,due=now() where line=$1 and epoch=$2 and outcome='blocked'").bind(uuid(field(v,"line")?)?).bind(v["epoch"].as_i64().ok_or(anyhow!("422"))?).execute(&mut **t).await?;
    ensure!(n.rows_affected() == 1, "409");
    Ok(())
}

pub async fn worker(p: PgPool) {
    loop {
        if step(&p).await.is_err() {
            eprintln!("sip_control_unavailable");
        }
        tokio::time::sleep(Duration::from_millis(300)).await;
    }
}
async fn step(p: &PgPool) -> Result<()> {
    let Some(row)=sqlx::query("update sip_changes set due=now()+interval '20 seconds',attempts=attempts+1 where id=(select id from sip_changes where outcome='pending' and due<=now() order by due limit 1 for update skip locked) returning *").fetch_optional(p).await? else{return Ok(())};
    let cmd = row.get::<V, _>("command");
    let result = if row.get::<i32, _>("attempts") <= 3 {
        gateway(Some(cmd.clone())).await.unwrap_or_default()
    } else {
        V::Null
    };
    let status = match result["outcome"].as_str() {
        Some(s @ ("applied" | "reverted" | "restored" | "refused" | "blocked")) => s,
        _ if row.get::<i32, _>("attempts") < 3 => return Ok(()),
        _ => "blocked",
    };
    let changed = matches!(status, "applied" | "reverted");
    let line = row.get::<Uuid, _>("line");
    let mut t = p.begin().await?;
    sqlx::query("select id from lines where id=$1 for update")
        .bind(line)
        .execute(&mut *t)
        .await?;
    let n=sqlx::query("update sip_changes set outcome=$1,previous=case when $2 then active else previous end,active=case when $2 then $3 else active end where id=$4 and outcome='pending' and attempts=$5")
 .bind(status).bind(changed).bind(cmd["revision"].as_i64()).bind(row.get::<Uuid,_>("id")).bind(row.get::<i32,_>("attempts")).execute(&mut *t).await?;
    ensure!(n.rows_affected() == 1);
    if status != "blocked" {
        sqlx::query("update lines set state=$1 where id=$2 and state='maintenance'")
            .bind(row.get::<&str, _>("prior_state"))
            .bind(line)
            .execute(&mut *t)
            .await?;
    }
    sqlx::query("insert into audit(actor,action,target) values($1,$2,$3)")
        .bind(row.get::<Uuid, _>("actor"))
        .bind(format!("sip/{status}/{}", cmd["epoch"]))
        .bind(line)
        .execute(&mut *t)
        .await?;
    t.commit().await?;
    Ok(())
}
