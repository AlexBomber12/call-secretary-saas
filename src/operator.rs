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
            let routes = runtime::routes();
            let ready =
                routes.is_empty() || runtime::relay_ready("/models/report.sock", true).await;
            if routes.iter().any(|r| r.carrier.is_some()) {
                let mut rows = Vec::new();
                for route in routes {
                    rows.push(status(&mut t, Some(route), ready).await?);
                }
                return Ok(reply(json!({"routes":rows})));
            }
            Ok(reply(status(&mut t, runtime::inbound(), ready).await?))
        }
        ("POST", "admin/pilot") => {
            let v: V = serde_json::from_slice(&b).map_err(|_| anyhow::anyhow!("422"))?;
            let routes = runtime::routes();
            let named = routes.iter().any(|r| r.carrier.is_some());
            ensure!(
                v.as_object()
                    .is_some_and(|o| o.len() == if named { 3 } else { 2 }),
                "422"
            );
            let route = if named {
                let id = uuid(field(&v, "assignment")?)?;
                Some(
                    routes
                        .iter()
                        .find(|r| r.assignment == id)
                        .ok_or(anyhow::anyhow!("409"))?,
                )
            } else {
                runtime::inbound()
            };
            let (table, mut scope) = source(route);
            let revision = v["revision"].as_i64().ok_or(anyhow::anyhow!("422"))?;
            let enable = match field(&v, "action")? {
                "start" if route.is_none() => true,
                "receive" if runtime::site() && route.is_some() => true,
                "rollback" => false,
                _ => bail!("422"),
            };
            if let Some(route) = route {
                if !enable && named {
                    // A stale carrier label must not strand an enabled registration.
                    scope = format!("pin='{}'::uuid", route.assignment);
                }
                if enable {
                    let recipient = recipient(&mut t, route)
                        .await?
                        .ok_or(anyhow::anyhow!("409"))?;
                    if route.continuous {
                        ensure!(assigned(&mut t, recipient, named).await?, "409");
                    }
                    let profile: Option<V> = if named {
                        sqlx::query_scalar("select profile from carrier_routes where pin=$1")
                            .bind(route.assignment)
                            .fetch_one(&mut *t)
                            .await?
                    } else {
                        None
                    };
                    ensure!(
                        runtime::relay_for("/models/report.sock", true, profile.as_ref()).await,
                        "409"
                    );
                    ensure!(sqlx::query_scalar::<_,bool>("select exists(select from assignments a join lines l on l.id=a.line and a.ver=l.ver join accounts u on u.ws=a.ws where a.id=$1 and not a.pooled and a.ended is null and not u.disabled and (l.state='active' or ($4 and l.state='pending')) and l.did=$2 and l.ingress=$3)")
                        .bind(recipient).bind(&route.did).bind(&route.ingress).bind(named).fetch_one(&mut *t).await?, "409");
                }
                sqlx::query(&format!(
                    "update {table} set inbound_assignment=$1 where revision=$2 and {scope}"
                ))
                .bind(enable.then_some(route.assignment))
                .bind(revision)
                .execute(&mut *t)
                .await?;
            }
            let next:i64=sqlx::query_scalar(&format!("update {table} set revision=revision+1,enabled=$2,issued=clock_timestamp()
                where {scope} and revision=$1 and enabled<>$2 and (not $2 or
                (status='off' and applied=revision and observed>clock_timestamp()-interval '10 seconds'
                 and heartbeat>clock_timestamp()-interval '8 seconds'))
                returning revision")).bind(revision).bind(enable).fetch_optional(&mut *t).await?.ok_or(anyhow::anyhow!("409"))?;
            if let Some(pin) = route.filter(|_| named && enable) {
                sqlx::query("insert into carrier_history(pin,version,profile,recipient,operation,actor) select pin,revision,profile,recipient,'receive',$2 from carrier_routes where pin=$1")
                .bind(pin.assignment).bind(uid).execute(&mut *t).await?;
            }
            sqlx::query("insert into audit(actor,action) values($1,$2)")
                .bind(uid)
                .bind(format!(
                    "pilot.{}.{next}{}",
                    field(&v, "action")?,
                    route
                        .filter(|_| named)
                        .map(|p| format!(".{}", p.assignment))
                        .unwrap_or_default()
                ))
                .execute(&mut *t)
                .await?;
            t.commit().await?;
            Ok(reply(json!({"revision":next})))
        }
        _ => bail!("404"),
    }
}

