use super::*;
use anyhow::{anyhow, bail};
use ring::aead::{AES_256_GCM, Aad, LessSafeKey, Nonce, UnboundKey};
use serde_json::Value;
use sqlx::Row;

fn wrapping(bytes: &[u8]) -> Result<LessSafeKey> {
    let k = UnboundKey::new(&AES_256_GCM, bytes).map_err(|_| anyhow!("vault key"))?;
    Ok(LessSafeKey::new(k))
}
async fn root() -> Result<LessSafeKey> {
    let b = if sandbox() {
        let s = env("LAB_VAULT_KEY");
        ensure!(s.len() == 64 && s.bytes().all(|c| c.is_ascii_hexdigit()));
        Sha256::digest(s.as_bytes()).to_vec()
    } else {
        tokio::fs::read("/run/secrets/vault-root").await?
    };
    wrapping(&b)
}
fn context(target: &str, slot: &str, generation: i64) -> String {
    format!("family-slot-v1/{target}/{slot}/{generation}")
}
fn seal(key: &LessSafeKey, aad: &str, value: &str) -> Result<Vec<u8>> {
    ensure!(
        (16..=512).contains(&value.len())
            && value.bytes().all(|b| b.is_ascii_alphanumeric()
                || b"-_:.=".contains(&b)
                || (aad.starts_with("family-slot-v1/smtp/") && b.is_ascii_graphic()))
    );
    encrypt(key, aad, value)
}
fn encrypt(key: &LessSafeKey, aad: &str, value: &str) -> Result<Vec<u8>> {
    let nonce = rand::random::<[u8; 12]>();
    let mut buf = value.as_bytes().to_vec();
    key.seal_in_place_append_tag(
        Nonce::assume_unique_for_key(nonce),
        Aad::from(aad.as_bytes()),
        &mut buf,
    )
    .map_err(|_| anyhow!("seal"))?;
    let mut sealed = nonce.to_vec();
    sealed.extend_from_slice(&buf);
    Ok(sealed)
}
fn open(key: &LessSafeKey, aad: &str, sealed: Vec<u8>) -> Result<String> {
    ensure!((44..=540).contains(&sealed.len()));
    decrypt(key, aad, sealed)
}
fn decrypt(key: &LessSafeKey, aad: &str, mut sealed: Vec<u8>) -> Result<String> {
    let nonce = Nonce::try_assume_unique_for_key(&sealed[..12]).map_err(|_| anyhow!("nonce"))?;
    let plain = key
        .open_in_place(nonce, Aad::from(aad.as_bytes()), &mut sealed[12..])
        .map_err(|_| anyhow!("unseal"))?;
    Ok(std::str::from_utf8(plain)?.into())
}

pub async fn seal_callback(sid: &str, data: &str) -> Result<Vec<u8>> {
    ensure!((16..=4096).contains(&data.len()));
    encrypt(&root().await?, &format!("mcp-callback-v1/{sid}"), data)
}
pub async fn open_callback(sid: &str, data: Vec<u8>) -> Result<String> {
    ensure!((44..=4124).contains(&data.len()));
    decrypt(&root().await?, &format!("mcp-callback-v1/{sid}"), data)
}

