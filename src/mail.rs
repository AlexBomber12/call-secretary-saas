use super::signin::MAIL as ISS;
use super::*;
use anyhow::{anyhow, ensure};
use hmac::Mac;
use rand::Rng;

fn default_sender() -> Result<String> {
    if sandbox() {
        Ok("secretary@example.invalid".into())
    } else {
        Ok(std::env::var("MAIL_FROM")?)
    }
}

fn valid_sender(address: &str) -> bool {
    let Some((local, domain)) = address.split_once('@') else {
        return false;
    };
    !local.is_empty()
        && local.len() <= 64
        && !local.starts_with('.')
        && !local.ends_with('.')
        && !local.contains("..")
        && local
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || b"._+-".contains(&c))
        && domain.len() <= 253
        && domain.contains('.')
        && domain.split('.').all(|label| {
            !label.is_empty()
                && label.len() <= 63
                && !label.starts_with('-')
                && !label.ends_with('-')
                && label
                    .bytes()
                    .all(|c| c.is_ascii_alphanumeric() || c == b'-')
        })
        && (!sandbox() || domain == "example.invalid")
}

pub async fn configured(p: &PgPool) -> Result<bool> {
    Ok(sqlx::query_scalar("select exists(select from provider_profiles where target='smtp' and settings->>'provider'='proton')")
        .fetch_one(p).await?)
}

async fn current(t: &mut Tx) -> Result<V> {
    let row:Option<V>=sqlx::query_scalar("select settings || jsonb_build_object('version',version) from provider_profiles where target='smtp' order by version desc limit 1")
 .fetch_optional(&mut **t).await?;
    match row {
        Some(v) => Ok(v),
        None if runtime::site() => {
            Ok(json!({"provider":"proton","sender":"","version":0,"slot":"A"}))
        }
        None => {
            Ok(json!({"provider":"postmark","sender":default_sender()?,"version":0,"slot":"A"}))
        }
    }
}

pub async fn status(t: &mut Tx) -> Result<V> {
    let mut v = current(t).await?;
    let stats:V=sqlx::query_scalar("select jsonb_build_object('accepted',count(*) filter(where outcome='accepted'),'rejected',count(*) filter(where outcome='rejected'),'blocked',count(*) filter(where outcome='blocked'),'unknown',count(*) filter(where outcome='unknown')) from mail_attempts")
 .fetch_one(&mut **t).await?;
    v.as_object_mut()
        .unwrap()
        .extend(stats.as_object().unwrap().clone());
    Ok(v)
}

pub async fn configure(t: &mut Tx, uid: Uuid, mut v: V, apply: bool) -> Result<V> {
    let supplied = if apply {
        Some(
            v.as_object_mut()
                .and_then(|o| o.remove("proof"))
                .ok_or(anyhow!("422"))?,
        )
    } else {
        None
    };
    ensure!(v.as_object().is_some_and(|o| o.len() == 4), "422");
    let sender = field(&v, "sender")?;
    let slot = field(&v, "slot")?;
    let provider = field(&v, "provider")?;
    let version = v["version"].as_i64().ok_or(anyhow!("422"))?;
    ensure!(
        valid_sender(sender)
            && matches!(slot, "A" | "B")
            && (provider == "proton"
                || (sandbox()
                    && provider == "postmark"
                    && sender == default_sender()?
                    && slot == "A")),
        "422"
    );
    let generation = if provider == "proton" {
        vault::lock(t, "smtp", slot).await?
    } else {
        0
    };
    ensure!(current(t).await?["version"] == version, "409");
    let proof = digest(&json!(["mail-v1", uid, v, generation]).to_string());
    if let Some(value) = supplied {
        ensure!(value == proof, "409");
    }
    if provider == "proton" {
        let token = vault::smtp(t, slot, generation).await?;
        ensure!(
            matches!(
                tokio::time::timeout(
                    std::time::Duration::from_secs(6),
                    smtp::submit(sender, &token, None)
                )
                .await,
                Ok(Ok("checked"))
            ),
            "409"
        );
    }
    if apply {
        ensure!(sqlx::query("insert into provider_profiles(target,version,settings) values('smtp',$1,$2) on conflict do nothing")
    .bind(version+1).bind(&v).execute(&mut **t).await?.rows_affected()==1,"409");
    }
    Ok(json!({"proof":proof}))
}

