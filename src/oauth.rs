//! Single pinned public MCP client, no arbitrary registration or URL fetch.
use super::*;
use anyhow::{anyhow, ensure};
const RPC: &str = "/api/v1/mcp/rpc";
fn client_origin() -> String {
    if sandbox() {
        env("ORIGIN")
    } else {
        "https://chatgpt.com".into()
    }
}
fn client() -> String {
    format!("{}/oauth/client.json", client_origin())
}
fn callback() -> String {
    format!("{}/connector_platform_oauth_redirect", client_origin())
}
fn resource() -> String {
    format!("{}{RPC}", env("ORIGIN"))
}
pub fn metadata(path: &str) -> Result<Response> {
    let origin = env("ORIGIN");
    let api = format!("{origin}/api/v1/oauth");
    match path {
        "/.well-known/oauth-authorization-server" => Ok(reply(
            json!({"issuer":origin,"authorization_endpoint":format!("{api}/authorize"),"token_endpoint":format!("{api}/token"),"authorization_response_iss_parameter_supported":true,"client_id_metadata_document_supported":true,"response_types_supported":["code"],"grant_types_supported":["authorization_code","refresh_token"],"code_challenge_methods_supported":["S256"],"token_endpoint_auth_methods_supported":["none"],"scopes_supported":["secretary"]}),
        )),
        "/.well-known/oauth-protected-resource"
        | "/.well-known/oauth-protected-resource/api/v1/mcp/rpc" => Ok(reply(
            json!({"resource":resource(),"authorization_servers":[origin],"scopes_supported":["secretary"],"bearer_methods_supported":["header"]}),
        )),
        "/oauth/client.json" if sandbox() => Ok(reply(
            json!({"client_id":client(),"redirect_uris":[callback()],"token_endpoint_auth_method":"none","client_name":"Local ChatGPT fixture"}),
        )),
        _ => bail!("404"),
    }
}
pub fn params(raw: &[u8]) -> Result<HashMap<String, String>> {
    ensure!(raw.len() <= 4096, "400");
    let mut map = HashMap::new();
    for (k, v) in url::form_urlencoded::parse(raw) {
        ensure!(map.insert(k.into_owned(), v.into_owned()).is_none(), "400");
    }
    ensure!(
        map.get("client_id") == Some(&client()) && map.get("resource") == Some(&resource()),
        "400"
    );
    if map.get("scope").is_some_and(|s| s != "secretary") {
        bail!("400")
    }
    Ok(map)
}
fn get<'a>(q: &'a HashMap<String, String>, k: &str) -> Result<&'a str> {
    q.get(k)
        .map(String::as_str)
        .filter(|s| !s.is_empty() && s.len() <= 512)
        .ok_or(anyhow!("400"))
}
pub async fn authorize(p: &PgPool, raw: &[u8]) -> Result<Response> {
    let q = params(raw)?;
    ensure!(
        get(&q, "response_type")? == "code"
            && get(&q, "redirect_uri")? == callback()
            && get(&q, "code_challenge_method")? == "S256"
            && get(&q, "scope")? == "secretary",
        "400"
    );
    let challenge = get(&q, "code_challenge")?;
    ensure!(
        challenge.len() == 43
            && challenge
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || b"-_".contains(&c)),
        "400"
    );
    let ticket = token();
    sqlx::query("insert into oauth_pending(ticket,challenge,state) values($1,$2,$3)")
        .bind(hash(&ticket))
        .bind(challenge)
        .bind(get(&q, "state")?)
        .execute(p)
        .await?;
    let mut r = Redirect::to("/").into_response();
    r.headers_mut().insert(
        "set-cookie",
        format!("__Host-connect={ticket}; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=600")
            .parse()?,
    );
    Ok(r)
}
pub fn history(v: &V) -> Result<bool> {
    match v.get("history") {
        None => Ok(false),
        Some(value) => value.as_bool().ok_or(anyhow!("422")),
    }
}

