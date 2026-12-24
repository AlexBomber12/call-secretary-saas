//! Private registration qualification. No provider workers or paid admission.
use anyhow::{Result, ensure};
use sqlx::{
    PgPool,
    postgres::{PgConnectOptions, PgPoolOptions, PgSslMode},
};
use std::time::Duration;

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
        (!site() || origin == "https://calls.alexbomber.com")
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
