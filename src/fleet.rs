use super::*;
use anyhow::anyhow;

pub fn named() -> bool {
    runtime::site() && runtime::routes().iter().any(|r| r.carrier.is_some())
}

async fn catalog(t: &mut Tx) -> Result<V> {
    let hot = std::path::Path::new("/run/provider").is_dir();
    let path = if hot {
        "/run/provider/current"
    } else {
        "/run/secrets/catalog"
    };
    let bytes = match std::fs::read(path) {
        Ok(bytes) => bytes,
        Err(e) if !hot && e.kind() == std::io::ErrorKind::NotFound => {
            return Ok(json!({"sip":{},"live":[],"report":[]}));
        }
        Err(_) => bail!("503"),
    };
    let v: V = serde_json::from_slice(&bytes)?;
    // Never serialize the raw file. Project only non-secret fields even on a bad mount.
    let mut public = json!({"sip":{},"live":[],"report":[]});
    for (name, row) in v["sip"].as_object().ok_or(anyhow!("503"))? {
        public["sip"][name] = json!({"ingress":field(row,"ingress")?,"registrar":field(row,"registrar")?,"port":row["port"].as_u64().ok_or(anyhow!("503"))?});
    }
    for role in ["live", "report"] {
        for name in v[role].as_array().ok_or(anyhow!("503"))? {
            public[role]
                .as_array_mut()
                .unwrap()
                .push(json!(name.as_str().ok_or(anyhow!("503"))?));
        }
    }
    let disabled: Vec<(String, String)> =
        sqlx::query_as("select kind, handle from retired_accounts")
            .fetch_all(&mut **t)
            .await?;
    for (kind, name) in disabled {
        if kind == "sip" {
            public["sip"].as_object_mut().unwrap().remove(&name);
        } else {
            for role in ["live", "report"] {
                public[role].as_array_mut().unwrap().retain(|v| v != &name);
            }
        }
    }
    Ok(public)
}

fn quote(p: &V, ingress: &str, inventory: &V) -> Result<i64> {
    ensure!(p.as_object().is_some_and(|o| o.len() == 7), "422");
    let sip = field(p, "sip")?;
    ensure!(
        sip == "default" || inventory["sip"][sip]["ingress"] == ingress,
        "422"
    );
    for role in ["live", "report"] {
        let name = field(p, role)?;
        ensure!(
            name == "default"
                || inventory[role]
                    .as_array()
                    .is_some_and(|a| a.contains(&p[role])),
            "422"
        );
    }
    profiles::incoming_hold(p)
}

// Ownership and registration have separate lifetimes. Only report a
// registration when the exact configured gateway recently acknowledged it.
pub async fn registration(t: &mut Tx, line: &V) -> Result<&'static str> {
    let Some(pin) = runtime::routes()
        .iter()
        .find(|p| p.carrier.is_some() && line["did"] == p.did)
    else {
        return Ok("unknown");
    };
    let state: Option<String> = sqlx::query_scalar(
        "select case when observed is null or observed < clock_timestamp()-interval '10 seconds' then 'unknown'
             when applied<>revision then 'pending'
             when enabled and status='registered' then 'registered'
             when not enabled and status='off' then 'off' else 'unknown' end
         from carrier_routes c join assignments a on a.id=c.pin join lines l on l.id=a.line
         where pin=$1 and carrier=$2 and l.did=$3 and l.ingress=$4")
         .bind(pin.assignment).bind(&pin.carrier).bind(&pin.did).bind(&pin.ingress)
         .fetch_optional(&mut **t).await?;
    Ok(match state.as_deref() {
        Some("registered") => "registered",
        Some("off") => "off",
        Some("pending") => "pending",
        _ => "unknown",
    })
}

fn initial(r: &runtime::Inbound) -> V {
    json!({"sip":"default","live":"default","report":"default","connect":r.hold_micro_eur,"minute":0,"second":0,"summary":0})
}

pub async fn list(t: &mut Tx) -> Result<V> {
    let mut routes = vec![];
    for r in runtime::routes() {
        let item:Option<V>=sqlx::query_scalar("select jsonb_build_object(
      'assignment',c.pin,'revision',c.revision,'member',u.id,'state',l.state,'did',l.did,'ingress',l.ingress,
      'editable',coalesce(not c.enabled and c.applied=c.revision and c.status='off' and c.observed>clock_timestamp()-interval '10 seconds',false),
      'profile',coalesce(c.profile,$5),
      'history',(select jsonb_agg(jsonb_build_object('version',h.version,'profile',coalesce(h.profile,$5),'at',h.recorded) order by h.version desc)
      from carrier_history h where h.pin=c.pin and h.operation in ('bootstrap','configure','restore')))
      from carrier_routes c join assignments orig on orig.id=c.pin join lines l on l.id=orig.line
      left join assignments a on a.id=c.recipient and a.ended is null and a.line=l.id
      left join accounts u on u.ws=a.ws
      where c.pin=$1 and c.carrier=$2 and l.ingress=$3 and l.did=$4")
    .bind(r.assignment).bind(&r.carrier).bind(&r.ingress).bind(&r.did).bind(initial(r))
    .fetch_optional(&mut **t).await?;
        if let Some(item) = item {
            routes.push(item)
        }
    }
    let members:V=sqlx::query_scalar("select coalesce(jsonb_agg(jsonb_build_object('id',id,'email',email,'occupied',exists(select from assignments a where a.ws=u.ws and ended is null)) order by email,id),'[]') from accounts u where ws is not null and not disabled").fetch_one(&mut **t).await?;
    Ok(json!({"routes":routes,"members":members,"catalog":catalog(t).await?}))
}