pub async fn consent(
    t: &mut Tx,
    w: Uuid,
    browser: &str,
    request: &str,
    decision: Option<&V>,
) -> Result<V> {
    let ticket = hash(request);
    let binding = digest(&format!("consent:{ticket}:{browser}"));
    let Some(v) = decision else {
        let pending: bool = sqlx::query_scalar(
            "select exists(select from oauth_pending where ticket=$1 and expires>now())",
        )
        .bind(ticket)
        .fetch_one(&mut **t)
        .await?;
        return Ok(json!({"pending":pending,"client":client(),"ticket":binding}));
    };
    ensure!(v["ticket"] == binding, "403");
    let allow = v["allow"].as_bool().ok_or(anyhow!("422"))?;
    let history = allow && history(v)?;
    let r=sqlx::query("delete from oauth_pending where ticket=$1 and expires>clock_timestamp() returning state,challenge").bind(ticket).fetch_optional(&mut **t).await?.ok_or(anyhow!("403"))?;
    let mut url = url::Url::parse(&callback())?;
    url.query_pairs_mut()
        .append_pair("state", r.get("state"))
        .append_pair("iss", &env("ORIGIN"));
    if allow {
        sqlx::query("select pg_advisory_xact_lock(hashtextextended($1::uuid::text,1))")
            .bind(w)
            .execute(&mut **t)
            .await?;
        ensure!(
            sqlx::query_scalar::<_, bool>(
                "select exists(select from assignments where ws=$1 and ended is null and not pooled) or exists(select from optional_coverage where ws=$1)"
            )
            .bind(w)
            .fetch_one(&mut **t)
            .await?,
            "403"
        );
        if sqlx::query("delete from ai_grants where ws=$1")
            .bind(w)
            .execute(&mut **t)
            .await?
            .rows_affected()
            > 0
        {
            privacy::record("ai_revoke", w).await?;
        }
        let code = token();
        let generation:Uuid=sqlx::query_scalar("insert into ai_grants(ws,digest,expires,access_until,history) values($1,$2,now()+interval '90 seconds',now(),$3) returning generation").bind(w).bind(hash(&token())).bind(history).fetch_one(&mut **t).await?;
        sqlx::query(
            "insert into oauth_secrets values($1,$2,$3,'code',$4,now()+interval '90 seconds')",
        )
        .bind(hash(&code))
        .bind(w)
        .bind(generation)
        .bind(r.get::<&str, _>("challenge"))
        .execute(&mut **t)
        .await?;
        url.query_pairs_mut().append_pair("code", &code);
    } else {
        url.query_pairs_mut().append_pair("error", "access_denied");
    }
    Ok(json!({"url":url.as_str()}))
}
pub async fn exchange_code(p: &PgPool, raw: &[u8]) -> Result<Response> {
    let q = params(raw)?;
    let initial = match get(&q, "grant_type")? {
        "authorization_code" => true,
        "refresh_token" => false,
        _ => bail!("400"),
    };
    let secret = hash(get(&q, if initial { "code" } else { "refresh_token" })?);
    let mut t = p.begin().await?;
    let row=sqlx::query("select s.*,g.ws as owner from oauth_secrets s join ai_grants g using(ws,generation) join accounts a using(ws)
 where s.digest=$1 and s.expires>clock_timestamp() and g.expires>clock_timestamp() and not a.disabled for update of g,s")
 .bind(&secret).fetch_optional(&mut *t).await?.ok_or(anyhow!("400"))?;
    let w = row.get::<Uuid, _>("owner");
    let kind = row.get::<&str, _>("kind");
    if initial {
        let verifier = get(&q, "code_verifier")?;
        ensure!(
            kind == "code"
                && get(&q, "redirect_uri")? == callback()
                && (43..=128).contains(&verifier.len())
                && verifier
                    .bytes()
                    .all(|c| c.is_ascii_alphanumeric() || b"-._~".contains(&c))
                && hash(verifier) == row.get::<&str, _>("challenge"),
            "400"
        );
        sqlx::query("delete from oauth_secrets where digest=$1")
            .bind(secret)
            .execute(&mut *t)
            .await?;
    } else {
        if kind == "spent" {
            sqlx::query("delete from ai_grants where ws=$1")
                .bind(w)
                .execute(&mut *t)
                .await?;
            privacy::restrict(p, t, "ai_revoke", w).await?;
            bail!("400")
        }
        ensure!(kind == "refresh", "400");
        sqlx::query("update oauth_secrets set kind='spent' where digest=$1")
            .bind(secret)
            .execute(&mut *t)
            .await?;
    }
    let (access, refresh) = (token(), token());
    let ttl:i32=sqlx::query_scalar("update ai_grants set digest=$1,access_until=now()+interval '15 minutes',expires=case when $3 then now()+interval '24 hours' else expires end where ws=$2 returning least(900,floor(extract(epoch from (expires-now())))::int)").bind(hash(&access)).bind(w).bind(initial).fetch_one(&mut *t).await?;
    ensure!(ttl > 0, "400");
    sqlx::query("insert into oauth_secrets select $1,ws,generation,'refresh',null,expires from ai_grants where ws=$2").bind(hash(&refresh)).bind(w).execute(&mut *t).await?;
    t.commit().await?;
    Ok(reply(
        json!({"access_token":access,"refresh_token":refresh,"expires_in":ttl,"token_type":"Bearer","scope":"secretary"}),
    ))
}