pub async fn read(p: &PgPool, target: &str) -> Result<String> {
    let profiles = match target {
        "realtime" => "voice_profiles",
        "google" | "responses" | "telegram" => "provider_profiles",
        _ => bail!("provider"),
    };
    let query=format!("select s.slot,s.generation,v.sealed from vault_slots s join vault_values v using(target,slot,generation)
 where s.target=$1 and s.state='ready' and s.slot=coalesce((select settings->>'slot' from {profiles} where target=$1 order by version desc limit 1),'A')");
    let row = sqlx::query(&query).bind(target).fetch_one(p).await?;
    open(
        &root().await?,
        &context(target, row.get("slot"), row.get("generation")),
        row.get("sealed"),
    )
}

pub async fn smtp(t: &mut Tx, slot: &str, generation: i64) -> Result<String> {
    let sealed = sqlx::query_scalar(
        "select sealed from vault_values where target='smtp' and slot=$1 and generation=$2",
    )
    .bind(slot)
    .bind(generation)
    .fetch_one(&mut **t)
    .await?;
    open(&root().await?, &context("smtp", slot, generation), sealed)
}

pub async fn lock(t: &mut Tx, target: &str, slot: &str) -> Result<i64> {
    let row = sqlx::query(
        "select generation,state from vault_slots where target=$1 and slot=$2 for update",
    )
    .bind(target)
    .bind(slot)
    .fetch_optional(&mut **t)
    .await?
    .ok_or(anyhow!("422"))?;
    ensure!(row.get::<&str, _>("state") == "ready", "409");
    Ok(row.get("generation"))
}

pub async fn request(t: &mut Tx, uid: Uuid, v: &Value) -> Result<()> {
    ensure!(v.as_object().is_some_and(|o| o.len() == 4), "422");
    let target = v["target"].as_str().ok_or(anyhow!("422"))?;
    let slot = v["slot"].as_str().ok_or(anyhow!("422"))?;
    let expected = v["generation"].as_i64().ok_or(anyhow!("422"))?;
    let version = v["version"].as_i64().ok_or(anyhow!("422"))?;
    let row = sqlx::query(
        "select generation,state from vault_slots where target=$1 and slot=$2 for update",
    )
    .bind(target)
    .bind(slot)
    .fetch_optional(&mut **t)
    .await?
    .ok_or(anyhow!("422"))?;
    ensure!(
        row.get::<i64, _>("generation") == expected
            && matches!(row.get::<&str, _>("state"), "ready" | "failed"),
        "409"
    );
    let current:Option<(i64,String)>=sqlx::query_as("select version,settings->>'slot' from provider_profiles where target=$1 order by version desc limit 1").bind(target).fetch_optional(&mut **t).await?;
    let (rev, active) = current.unwrap_or((0, "A".into()));
    ensure!(version == rev && active != slot, "409");
    sqlx::query("update vault_slots set state='pending' where target=$1 and slot=$2")
        .bind(target)
        .bind(slot)
        .execute(&mut **t)
        .await?;
    sqlx::query("insert into audit(actor,action) values($1,$2)")
        .bind(uid)
        .bind(format!("rotate/{target}/{slot}/after-{expected}"))
        .execute(&mut **t)
        .await?;
    Ok(())
}

async fn provision(p: &PgPool, voice: bool, initial: bool) -> Result<bool> {
    let mut t = p.begin().await?;
    let state = if initial { "empty" } else { "pending" };
    let Some(row)=sqlx::query("select target,slot,generation from vault_slots where state=$1 and (target='realtime')=$2 order by target,slot limit 1 for update skip locked")
 .bind(state).bind(voice).fetch_optional(&mut *t).await? else{return Ok(false)};
    let name = row.get::<&str, _>("target");
    let slot = row.get::<&str, _>("slot");
    let generation = row
        .get::<i64, _>("generation")
        .checked_add(1)
        .ok_or(anyhow!("generation"))?;
    let aad = context(name, slot, generation);
    let key = root().await?;
    let load = async {
        let value = if sandbox() {
            if initial && name == "smtp" {
                format!("fixture-smtp-{slot}-init")
            } else if initial {
                format!("fixture-{name}-{slot}")
            } else {
                format!("fixture-{name}-{slot}-{}", token())
            }
        } else {
            let value = tokio::fs::read_to_string(format!("/run/secrets/{name}-{slot}")).await?;
            value.trim_end().to_owned()
        };
        ensure!(!value.is_empty());
        let sealed = seal(&key, &aad, &value)?;
        ensure!(open(&key, &aad, sealed.clone())? == value);
        Ok::<_, anyhow::Error>(sealed)
    }
    .await;
    if let Ok(sealed) = load {
        sqlx::query("insert into vault_values values($1,$2,$3,$4) on conflict(target,slot) do update set generation=$3,sealed=$4").bind(name).bind(slot).bind(generation).bind(sealed).execute(&mut *t).await?;
        sqlx::query(
            "update vault_slots set state='ready',generation=$3 where target=$1 and slot=$2",
        )
        .bind(name)
        .bind(slot)
        .bind(generation)
        .execute(&mut *t)
        .await?;
    } else {
        sqlx::query("update vault_slots set state='failed' where target=$1 and slot=$2")
            .bind(name)
            .bind(slot)
            .execute(&mut *t)
            .await?;
    }
    t.commit().await?;
    Ok(true)
}

pub async fn start(p: &PgPool, voice: bool) -> Result<()> {
    root().await?;
    while provision(p, voice, true).await? {}
    let p = p.clone();
    tokio::spawn(async move {
        loop {
            tokio::time::sleep(std::time::Duration::from_millis(500)).await;
            if provision(&p, voice, false).await.is_err() {
                eprintln!("vault_unavailable")
            }
        }
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn binding_and_corruption() {
        let k = wrapping(&[1; 32]).unwrap();
        let ctx = context("google", "B", 2);
        let text = "synthetic-only-test";
        let mut b = seal(&k, &ctx, text).unwrap();
        assert_eq!(open(&k, &ctx, b.clone()).unwrap(), text);
        for other in [
            context("google", "A", 2),
            context("telegram", "B", 2),
            context("google", "B", 1),
        ] {
            assert!(open(&k, &other, b.clone()).is_err());
        }
        assert!(open(&wrapping(&[2; 32]).unwrap(), &ctx, b.clone()).is_err());
        b[12] ^= 1;
        assert!(open(&k, &ctx, b).is_err());
    }
}
