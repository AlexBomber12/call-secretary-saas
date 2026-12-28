use super::*;
use anyhow::anyhow;
use serde_json::{Value as V, json};
use sqlx::Row;

const RATES: [&str; 6] = [
    "input",
    "output",
    "context",
    "transcription",
    "summary",
    "fixed",
];

fn rate(v: &V) -> Result<i64> {
    let mut components = [(0, 0); 6];
    for (i, units) in [24000, 24000, 12000, 8000, 4000, 1000]
        .into_iter()
        .enumerate()
    {
        let price = v[RATES[i]]
            .as_i64()
            .filter(|n| (1..=1_000_000_000).contains(n))
            .ok_or(anyhow!("422"))?;
        components[i] = (units, price);
    }
    reserve(&components)
        .filter(|n| *n <= 200000)
        .ok_or(anyhow!("422"))
}
pub async fn reservation(t: &mut Tx) -> Result<(i64, String)> {
    ensure!(sandbox() || crate::runtime::inbound().is_some());
    ensure!(!sqlx::query_scalar::<_,bool>("select coalesce((select (settings->>'paused')::boolean from voice_profiles where target='realtime' order by version desc limit 1),false)").fetch_one(&mut **t).await?);
    if let Some(pin) = crate::runtime::inbound() {
        if pin.carrier.is_some() {
            let (rev, profile): (i64, Option<V>) = sqlx::query_as(
                "select revision,profile from carrier_routes where pin=$1 and enabled",
            )
            .bind(pin.assignment)
            .fetch_one(&mut **t)
            .await?;
            if let Some(p) = profile {
                return Ok((
                    incoming_hold(&p)?,
                    format!("incoming-{}-{rev}", pin.assignment),
                ));
            }
        }
        return Ok((pin.hold_micro_eur, "inbound-reserve-v1".to_string()));
    }
    let current:Option<(i64,V)>=sqlx::query_as("select version,settings from voice_profiles where target='tariff' order by version desc limit 1").fetch_optional(&mut **t).await?;
    let (version, v) = current.unwrap_or_else(|| {
        (
            0,
            json!({"input":3,"output":8,"context":2,"transcription":4,"summary":5,"fixed":1}),
        )
    });
    Ok((rate(&v)?, format!("synthetic-v{}", version + 1)))
}

fn text<'a>(v: &'a V, k: &str) -> Result<&'a str> {
    v[k].as_str().ok_or(anyhow!("422"))
}
fn label(s: &str) -> bool {
    (1..=63).contains(&s.len())
        && !s.starts_with('-')
        && !s.ends_with('-')
        && s.bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
}
fn render(v: &V, id: Uuid) -> Result<String> {
    let host = text(v, "host")?;
    let transport = text(v, "transport")?;
    let account = text(v, "account")?;
    let port = v["port"]
        .as_u64()
        .filter(|p| (1..=65535).contains(p))
        .ok_or(anyhow!("422"))?;
    ensure!(
        host.len() <= 253
            && host.contains('.')
            && host.split('.').all(label)
            && host.ends_with(|c: char| c.is_ascii_lowercase())
            && label(account)
            && matches!(transport, "tls" | "udp" | "tcp"),
        "422"
    );
    Ok(format!(
        "[line-{id}]\ntype=registration\ntransport=transport-{transport}\noutbound_auth=auth-{id}-{}\nserver_uri=sip:{host}:{port}\nclient_uri=sip:{account}@{host}:{port}\n",
        text(v, "slot")?
    ))
}

pub async fn plan(t: &mut Tx, uid: Uuid, mut v: V, apply: bool) -> Result<V> {
    let proof = if apply {
        Some(
            v.as_object_mut()
                .and_then(|o| o.remove("proof"))
                .ok_or(anyhow!("422"))?,
        )
    } else {
        None
    };
    let target = text(&v, "target")?;
    let version = v["version"]
        .as_i64()
        .filter(|n| (0..i64::MAX - 1).contains(n))
        .ok_or(anyhow!("422"))?;
    let count = v.as_object().ok_or(anyhow!("422"))?.len();
    let mut registration = String::new();
    let mut hold = 0;
    let mut binding = V::Null;
    if target == "tariff" {
        ensure!(count == 8, "422");
        hold = rate(&v)?;
    } else {
        ensure!(matches!(text(&v, "slot")?, "A" | "B"), "422");
        if let Some(line) = target.strip_prefix("sip-") {
            let id = line.parse::<Uuid>().map_err(|_| anyhow!("422"))?;
            ensure!(id.to_string() == line && count == 7, "422");
            registration = render(&v, id)?;
            let row=sqlx::query("select ver,state,ingress from lines where id=$1 and state in ('available','suspended') for share").bind(id).fetch_optional(&mut **t).await?.ok_or(anyhow!("409"))?;
            binding = json!([
                row.get::<i32, _>("ver"),
                row.get::<String, _>("state"),
                row.get::<String, _>("ingress")
            ]);
        } else {
            ensure!(
                (count == 3 || (count == 4 && target != "google" && v["paused"].is_boolean()))
                    && matches!(target, "google" | "telegram" | "responses" | "realtime"),
                "422"
            );
            binding = json!(vault::lock(t, target, text(&v, "slot")?).await?);
        }
    }
    let current: i64 = sqlx::query_scalar(
        "select coalesce(max(version),0) from provider_profiles where target=$1",
    )
    .bind(target)
    .fetch_one(&mut **t)
    .await?;
    ensure!(version == current, "409");
    let expected = digest(&json!(["profile-v1", uid, v, binding]).to_string());
    if let Some(proof) = proof {
        ensure!(proof == expected, "409");
        let next = version + 1;
        let n =
            sqlx::query("insert into provider_profiles values($1,$2,$3) on conflict do nothing")
                .bind(target)
                .bind(next)
                .bind(&v)
                .execute(&mut **t)
                .await?;
        ensure!(n.rows_affected() == 1, "409");
        sqlx::query("insert into audit(actor,action) values($1,$2)")
            .bind(uid)
            .bind(format!("profile/{target}/v{next}"))
            .execute(&mut **t)
            .await?;
    }
    Ok(json!({"proof":expected,"hold":hold,"registration":registration,"version":version+1}))
}

// Internal estimate only. A 245 s media envelope spans up to five started minutes.
pub fn incoming_hold(p: &V) -> Result<i64> {
    let mut total = 0;
    for (field, units) in [
        ("connect", 1),
        ("minute", 5),
        ("second", 245),
        ("summary", 1),
    ] {
        let price = p[field]
            .as_i64()
            .filter(|n| (0..=200000).contains(n))
            .ok_or(anyhow!("422"))?;
        total += units * price;
    }
    ensure!((1..=200000).contains(&total), "422");
    Ok(total)
}
