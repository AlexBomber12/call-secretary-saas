//! Private registration qualification. Receiving calls requires a pinned assignment.
use anyhow::{Result, ensure};
use sqlx::{
    PgPool,
    postgres::{PgConnectOptions, PgPoolOptions, PgSslMode},
};
use std::time::Duration;

#[derive(serde::Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Inbound {
    pub assignment: uuid::Uuid,
    pub ingress: String,
    pub did: String,
    pub hold_micro_eur: i64,
    #[serde(default)]
    pub continuous: bool,
    pub carrier: Option<String>,
}

// A voice process has one gateway. Only the site API can control multiple routes.
pub fn inbound() -> Option<&'static Inbound> {
    match routes() {
        [] => None,
        [only] => Some(only),
        _ => panic!("a gateway must have exactly one route"),
    }
}

pub fn routes() -> &'static [Inbound] {
    static CONFIG: std::sync::OnceLock<Vec<Inbound>> = std::sync::OnceLock::new();
    if crate::sandbox() {
        return &[];
    }
    CONFIG.get_or_init(|| {
        let bytes = match std::fs::read("/run/secrets/inbound") {
            Ok(bytes) => bytes,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return vec![],
            Err(_) => panic!("unreadable route"),
        };
        parse_routes(&bytes, site()).expect("invalid route configuration")
    })
}

fn parse_routes(bytes: &[u8], site: bool) -> Result<Vec<Inbound>> {
    let list = bytes.iter().find(|b| !b.is_ascii_whitespace()) == Some(&b'[');
    let rows: Vec<Inbound> = if list {
        ensure!(site);
        serde_json::from_slice(bytes)?
    } else {
        vec![serde_json::from_slice(bytes)?]
    };
    ensure!(!rows.is_empty());
    let mut ids = std::collections::HashSet::new();
    let mut names = std::collections::HashSet::new();
    let mut numbers = std::collections::HashSet::new();
    for r in &rows {
        ensure!(ids.insert(r.assignment) && names.insert(&r.ingress) && numbers.insert(&r.did));
        ensure!(!list || r.carrier.is_some());
        if let Some(carrier) = &r.carrier {
            ensure!(
                r.continuous
                    && (1..=48).contains(&carrier.len())
                    && carrier.as_bytes()[0].is_ascii_lowercase()
                    && carrier
                        .bytes()
                        .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'-')
            );
        }
        ensure!(
            !r.assignment.is_nil()
                && (1..=48).contains(&r.ingress.len())
                && r.ingress.bytes().all(|c| c.is_ascii_lowercase()
                    || c.is_ascii_digit()
                    || matches!(c, b'-' | b'_'))
                && (9..=14).contains(&r.did.len())
                && r.did.starts_with("+390")
                && r.did[1..].bytes().all(|c| c.is_ascii_digit())
                && (1..=200000).contains(&r.hold_micro_eur)
        );
    }
    Ok(rows)
}

pub async fn relay_ready(socket: &'static str, admit: bool) -> bool {
    relay_for(socket, admit, None).await
}

pub async fn relay_for(
    socket: &'static str,
    admit: bool,
    profile: Option<&serde_json::Value>,
) -> bool {
    let Ok(client) = reqwest::Client::builder()
        .unix_socket(socket)
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .timeout(Duration::from_millis(220))
        .build()
    else {
        return false;
    };
    let request = client.get(if admit {
        "http://localhost/admit"
    } else {
        "http://localhost/ready"
    });
    let request = if let Some(p) = profile {
        let (Some(voice), Some(report)) = (p["live"].as_str(), p["report"].as_str()) else {
            return false;
        };
        request
            .header("X-Live-Account", voice)
            .header("X-Report-Account", report)
    } else {
        request
    };
    request
        .send()
        .await
        .is_ok_and(|r| r.status().as_u16() == 204)
}

