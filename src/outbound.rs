//! Owner confirmation or delegated authorization commits before the one-shot gateway request.
//! Recovery observes durable evidence only. It never dials.
use super::*;
use tokio::time::{Duration, sleep, timeout};

pub fn valid(number: &str) -> bool {
    number == "700"
        || number.strip_prefix('+').is_some_and(|n| {
            (7..=15).contains(&n.len())
                && n.bytes().all(|b| b.is_ascii_digit())
                && language::opening(&n[..4]).is_some()
        })
}

pub async fn approve(tx: &mut Tx, w: Uuid, id: Uuid, v: &V, delegated: Option<i64>) -> Result<V> {
    let version = v["version"]
        .as_i64()
        .filter(|x| *x > 0)
        .ok_or(anyhow::anyhow!("422"))?;
    let destination = v["destination"].as_str().unwrap_or_default();
    if !valid(destination)
        || v.as_object().map(|m| m.len()) != Some(2 + usize::from(v.get("booking").is_some()))
    {
        bail!("422")
    }
    sqlx::query("select pg_advisory_xact_lock(hashtextextended($1::uuid::text,0))")
        .bind(w)
        .execute(&mut **tx)
        .await?;
    // Never adopt an assignment left behind by a previous uncertain attempt.
    // A failed authorization rolls back the lease with the task update.
    let pool_id: Option<Uuid> = sqlx::query_scalar(
        "with pick as (select id from lines l where l.state='outbound' and l.ingress in ('line1','line2','line3')
           and exists(select from optional_coverage where ws=$1)
           and not exists(select from assignments a where a.ended is null and (a.line=l.id or a.ws=$1))
           order by l.ver,l.id limit 1 for update of l skip locked),
         lease as (update lines set ver=ver+1 from pick where lines.id=pick.id returning lines.id,lines.ver)
         insert into assignments(line,ws,ver,pooled) select id,$1,ver,true from lease returning id",
    ).bind(w).fetch_optional(&mut **tx).await?;
    let request = sqlx::query_scalar::<_, V>(
        "update outbound_tasks t set state='calling',version=version+1,
         delegated_hold=$5,delegated_at=case when $5::bigint is not null then clock_timestamp() end,
         attempt=gen_random_uuid(),assignment=a.id,line_version=a.ver,
         deadline=clock_timestamp()+interval '10 seconds'
         from assignments a join lines l on l.id=a.line and l.ver=a.ver
         join accounts u on u.ws=a.ws join assistants s on s.ws=a.ws
         where t.ws=$1 and t.id=$2 and t.version=$3 and t.state='draft'
         and t.booking=$7 and t.destination=$4 and (t.destination='700' or not exists(select from lines where did=t.destination))
         and (t.origin_generation is null or exists(select from ai_subscriptions s where s.ws=t.ws
              and s.task=t.id and s.generation=t.origin_generation and s.expires>clock_timestamp() for share))
         and a.ws=t.ws and a.ended is null and ((not a.pooled and l.state='active') or (a.pooled and a.id=$6 and l.state='outbound')) and not u.disabled
         and l.ingress in ('line1','line2','line3') and s.settings->>'enabled'='true'
         and not exists(select from outbound_tasks where state='calling')
         and not exists(select from calls where ended is null)
         returning jsonb_build_object('attempt',t.attempt,'line',l.ingress,'did',l.did,'destination',t.destination,
                                      'deadline',extract(epoch from t.deadline))",
    )
    .bind(w)
    .bind(id)
    .bind(version).bind(destination).bind(delegated).bind(pool_id).bind(personal::booking(v)?)
    .fetch_optional(&mut **tx)
    .await?;
    request.ok_or(anyhow::anyhow!("409"))
}

async fn preflight(request: &V) -> Result<()> {
    use std::time::{SystemTime, UNIX_EPOCH};
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    let mut socket = tokio::net::TcpStream::connect("voice:9091").await?;
    let data=json!({"id":request["attempt"],"time":SystemTime::now().duration_since(UNIX_EPOCH)?.as_millis(),
       "outbound":true,"reserve":true,"ingress":request["line"],"did":request["did"],"destination":request["destination"]}).to_string();
    let msg = format!("{} {data}", digest(&data));
    socket.write_u16(msg.len().try_into()?).await?;
    socket.write_all(msg.as_bytes()).await?;
    let receipt = digest(&format!("reserved/{data}"));
    let mut buf = vec![0; receipt.len()];
    socket.read_exact(&mut buf).await?;
    if receipt.as_bytes() != buf {
        bail!("reservation")
    }
    Ok(())
}