enum Transport {
    Postmark,
    Proton(String),
    Blocked,
}
struct Dispatch {
    id: Uuid,
    sender: String,
    key: Transport,
}
async fn prepare(t: &mut Tx, expected: Option<i64>) -> Result<Dispatch> {
    let v = current(t).await?;
    let version = v["version"].as_i64().ok_or(anyhow!("409"))?;
    ensure!(expected.is_none_or(|n| n == version), "409");
    let provider = field(&v, "provider")?;
    let sender = field(&v, "sender")?.to_owned();
    ensure!(valid_sender(&sender), "409");
    let key = match provider {
        "proton" => {
            let slot = field(&v, "slot")?;
            let credential = async {
                let generation = vault::lock(t, "smtp", slot).await?;
                vault::smtp(t, slot, generation).await
            }
            .await;
            ensure!(current(t).await?["version"] == version, "409");
            credential
                .map(Transport::Proton)
                .unwrap_or(Transport::Blocked)
        }
        "postmark" => Transport::Postmark,
        _ => bail!("409"),
    };
    let id = sqlx::query_scalar(
        "insert into mail_attempts(provider,version,purpose) values($1,$2,$3) returning id",
    )
    .bind(provider)
    .bind(version)
    .bind(if expected.is_some() { "test" } else { "login" })
    .fetch_one(&mut **t)
    .await?;
    Ok(Dispatch { id, sender, key })
}

async fn postmark(sender: &str, to: &str, subject: &str, body: &str) -> Result<&'static str> {
    let (url, key) = if sandbox() {
        ("http://peer:8000/test-mail", "local-test-mail".to_owned())
    } else {
        (
            "https://api.postmarkapp.com/email",
            tokio::fs::read_to_string("/run/secrets/mail-token").await?,
        )
    };
    ensure!(!key.trim().is_empty());
    let response=reqwest::Client::builder().no_proxy().redirect(reqwest::redirect::Policy::none()).timeout(std::time::Duration::from_secs(3)).build()?
 .post(url).header("Accept","application/json").header("X-Postmark-Server-Token",key.trim())
 .json(&json!({"From":sender,"To":to,"Subject":subject,"TextBody":body,"TrackOpens":false,"TrackLinks":"None","MessageStream":"outbound"}))
 .send().await?;
    if response.status().is_client_error() {
        return Ok("rejected");
    }
    ensure!(response.status().is_success());
    let receipt = response.json::<V>().await?;
    ensure!(
        receipt["ErrorCode"] == 0 && receipt["MessageID"].as_str().is_some_and(|s| !s.is_empty())
    );
    Ok("accepted")
}

async fn deliver(
    p: &PgPool,
    d: Dispatch,
    to: &str,
    subject: &str,
    body: &str,
) -> Result<&'static str> {
    let send = async {
        ensure!(valid_sender(to));
        match &d.key {
            Transport::Blocked => Ok("blocked"),
            Transport::Proton(token) => {
                smtp::submit(&d.sender, token, Some((to, subject, body))).await
            }
            Transport::Postmark => postmark(&d.sender, to, subject, body).await,
        }
    };
    let result = tokio::time::timeout(std::time::Duration::from_secs(6), send)
        .await
        .ok()
        .and_then(Result::ok)
        .unwrap_or("unknown");
    sqlx::query("update mail_attempts set outcome=$2 where id=$1 and outcome='unknown'")
        .bind(d.id)
        .bind(result)
        .execute(p)
        .await?;
    Ok(result)
}