pub fn site() -> bool {
    !crate::sandbox() && std::env::var("MODE").as_deref() == Ok("site")
}

pub fn guard() -> Result<()> {
    ensure!(
        (std::env::var("MODE").as_deref() == Ok("operator") || site())
            && std::env::vars_os().all(|(k, _)| matches!(
                k.to_str(),
                Some("PATH" | "HOME" | "HOSTNAME" | "MODE" | "ORIGIN" | "TERM" | "LANG")
            )),
        "release locked: unsupported configuration"
    );
    let origin = std::env::var("ORIGIN")?;
    let url = url::Url::parse(&origin)?;
    ensure!(
        (!site() || origin == "https://hellofor.me")
            && url.scheme() == "https"
            && url.origin().ascii_serialization() == origin
            && url.domain().is_some(),
        "invalid origin"
    );
    Ok(())
}
pub fn key(name: &str) -> Result<String> {
    ensure!(matches!(
        name,
        "cs_api" | "cs_checkpoint" | "cs_voice" | "control" | "site-proof" | "verification"
    ));
    let v = std::fs::read_to_string(format!("/run/secrets/{name}"))?;
    ensure!(
        v.len() == 64
            && v.bytes().all(|b| b.is_ascii_hexdigit())
            && v.as_bytes().iter().any(|b| *b != v.as_bytes()[0]),
        "invalid secret"
    );
    Ok(v)
}
pub async fn connect(role: &str) -> Result<PgPool> {
    guard()?;
    let (dir, db) = match role {
        "cs_checkpoint" => ("/receipt", "receipts"),
        "cs_api" | "cs_voice" => ("/primary", "family"),
        _ => anyhow::bail!("unknown role"),
    };
    let options = PgConnectOptions::new()
        .socket(dir)
        .database(db)
        .username(role)
        .password(&key(role)?)
        .ssl_mode(PgSslMode::Disable);
    let pool = PgPoolOptions::new()
        .max_connections(if role == "cs_checkpoint" { 1 } else { 10 })
        .acquire_timeout(Duration::from_secs(3))
        .connect_with(options)
        .await?;
    ensure!(sqlx::query_scalar::<_,bool>("select current_user=$1 and current_database()=$2 and inet_client_addr() is null and not (rolsuper or rolbypassrls or rolcreaterole or rolcreatedb or rolreplication) and not exists(select from pg_auth_members where member=r.oid) and not exists(select from pg_class where relowner=r.oid) from pg_roles r where rolname=current_user").bind(role).bind(db).fetch_one(&pool).await?);
    Ok(pool)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn manifest_never_implies_a_default_gateway() {
        let one = json!({"assignment":uuid::Uuid::new_v4(),"carrier":"alba","ingress":"desk",
            "did":"+390600001","hold_micro_eur":100000,"continuous":true});
        let mut two = one.clone();
        two["assignment"] = json!(uuid::Uuid::new_v4());
        two["ingress"] = json!("north");
        two["did"] = json!("+390600009");
        let body = serde_json::to_vec(&json!([one, two])).unwrap();
        assert_eq!(parse_routes(&body, true).unwrap().len(), 2);
        assert!(parse_routes(&body, false).is_err());
        assert!(parse_routes(b"[]", true).is_err());
        assert!(parse_routes(&serde_json::to_vec(&two).unwrap(), false).is_ok());
        for key in ["assignment", "ingress", "did"] {
            let mut duplicate = two.clone();
            duplicate[key] = one[key].clone();
            assert!(
                parse_routes(&serde_json::to_vec(&json!([one, duplicate])).unwrap(), true).is_err()
            );
        }
        let mut legacy = one.clone();
        legacy.as_object_mut().unwrap().remove("carrier");
        assert!(parse_routes(&serde_json::to_vec(&legacy).unwrap(), true).is_ok());
        assert!(parse_routes(&serde_json::to_vec(&json!([legacy, two])).unwrap(), true).is_err());
    }
}
