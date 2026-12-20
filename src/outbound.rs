//! Owner confirmation commits before the one-shot gateway request.
//! Recovery observes durable evidence only. It never dials.
use super::*;
use tokio::time::{Duration, sleep, timeout};

pub async fn approve(tx: &mut Tx, w: Uuid, id: Uuid, v: &V) -> Result<V> {
    let version = v["version"]
        .as_i64()
        .filter(|x| *x > 0)
        .ok_or(anyhow::anyhow!("422"))?;
    if v["destination"] != "700" || v.as_object().map(|m| m.len()) != Some(2) {
        bail!("422")
    }
    sqlx::query("select pg_advisory_xact_lock(hashtextextended($1::uuid::text,0))")
        .bind(w)
        .execute(&mut **tx)
        .await?;
    let request = sqlx::query_scalar::<_, V>(
        "update outbound_tasks t set state='calling',version=version+1,
         attempt=gen_random_uuid(),assignment=a.id,line_version=a.ver,
         deadline=clock_timestamp()+interval '10 seconds'
         from assignments a join lines l on l.id=a.line and l.ver=a.ver
         join accounts u on u.ws=a.ws join assistants s on s.ws=a.ws
         where t.ws=$1 and t.id=$2 and t.version=$3 and t.state='draft'
         and a.ws=t.ws and a.ended is null and l.state='active' and not u.disabled
         and l.ingress in ('line1','line2','line3') and s.settings->>'enabled'='true'
         and not exists(select from outbound_tasks where state='calling')
         and not exists(select from calls where ended is null)
         returning jsonb_build_object('attempt',t.attempt,'line',l.ingress,
                                      'deadline',extract(epoch from t.deadline))",
    )
    .bind(w)
    .bind(id)
    .bind(version)
    .fetch_optional(&mut **tx)
    .await?;
    request.ok_or(anyhow::anyhow!("409"))
}

pub async fn dispatch(request: V) {
    // Even a lost HTTP response may mean a channel was created.
    let _ = timeout(
        Duration::from_secs(3),
        sip::gateway(Some(json!({"originate":request}))),
    )
    .await;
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
