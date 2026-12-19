use super::*;
use hmac::Mac;
use rand::Rng;
const ISS: &str = "urn:family:email";

// The release and enrollment interlocks are independent of this transport.
async fn deliver(email: &str, code: &str) -> Result<()> {
    let (url, from, key) = if sandbox() {
        (
            "http://peer:8000/test-mail",
            "secretary@example.invalid".to_owned(),
            "local-test-mail".to_owned(),
        )
    } else {
        (
            "https://api.postmarkapp.com/email",
            std::env::var("MAIL_FROM")?,
            tokio::fs::read_to_string("/run/secrets/mail-token").await?,
        )
    };
    for address in [email, from.as_str()] {
        let Some((local, domain)) = address.split_once('@') else {
            bail!("mailbox")
        };
        anyhow::ensure!(
            !local.is_empty()
                && local.len() <= 64
                && local
                    .bytes()
                    .all(|c| c.is_ascii_alphanumeric() || b"._+-".contains(&c))
                && domain.contains('.')
                && domain
                    .bytes()
                    .all(|c| c.is_ascii_alphanumeric() || b".-".contains(&c))
        );
    }
    anyhow::ensure!(!key.trim().is_empty());
    let receipt=reqwest::Client::builder().no_proxy().redirect(reqwest::redirect::Policy::none()).timeout(std::time::Duration::from_secs(3)).build()?
     .post(url).header("Accept","application/json").header("X-Postmark-Server-Token",key.trim())
     .json(&json!({"From":from,"To":email,"Subject":"Call Secretary · Login","TextBody":format!("Call Secretary login code: {code}. Valid for 5 minutes. Never share this code."),"TrackOpens":false,"TrackLinks":"None","MessageStream":"outbound"}))
     .send().await?.error_for_status()?.json::<V>().await?;
    anyhow::ensure!(
        receipt["ErrorCode"] == 0 && receipt["MessageID"].as_str().is_some_and(|s| !s.is_empty())
    );
    Ok(())
}

pub async fn start(p: &PgPool, v: &V) -> Result<Response> {
    let email = field(v, "email")?.trim().to_ascii_lowercase();
    let key = token();
    let browser = hash(&key);
    let invite = v["invite"].as_str().filter(|x| !x.is_empty()).map(hash);
    let code = format!("{:06}", rand::thread_rng().gen_range(0..1_000_000));
    let verifier = digest(&format!("mail-v1:{browser}:{code}"));
    let mut t = p.begin().await?;
    let valid_address = email.strip_suffix("@example.invalid").is_some_and(|s| {
        !s.is_empty()
            && s.len() <= 64
            && s.bytes()
                .all(|c| c.is_ascii_alphanumeric() || b"._+-".contains(&c))
    });
    let inserted=valid_address && sqlx::query("insert into mail_codes(email,browser,verifier,invite,uid,access_version)
 select $1,$2,$3,case when a.id is null then $4 end,a.id,a.access_version
 from (select 1) x left join accounts a on lower(a.email)=$1
 where (a.id is not null and a.issuer=$5 and not a.disabled and not a.admin and a.ws is not null)
 or (a.id is null and exists(select from invites where token=$4 and email=$1 and expires>now() and not used))
 on conflict(email) do update set browser=$2,verifier=$3,invite=excluded.invite,uid=excluded.uid,
 access_version=excluded.access_version,attempts=5,issued=now(),expires=excluded.expires,
 sends=case when mail_codes.window_start<=now()-interval '1 hour' then 1 else mail_codes.sends+1 end,
 window_start=case when mail_codes.window_start<=now()-interval '1 hour' then now() else mail_codes.window_start end
 where mail_codes.issued<=now()-interval '1 minute' and (mail_codes.sends<5 or mail_codes.window_start<=now()-interval '1 hour')")
 .bind(&email).bind(&browser).bind(verifier).bind(invite).bind(ISS).execute(&mut *t).await?.rows_affected()==1;
    t.commit().await?;
    if inserted {
        tokio::spawn(async move {
            if deliver(&email, &code).await.is_err() {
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

pub async fn verify(p: &PgPool, v: &V, raw: &str) -> Result<Response> {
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
    let allowed = if let Some(id) = uid {
        sqlx::query("select 1 from accounts where id=$1 and issuer=$2 and not disabled and not admin and access_version=$3 and email=$4 for share")
 .bind(id).bind(ISS).bind(row.get::<i32,_>("access_version")).bind(email).fetch_optional(&mut *t).await?.is_some()
    } else {
        sqlx::query("select 1 from invites where token=$1 and email=$2 and not used and expires>clock_timestamp() and not exists(select from accounts where lower(email)=$2)").bind(&invite).bind(email).fetch_optional(&mut *t).await?.is_some()
    };
    if !allowed {
        t.commit().await?;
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
