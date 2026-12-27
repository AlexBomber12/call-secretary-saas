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
}

// Immutable per process. A change requires an explicit stop and restart.
pub fn inbound() -> Option<&'static Inbound> {
    static CONFIG: std::sync::OnceLock<Option<Inbound>> = std::sync::OnceLock::new();
    if crate::sandbox() {
        return None;
    }
    CONFIG
        .get_or_init(|| {
            let bytes = match std::fs::read("/run/secrets/inbound") {
                Ok(bytes) => bytes,
                Err(e) if e.kind() == std::io::ErrorKind::NotFound => return None,
                Err(_) => panic!("unreadable route"),
            };
            let r = serde_json::from_slice::<Inbound>(&bytes)
                .unwrap_or_else(|_| panic!("invalid route"));
            assert!(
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
            Some(r)
        })
        .as_ref()
}

pub async fn relay_ready(socket: &'static str, admit: bool) -> bool {
    let Ok(client) = reqwest::Client::builder()
        .unix_socket(socket)
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .timeout(Duration::from_millis(220))
        .build()
    else {
        return false;
    };
    client
        .get(if admit {
            "http://localhost/admit"
        } else {
            "http://localhost/ready"
        })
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
        "cs_api" | "cs_checkpoint" | "cs_voice" | "control" | "site-proof"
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