async fn disconnect(t: &mut Tx, w: Uuid, line: Uuid) -> Result<()> {
    scope(t, w).await?;
    for i in [0_i64, 1] {
        ensure!(
            sqlx::query_scalar::<_, bool>(
                "select pg_try_advisory_xact_lock(hashtextextended($1::uuid::text,$2))"
            )
            .bind(w)
            .bind(i)
            .fetch_one(&mut **t)
            .await?,
            "409"
        );
    }
    ensure!(
        !sqlx::query_scalar::<_, bool>(
            "select exists(select from slots where ws=$1 and state in ('active','blocked'))"
        )
        .bind(w)
        .fetch_one(&mut **t)
        .await?,
        "409"
    );
    sqlx::query("update lines set state='quarantine' where id=$1")
        .bind(line)
        .execute(&mut **t)
        .await?;
    let changed=sqlx::query("update assignments set ended=now() where ws=$1 and line=$2 and ended is null and not pooled").bind(w).bind(line).execute(&mut **t).await?;
    ensure!(changed.rows_affected() == 1, "409");
    for query in [
        "delete from challenges where ws=$1",
        "delete from ai_grants where ws=$1",
        "delete from link_index where ws=$1",
        "update bindings set revoked=now(),link=null where ws=$1 and revoked is null",
        "update jobs set state=case when state='running' then 'unknown' else 'blocked' end,fence=null where ws=$1 and kind='send' and state in ('pending','running')",
    ] {
        sqlx::query(query).bind(w).execute(&mut **t).await?;
    }
    Ok(())
}