async fn submit(pool: &PgPool, w: Uuid, mut request: V) -> Result<()> {
    use std::time::{SystemTime, UNIX_EPOCH};
    request["dispatch_until"] =
        json!(SystemTime::now().duration_since(UNIX_EPOCH)?.as_millis() + 2000);
    let mut tx = pool.begin().await?;
    scope(&mut tx, w).await?;
    let id: Uuid = serde_json::from_value(request["attempt"].clone())?;
    // The operator cannot suspend, reassign or revoke the route between this
    // check and handing the single request off to the local PBX.
    sqlx::query("select pg_advisory_xact_lock(hashtextextended($1::uuid::text,0))")
        .bind(w)
        .execute(&mut *tx)
        .await?;
    sqlx::query(
        "select 1 from outbound_tasks t join slots s on s.id=t.attempt and s.ws=t.ws
       join assignments a on a.ws=t.ws and a.id=t.assignment and a.ver=t.line_version
       join lines l on l.id=a.line and l.ver=a.ver join accounts u on u.ws=a.ws
       join assistants h on h.ws=t.ws
       where t.attempt=$1 and t.state='calling' and t.deadline>clock_timestamp()
       and s.waiting_answer and s.state='active' and s.lease>clock_timestamp()
       and not u.disabled and a.ended is null and ((not a.pooled and l.state='active') or (a.pooled and l.state='outbound' and exists(select from optional_coverage where ws=a.ws))) and h.settings->>'enabled'='true'
       and (t.delegated_at is null or (
            s.hold=t.delegated_hold and t.delegated_at>=date_trunc('day',clock_timestamp(),'UTC')
            and exists(select from ai_grants g cross join delegation_usage u
             where g.ws=t.ws and g.generation=t.origin_generation and g.policy_revision=t.policy_revision
             and g.expires>clock_timestamp() and (g.access_until is null or g.access_until>clock_timestamp())
             and u.used_calls<=g.daily_calls and u.used_micro_eur<=g.daily_micro_eur for share of g nowait)))
       and (t.origin_generation is null or exists(select from ai_subscriptions sub
          where sub.ws=t.ws and sub.task=t.id and sub.generation=t.origin_generation
          and sub.expires>clock_timestamp() for share))
       for share of t,l,a,h",
    )
    .bind(id)
    .fetch_one(&mut *tx)
    .await?;
    sip::gateway(Some(json!({"originate":request}))).await?;
    tx.commit().await?;
    Ok(())
}

pub async fn dispatch(pool: PgPool, w: Uuid, request: V) {
    if !matches!(
        timeout(Duration::from_secs(2), preflight(&request)).await,
        Ok(Ok(()))
    ) {
        return;
    }
    // Even a lost HTTP response may mean a channel was created.
    let _ = timeout(Duration::from_secs(3), submit(&pool, w, request)).await;
}

async fn reconcile(pool: &PgPool, w: Uuid) -> Result<()> {
    let mut tx = pool.begin().await?;
    scope(&mut tx, w).await?;
    if !sqlx::query_scalar::<_, bool>(
        "select exists(select from outbound_tasks where state='calling')",
    )
    .fetch_one(&mut *tx)
    .await?
    {
        return Ok(());
    }
    // Serialize the timeout decision with admission, then take a fresh snapshot.
    sqlx::query("select pg_advisory_xact_lock(hashtextextended($1::uuid::text,0))")
        .bind(w)
        .execute(&mut *tx)
        .await?;
    sqlx::query(
        "with next as (
           select t.id,case
             when c.id is null and t.deadline<clock_timestamp() then 'unknown'
             when c.ended is not null and (j.state='unknown' or c.ended<now()-interval '2 minutes') then 'partial'
           end as status
           from outbound_tasks t left join calls c on (c.ws,c.id)=(t.ws,t.attempt)
           left join jobs j on (j.ws,j.id)=(t.ws,t.attempt) where t.state='calling')
         update outbound_tasks t set state=n.status,version=version+1
         from next n where n.id=t.id and n.status is not null and t.state='calling'")
        .execute(&mut *tx).await?;
    tx.commit().await?;
    Ok(())
}

pub async fn observe(pool: PgPool) {
    loop {
        sleep(Duration::from_secs(1)).await;
        if let Ok(workspaces) =
            sqlx::query_scalar::<_, Uuid>("select ws from accounts where ws is not null")
                .fetch_all(&pool)
                .await
        {
            for w in workspaces {
                if !matches!(
                    timeout(Duration::from_secs(1), reconcile(&pool, w)).await,
                    Ok(Ok(()))
                ) {
                    eprintln!("outbound_reconcile_failed");
                }
            }
        }
    }
}
