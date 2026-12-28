use anyhow::{Result, ensure};
use base64::{Engine, engine::general_purpose::URL_SAFE_NO_PAD};
use hmac::{Hmac, Mac};
use sha2::{Digest, Sha256};
use sqlx::{PgPool, Postgres, Transaction};
use tokio::io::{AsyncRead, AsyncReadExt};
use uuid::Uuid;

pub mod costs;
pub mod language;
pub mod playback;
pub mod profiles;
pub mod providers;
pub mod runtime;
pub mod vault;
pub mod voice_profile;
pub type Tx = Transaction<'static, Postgres>;
pub fn env(k: &str) -> String {
    std::env::var(k).expect("missing configuration")
}
pub fn sandbox() -> bool {
    cfg!(feature = "sandbox")
}
pub fn guard() -> Result<()> {
    if sandbox() {
        ensure!(env("MODE") == "synthetic" && env("ORIGIN") == "https://localhost:8443");
        ensure!(env("DATABASE_URL").ends_with("@postgres/family_test"));
        ensure!(env("CONTROL_KEY").len() >= 32);
    } else {
        // Paid operation remains interlocked until externally enforceable unit bounds are known.
        anyhow::bail!("release locked: unqualified ingress and provider cost bounds")
    }
    Ok(())
}
pub async fn pool() -> Result<PgPool> {
    guard()?;
    let pool = sqlx::postgres::PgPoolOptions::new()
        .max_connections(16)
        .acquire_timeout(std::time::Duration::from_secs(2))
        .connect(&env("DATABASE_URL"))
        .await?;
    ensure!(sqlx::query_scalar::<_,bool>("select not rolsuper and not rolbypassrls and current_user in ('cs_api','cs_voice') from pg_roles where rolname=current_user").fetch_one(&pool).await?);
    Ok(pool)
}
pub async fn scope(tx: &mut Tx, w: Uuid) -> Result<()> {
    sqlx::query("select set_config('app.ws',$1,true)")
        .bind(w.to_string())
        .execute(&mut **tx)
        .await?;
    Ok(())
}
pub fn token() -> String {
    URL_SAFE_NO_PAD.encode(rand::random::<[u8; 32]>())
}
pub fn hash(s: &str) -> String {
    URL_SAFE_NO_PAD.encode(Sha256::digest(s.as_bytes()))
}
pub fn mac(s: &str) -> Hmac<Sha256> {
    let key = if sandbox() {
        env("CONTROL_KEY")
    } else {
        runtime::key(if runtime::site() {
            "site-proof"
        } else {
            "control"
        })
        .expect("control secret")
    };
    let mut h = Hmac::<Sha256>::new_from_slice(key.as_bytes()).unwrap();
    h.update(s.as_bytes());
    h
}
pub fn digest(s: &str) -> String {
    URL_SAFE_NO_PAD.encode(mac(s).finalize().into_bytes())
}
pub fn verification_digest(w: Uuid, digits: &str) -> Result<String> {
    let message = format!("{w}:{digits}");
    if sandbox() {
        return Ok(digest(&message));
    }
    ensure!(runtime::routes().iter().any(|r| r.carrier.is_some()));
    let mut tag = Hmac::<Sha256>::new_from_slice(runtime::key("verification")?.as_bytes())?;
    tag.update(message.as_bytes());
    Ok(URL_SAFE_NO_PAD.encode(tag.finalize().into_bytes()))
}
pub fn valid_route(endpoint: &str, expected: &str, did: &str, observed: Option<&str>) -> bool {
    !expected.is_empty()
        && endpoint == expected
        && did.starts_with("+390")
        && observed.is_none_or(|d| d == did)
}
pub fn reserve(prices: &[(i64, i64)]) -> Option<i64> {
    if prices.is_empty() {
        return None;
    }
    prices.iter().try_fold(0i64, |sum, &(units, rate)| {
        if units < 0 || rate <= 0 {
            return None;
        }
        sum.checked_add(units.checked_mul(rate)?.checked_add(999)? / 1000)
    })
}
pub fn frame_ok(k: u8, n: usize) -> bool {
    matches!((k, n), (0, 0) | (1, 16) | (3, 1))
        || k == 16 && (2..=3200).contains(&n) && n.is_multiple_of(2)
}
pub async fn frame(r: &mut (impl AsyncRead + Unpin)) -> Result<(u8, Vec<u8>)> {
    let k = r.read_u8().await?;
    let n = r.read_u16().await? as usize;
    ensure!(frame_ok(k, n));
    let mut b = vec![0; n];
    r.read_exact(&mut b).await?;
    Ok((k, b))
}
pub fn resample(b: &[u8], up: bool) -> Vec<u8> {
    if up {
        return b.chunks_exact(2).flat_map(|x| x.repeat(3)).collect();
    }
    b.chunks_exact(6)
        .flat_map(|x| {
            let sum: i32 = x
                .chunks_exact(2)
                .map(|p| i16::from_le_bytes([p[0], p[1]]) as i32)
                .sum();
            ((sum / 3) as i16).to_le_bytes()
        })
        .collect()
}