pub async fn plan(t: &mut Tx, actor: Uuid, v: &V, apply: bool) -> Result<(V, Option<Uuid>)> {
    let id = uuid(field(v, "assignment")?)?;
    let r = runtime::routes()
        .iter()
        .find(|r| r.assignment == id)
        .ok_or(anyhow!("409"))?;
    let rev = v["revision"].as_i64().ok_or(anyhow!("422"))?;
    let op = field(v, "operation")?;
    let fields = match op {
        "assign" | "retire" => 5,
        "release" => 3,
        "restore" | "configure" => 4,
        _ => bail!("422"),
    };
    ensure!(
        v.as_object()
            .is_some_and(|m| m.len() == fields + usize::from(apply))
            && v.get("proof").is_some() == apply,
        "422"
    );
    let row=sqlx::query("select c.profile,l.id,l.state,l.ver,a.ws,a.id as recipient
     from carrier_routes c join assignments orig on orig.id=c.pin join lines l on l.id=orig.line
     left join assignments a on a.id=c.recipient and a.ended is null and a.line=l.id and a.ver=l.ver
     where c.pin=$1 and c.revision=$2 and c.carrier=$3 and l.ingress=$4 and l.did=$5
     and not c.enabled and c.applied=c.revision and c.status='off' and c.observed>clock_timestamp()-interval '10 seconds'
     for update of l,c")
     .bind(id).bind(rev).bind(&r.carrier).bind(&r.ingress).bind(&r.did)
     .fetch_optional(&mut **t).await?.ok_or(anyhow!("409"))?;
    let line: Uuid = row.get("id");
    let state: &str = row.get("state");
    if matches!(op, "assign" | "release") {
        ensure!(!sqlx::query_scalar::<_,bool>("select exists(select from assignments previous join slots s on s.ws=previous.ws where previous.line=$1 and previous.ver=$2 and s.state in ('active','blocked'))").bind(line).bind(row.get::<i32,_>("ver")).fetch_one(&mut **t).await?,"409");
    }
    let mut recipient: Option<Uuid> = row.get("recipient");
    let mut workspace: Option<Uuid> = row.get("ws");
    let current: Option<V> = row.get("profile");
    // Retiring a shared credential must serialize with activation on another
    // route. No phone or media transaction takes this configuration lock.
    if apply && matches!(op, "retire" | "restore" | "configure") {
        sqlx::query("select pg_advisory_xact_lock(6847)")
            .execute(&mut **t)
            .await?;
    }
    let inventory = catalog(t).await?;
    let mut profile = current.clone();
    match op {
        "retire" => {
            let name = field(v, "handle")?;
            let kind = field(v, "kind")?;
            let known = match kind {
                "sip" => inventory["sip"][name]["ingress"] == r.ingress,
                "openai" => ["live", "report"].iter().any(|k| {
                    inventory[k]
                        .as_array()
                        .is_some_and(|a| a.contains(&v["handle"]))
                }),
                _ => false,
            };
            ensure!(name != "default" && known, "422");
            let used:bool=sqlx::query_scalar("select exists(select from carrier_routes where case when $1='sip' then profile->>'sip'=$2 else $2 in (profile->>'live',profile->>'report') end)
               or ($1='openai' and exists(select from pilot_reports p join jobs j on j.id=p.id where j.kind='summary' and j.state in ('pending','running') and p.profile->>'report'=$2))").bind(kind).bind(name).fetch_one(&mut **t).await?;
            ensure!(!used, "409");
        }
        "configure" => profile = Some(v["profile"].clone()),
        "restore" => {
            let version = v["version"].as_i64().ok_or(anyhow!("422"))?;
            profile=sqlx::query_scalar("select profile from carrier_history where pin=$1 and version=$2 and operation in ('bootstrap','configure','restore')")
      .bind(id).bind(version).fetch_optional(&mut **t).await?.ok_or(anyhow!("409"))?;
        }
        "assign" => {
            ensure!(v["cleared"] == true, "422");
            ensure!(state == "quarantine" && recipient.is_none(), "409");
            let member = uuid(field(v, "member")?)?;
            workspace=sqlx::query_scalar("select ws from accounts u where id=$1 and ws is not null and not disabled and not exists(select from assignments a where a.ws=u.ws and ended is null) for update")
     .bind(member).fetch_optional(&mut **t).await?;
            ensure!(workspace.is_some(), "409");
        }
        _ => ensure!(
            workspace.is_some() && matches!(state, "active" | "suspended" | "pending"),
            "409"
        ),
    }
    let config = profile.clone().unwrap_or_else(|| initial(r));
    let hold = if op == "release" {
        0
    } else {
        quote(&config, &r.ingress, &inventory)?
    };
    if matches!(op, "configure" | "restore") {
        ensure!(
            config != current.clone().unwrap_or_else(|| initial(r)),
            "409"
        );
    }
    let mut data = v.clone();
    data.as_object_mut().unwrap().remove("proof");
    let proof = digest(
        &json!([
            "fleet-v1",
            actor,
            data,
            r.did,
            r.ingress,
            r.carrier,
            workspace,
            recipient,
            state,
            row.get::<i32, _>("ver"),
            current,
            config,
            hold,
            inventory
        ])
        .to_string(),
    );
    let mut released = None;
    if apply {
        ensure!(v["proof"] == proof, "409");
        if op == "retire" {
            sqlx::query("insert into retired_accounts(kind,handle,actor) values($1,$2,$3)")
                .bind(field(v, "kind")?)
                .bind(field(v, "handle")?)
                .bind(actor)
                .execute(&mut **t)
                .await?;
        }
        if op == "release" {
            disconnect(t, workspace.unwrap(), line).await?;
            released = workspace;
            recipient = None;
        } else if op == "assign" {
            let w = workspace.unwrap();
            let next:i32=sqlx::query_scalar("update lines set state='pending',ver=ver+1 where id=$1 and state='quarantine' returning ver").bind(line).fetch_one(&mut **t).await?;
            recipient=sqlx::query_scalar("insert into assignments(line,ws,ver,direct) values($1,$2,$3,false) on conflict do nothing returning id").bind(line).bind(w).bind(next).fetch_optional(&mut **t).await?;
            ensure!(recipient.is_some(), "409");
            privacy::record("transition", line).await?;
        }
        sqlx::query(
            "update carrier_routes set profile=$2,recipient=$3,revision=revision+1 where pin=$1",
        )
        .bind(id)
        .bind(&profile)
        .bind(recipient)
        .execute(&mut **t)
        .await?;
        sqlx::query("insert into carrier_history(pin,version,profile,recipient,operation,actor) values($1,$2,$3,$4,$5,$6)")
    .bind(id).bind(rev+1).bind(&profile).bind(recipient).bind(op).bind(actor).execute(&mut **t).await?;
        sqlx::query("insert into audit(actor,action,target) values($1,$2,$3)")
            .bind(actor)
            .bind(format!("fleet.{op}.{}", rev + 1))
            .bind(id)
            .execute(&mut **t)
            .await?;
    }
    Ok((
        json!({"hold":hold,"profile":config,"proof":proof,"revision":rev+1}),
        released,
    ))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rates_and_credential_scopes_are_checked_together() {
        let catalog = json!({"sip":{"new":{"ingress":"a"}},"live":["voice"],"report":["summary"]});
        let p = json!({"sip":"new","live":"voice","report":"summary","connect":1000,"minute":3000,"second":500,"summary":5000});
        assert_eq!(quote(&p, "a", &catalog).unwrap(), 143500);
        assert!(quote(&p, "b", &catalog).is_err());
        for (k, v) in [
            ("sip", json!("")),
            ("live", json!("summary")),
            ("report", json!("voice")),
            ("password", json!("bad")),
            ("summary", json!(-1)),
            ("minute", json!(0.01)),
            ("second", json!(i64::MAX)),
        ] {
            let mut bad = p.clone();
            bad[k] = v;
            assert!(quote(&bad, "a", &catalog).is_err());
        }
    }
}