async fn recipient(
    t: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    route: &runtime::Inbound,
) -> Result<Option<Uuid>> {
    if route.carrier.is_none() {
        return Ok(Some(route.assignment));
    }
    Ok(sqlx::query_scalar("select a.id from carrier_routes c join assignments a on a.id=c.recipient join assignments orig on orig.id=c.pin and orig.line=a.line where c.pin=$1 and c.carrier=$2 and a.ended is null")
    .bind(route.assignment).bind(&route.carrier).fetch_optional(&mut **t).await?)
}

async fn assigned(
    t: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    pin: Uuid,
    named: bool,
) -> Result<bool> {
    Ok(sqlx::query_scalar(if named {
        "select exists(select from named_ready where id=$1)"
    } else {
        "select exists(select from incoming_ready where id=$1)"
    })
    .bind(pin)
    .fetch_one(&mut **t)
    .await?)
}

// Only validated local labels and typed UUIDs enter this fragment. Never use request strings.
fn source(route: Option<&runtime::Inbound>) -> (&'static str, String) {
    if let Some(r) = route
        && let Some(carrier) = &r.carrier
    {
        return (
            "carrier_routes",
            format!("pin='{}'::uuid and carrier='{carrier}'", r.assignment),
        );
    }
    ("pilot_route", "singleton".into())
}

async fn status(
    t: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    route: Option<&runtime::Inbound>,
    ready: bool,
) -> Result<V> {
    let (table, matching) = source(route);
    let scope = match route {
        Some(r) if r.carrier.is_some() => format!("pin='{}'::uuid", r.assignment),
        _ => matching.clone(),
    };
    let row:Option<V>=sqlx::query_scalar(&format!("select jsonb_build_object('conflict',not ({matching}),'revision',revision,'requested',enabled,'status',case when observed is null or observed<clock_timestamp()-interval '10 seconds' then 'unknown' when applied<>revision then 'pending' else status end,'voice',coalesce(heartbeat>clock_timestamp()-interval '8 seconds',false)) from {table} where {scope}")).fetch_optional(&mut **t).await?;
    let present = row.is_some();
    ensure!(present || route.is_some_and(|r| r.carrier.is_some()), "409");
    let mut row = row.unwrap_or_else(
        || json!({"revision":0,"requested":false,"status":"unknown","voice":false}),
    );
    if row["conflict"] == true {
        row["status"] = json!("unknown");
        row["voice"] = json!(false);
    } else {
        row.as_object_mut().unwrap().remove("conflict");
    }
    row["inbound"] = json!(route.is_some());
    if let Some(pin) = route.filter(|p| p.continuous) {
        row["continuous"] = json!(true);
        row["assigned"] = json!(match recipient(t, pin).await? {
            Some(id) =>
                present && row["conflict"] != true && assigned(t, id, pin.carrier.is_some()).await?,
            None => false,
        });
        if let Some(carrier) = &pin.carrier {
            row["verification"]=json!(sqlx::query_scalar::<_,bool>("select exists(select from carrier_routes c join assignments a on a.id=c.recipient and a.ended is null join lines l on l.id=a.line and l.ver=a.ver where c.pin=$1 and l.state='pending')").bind(pin.assignment).fetch_one(&mut **t).await?);
            row["assignment"] = json!(pin.assignment);
            row["carrier"] = json!(carrier);
            row["ingress"] = json!(pin.ingress);
        }
    }
    if !ready {
        row["voice"] = json!(false);
    }
    Ok(row)
}