pub async fn test(p: &PgPool, mut t: Tx, v: &V) -> Result<Response> {
    ensure!(v.as_object().is_some_and(|o| o.len() == 1), "422");
    let d = prepare(&mut t, Some(v["version"].as_i64().ok_or(anyhow!("422"))?)).await?;
    t.commit().await?;
    let to = d.sender.clone();
    let outcome = deliver(
        p,
        d,
        &to,
        "Call Secretary test",
        "Mail submission test. No action required.",
    )
    .await?;
    Ok(reply(json!({"outcome":outcome})))
}
pub async fn start(p: &PgPool, v: &V, session: &str) -> Result<Response> {
    let email = field(v, "email")?.trim().to_ascii_lowercase();
    let key = token();
    let browser = hash(&key);
    let invite = v["invite"].as_str().filter(|x| !x.is_empty()).map(hash);
    let code = format!("{:06}", rand::thread_rng().gen_range(0..1_000_000));
    let verifier = digest(&format!("mail-v1:{browser}:{code}"));
    let mut t = p.begin().await?;
    let link = v["link"] == true;
    if link {
        let (_, address) = signin::candidate(&mut t, session, ISS).await?;
        ensure!(address == email, "403");
    }
    let valid_address = valid_sender(&email);
    let inserted=valid_address && sqlx::query("insert into mail_codes(email,browser,verifier,invite,uid,access_version,link_session)
 select $1,$2,$3,case when a.id is null then $4 end,a.id,a.access_version,$6
 from (select 1) x left join accounts a on lower(a.email)=$1
 where (a.id is not null and not a.disabled and a.ws is not null and ($6::text is not null or exists(select from login_identities where uid=a.id and issuer=$5)))
 or (a.id is null and exists(select from invites where token=$4 and email=$1 and expires>now() and not used))
 on conflict(email) do update set browser=$2,verifier=$3,invite=excluded.invite,uid=excluded.uid,
 link_session=excluded.link_session,access_version=excluded.access_version,attempts=5,issued=now(),expires=excluded.expires,
 sends=case when mail_codes.window_start<=now()-interval '1 hour' then 1 else mail_codes.sends+1 end,
 window_start=case when mail_codes.window_start<=now()-interval '1 hour' then now() else mail_codes.window_start end
 where mail_codes.issued<=now()-interval '1 minute' and (mail_codes.sends<5 or mail_codes.window_start<=now()-interval '1 hour')")
 .bind(&email).bind(&browser).bind(verifier).bind(invite).bind(ISS).bind(link.then_some(session)).execute(&mut *t).await?.rows_affected()==1;
    t.commit().await?;
    if inserted {
        let p = p.clone();
        tokio::spawn(async move {
            let dispatch = async {
                let mut tx = p.begin().await?;
                let d = prepare(&mut tx, None).await?;
                tx.commit().await?;
                let body = format!(
                    "Call Secretary login code: {code}. Valid for 5 minutes. Never share this code."
                );
                deliver(&p, d, &email, "Call Secretary login", &body).await
            };
            if !matches!(dispatch.await, Ok("accepted")) {
                eprintln!("mail_unconfirmed");
            }
        });
    }
    let mut r = reply(json!({"ok":true}));
    r.headers_mut().insert(
        "set-cookie",
        format!("__Host-mail={key}; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=300")
            .parse()?,
    );
    Ok(r)
}

pub async fn verify(p: &PgPool, v: &V, raw: &str, session: &str) -> Result<Response> {
    let browser = hash(raw);
    let code = field(v, "code")?;
    let mut t = p.begin().await?;
    let row=sqlx::query("update mail_codes set attempts=attempts-1 where browser=$1 and attempts>0 and expires>clock_timestamp() returning *").bind(&browser).fetch_optional(&mut *t).await?.ok_or(anyhow::anyhow!("403"))?;
    let tag = base64::Engine::decode(
        &base64::engine::general_purpose::URL_SAFE_NO_PAD,
        row.get::<&str, _>("verifier"),
    )?;
    if mac(&format!("mail-v1:{browser}:{code}"))
        .verify_slice(&tag)
        .is_err()
    {
        t.commit().await?;
        bail!("403")
    }
    sqlx::query("update mail_codes set attempts=0,verifier='' where browser=$1")
        .bind(&browser)
        .execute(&mut *t)
        .await?;
    let email = row.get::<&str, _>("email");
    let uid = row.get::<Option<Uuid>, _>("uid");
    let invite = row.get::<Option<String>, _>("invite");
    if let Some(bound) = row.get::<Option<String>, _>("link_session") {
        ensure!(bound == session, "403");
        ensure!(
            Some(signin::bind(&mut t, session, ISS, &hash(email), email).await?) == uid,
            "403"
        );
    }
    let allowed = if let Some(id) = uid {
        sqlx::query("select 1 from accounts a where a.id=$1 and exists(select from login_identities where uid=a.id and issuer=$2) and not disabled and access_version=$3 and email=$4 for share")
 .bind(id).bind(ISS).bind(row.get::<i32,_>("access_version")).bind(email).fetch_optional(&mut *t).await?.is_some()
    } else {
        sqlx::query("select 1 from invites where token=$1 and email=$2 and not used and expires>clock_timestamp() and not exists(select from accounts where lower(email)=$2)").bind(&invite).bind(email).fetch_optional(&mut *t).await?.is_some()
    };
    if !allowed {
        if row.get::<Option<String>, _>("link_session").is_none() {
            t.commit().await?;
        }
        bail!("403")
    }
    let k = token();
    sqlx::query("insert into sessions(token,uid,issuer,sub,email,invite,expires) values($1,$2,$3,$4,$5,$6,now()+make_interval(mins=>$7))")
 .bind(hash(&k)).bind(uid).bind(ISS).bind(hash(email)).bind(email).bind(invite).bind(if uid.is_some(){720}else{10}).execute(&mut *t).await?;
    t.commit().await?;
    let mut r = cookie(reply(json!({"ok":true})), &k);
    r.headers_mut().append(
        "set-cookie",
        "__Host-mail=; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=0".parse()?,
    );
    Ok(r)
}
