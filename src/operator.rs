use super::*;

// Dedicated release surface. No forwarding to sandbox handlers or provider adapters.
pub async fn run(p: PgPool) -> Result<()> {
    checkpoint::init(&p).await?;
    axum::serve(
        tokio::net::TcpListener::bind("0.0.0.0:8080").await?,
        Router::new()
            .fallback(handler)
            .layer(axum::extract::DefaultBodyLimit::max(2048))
            .with_state(p),
    )
    .await?;
    Ok(())
}

pub async fn route(
    p: PgPool,
    path: &str,
    verb: &str,
    h: &HeaderMap,
    b: Bytes,
    browser: String,
) -> Result<Response> {
    if verb == "POST" {
        ensure!(
            h.get("origin").and_then(|v| v.to_str().ok()) == Some(&env("ORIGIN"))
                && h.get("x-csrf").is_some_and(|v| v == "1"),
            "403"
        );
    }
    let mut t = p.begin().await?;
    if (verb, path) == ("POST", "operator/login") {
        let v: V = serde_json::from_slice(&b).map_err(|_| anyhow::anyhow!("422"))?;
        let actor:Uuid=sqlx::query_scalar("delete from pilot_ticket x using accounts a where x.digest=$1 and x.expires>clock_timestamp() and a.id=x.actor and a.admin and not a.disabled returning x.actor")
         .bind(hash(field(&v,"ticket")?)).fetch_optional(&mut *t).await?.ok_or(anyhow::anyhow!("403"))?;
        let key = token();
        sqlx::query(
            "insert into sessions(token,uid,expires) values ($1,$2,now()+interval '30 minutes')",
        )
        .bind(hash(&key))
        .bind(actor)
        .execute(&mut *t)
        .await?;
        sqlx::query("insert into audit(actor,action) values($1,'pilot.login')")
            .bind(actor)
            .execute(&mut *t)
            .await?;
        t.commit().await?;
        return Ok(cookie(reply(json!({})), &key));
    }
    let uid:Uuid=sqlx::query_scalar("select a.id from sessions s join accounts a on a.id=s.uid where s.token=$1 and s.expires>clock_timestamp() and a.admin and not a.disabled for update of s")
        .bind(&browser).fetch_optional(&mut *t).await?.ok_or(anyhow::anyhow!("401"))?;
    match (verb, path) {
        ("POST", "logout") => {
            sqlx::query("delete from sessions where token=$1")
                .bind(browser)
                .execute(&mut *t)
                .await?;
            t.commit().await?;
            Ok(cookie(reply(json!({})), ""))
        }
        ("GET", "admin/pilot") => {
            let mut row:V=sqlx::query_scalar("select jsonb_build_object('revision',revision,'requested',enabled,'status',case when observed is null or observed<clock_timestamp()-interval '10 seconds' then 'unknown' when applied<>revision then 'pending' else status end,'voice',coalesce(heartbeat>clock_timestamp()-interval '8 seconds',false)) from pilot_route").fetch_one(&mut *t).await?;
            row["inbound"] = json!(runtime::inbound().is_some());
            if let Some(pin) = runtime::inbound().filter(|pin| pin.continuous) {
                row["continuous"] = json!(true);
                row["assigned"] = json!(assigned(&mut t, pin.assignment).await?);
            }
            if runtime::inbound().is_some()
                && !runtime::relay_ready("/models/report.sock", true).await
            {
                row["voice"] = json!(false);
            }
            Ok(reply(row))
        }
        ("POST", "admin/pilot") => {
            let v: V = serde_json::from_slice(&b).map_err(|_| anyhow::anyhow!("422"))?;
            ensure!(v.as_object().is_some_and(|o| o.len() == 2), "422");
            let revision = v["revision"].as_i64().ok_or(anyhow::anyhow!("422"))?;
            let enable = match field(&v, "action")? {
                "start" if runtime::inbound().is_none() => true,
                "receive" if runtime::site() && runtime::inbound().is_some() => true,
                "rollback" => false,
                _ => bail!("422"),
            };
            if let Some(route) = runtime::inbound() {
                if enable {
                    if route.continuous {
                        ensure!(assigned(&mut t, route.assignment).await?, "409");
                    }
                    ensure!(
                        runtime::relay_ready("/models/report.sock", true).await,
                        "409"
                    );
                    ensure!(sqlx::query_scalar::<_,bool>("select exists(select from assignments a join lines l on l.id=a.line and a.ver=l.ver join accounts u on u.ws=a.ws where a.id=$1 and not a.pooled and a.ended is null and not u.disabled and l.state='active' and l.did=$2 and l.ingress=$3)")
                        .bind(route.assignment).bind(&route.did).bind(&route.ingress).fetch_one(&mut *t).await?, "409");
                }
                sqlx::query("update pilot_route set inbound_assignment=$1 where revision=$2")
                    .bind(enable.then_some(route.assignment))
                    .bind(revision)
                    .execute(&mut *t)
                    .await?;
            }
            let next:i64=sqlx::query_scalar("update pilot_route set revision=revision+1,enabled=$2,issued=clock_timestamp()
                where revision=$1 and enabled<>$2 and (not $2 or
                (status='off' and applied=revision and observed>clock_timestamp()-interval '10 seconds'
                 and heartbeat>clock_timestamp()-interval '8 seconds'))
                returning revision").bind(revision).bind(enable).fetch_optional(&mut *t).await?.ok_or(anyhow::anyhow!("409"))?;
            sqlx::query("insert into audit(actor,action) values($1,$2)")
                .bind(uid)
                .bind(format!("pilot.{}.{next}", field(&v, "action")?))
                .execute(&mut *t)
                .await?;
            t.commit().await?;
            Ok(reply(json!({"revision":next})))
        }
        _ => bail!("404"),
    }
}

async fn assigned(t: &mut sqlx::Transaction<'_, sqlx::Postgres>, pin: Uuid) -> Result<bool> {
    Ok(
        sqlx::query_scalar("select exists(select from incoming_ready where id=$1)")
            .bind(pin)
            .fetch_one(&mut **t)
            .await?,
    )
}
