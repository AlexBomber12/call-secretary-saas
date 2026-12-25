use super::*;

pub const MAIL: &str = "urn:family:email";

pub async fn available(p: &PgPool) -> Result<V> {
    let ready: (bool,bool) = sqlx::query_as("select
        exists(select from vault_slots where target='smtp' and state='ready' and slot=coalesce((select settings->>'slot' from provider_profiles where target='smtp' order by version desc limit 1),'A')),
        exists(select from vault_slots where target='google' and state='ready' and slot=coalesce((select settings->>'slot' from provider_profiles where target='google' order by version desc limit 1),'A'))")
        .fetch_one(p).await?;
    Ok(
        json!({"email":ready.0 && mail::configured(p).await?, "google":ready.1 && google_configured()}),
    )
}

pub async fn methods(t: &mut Tx, uid: Uuid) -> Result<V> {
    Ok(sqlx::query_scalar(
        "select jsonb_build_object('address',a.email,
        'email',exists(select from login_identities where uid=a.id and issuer=$2),
        'google',exists(select from login_identities where uid=a.id and issuer=$3))
        from accounts a where a.id=$1 and not disabled",
    )
    .bind(uid)
    .bind(MAIL)
    .bind(issuer())
    .fetch_one(&mut **t)
    .await?)
}

pub async fn candidate(t: &mut Tx, session: &str, provider: &str) -> Result<(Uuid, String)> {
    sqlx::query_as(
        "select a.id,a.email from sessions s join accounts a on a.id=s.uid
        where s.token=$1 and s.expires>clock_timestamp() and not a.disabled and a.ws is not null
        and not exists(select from login_identities where uid=a.id and issuer=$2)
        for update of s for share of a",
    )
    .bind(session)
    .bind(provider)
    .fetch_optional(&mut **t)
    .await?
    .ok_or(anyhow::anyhow!("403"))
}

pub async fn bind(
    t: &mut Tx,
    session: &str,
    provider: &str,
    sub: &str,
    email: &str,
) -> Result<Uuid> {
    let (uid, address) = candidate(t, session, provider).await?;
    ensure!(address == email, "403");
    ensure!(
        sqlx::query("insert into login_identities values($1,$2,$3) on conflict do nothing")
            .bind(provider)
            .bind(sub)
            .bind(uid)
            .execute(&mut **t)
            .await?
            .rows_affected()
            == 1,
        "403"
    );
    sqlx::query("delete from sessions where token=$1")
        .bind(session)
        .execute(&mut **t)
        .await?;
    sqlx::query("insert into audit(actor,action) values($1,$2)")
        .bind(uid)
        .bind(if provider == MAIL {
            "login.link_email"
        } else {
            "login.link_google"
        })
        .execute(&mut **t)
        .await?;
    Ok(uid)
}
