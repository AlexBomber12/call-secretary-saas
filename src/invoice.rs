use super::*;

pub async fn plan(t: &mut Tx, uid: Uuid, v: &V, apply: bool) -> Result<V> {
    let id = uuid(field(v, "id")?)?;
    let provider = field(v, "provider")?;
    let reference = field(v, "reference")?;
    let amount = v["amount"]
        .as_i64()
        .filter(|n| (1..=1_000_000_000).contains(n))
        .ok_or(anyhow::anyhow!("422"))?;
    if !matches!(provider, "openai" | "carrier")
        || v["currency"] != "EUR"
        || !(8..=128).contains(&reference.len())
        || !reference
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || b"._-".contains(&c))
    {
        bail!("422")
    }
    // Serialize budget increases with admission. No lock is held during operator review.
    if apply {
        sqlx::query("select pg_advisory_xact_lock(6819)")
            .execute(&mut **t)
            .await?;
    }
    let key = hash(reference);
    let row=sqlx::query("select estimate,invoiced from budgets where id=$1 and state='closed' and currency='EUR' and not exists(select from invoices where provider=$2 and (id=$1 or ref=$3))")
 .bind(id).bind(provider).bind(&key).fetch_optional(&mut **t).await?.ok_or(anyhow::anyhow!("409"))?;
    let estimate = row.get::<i64, _>("estimate");
    let prior = row.get::<i64, _>("invoiced");
    let proof = digest(&format!(
        "invoice-v1:{uid}:{id}:{provider}:{key}:{amount}:EUR:{prior}:{estimate}"
    ));
    if apply {
        if v["proof"] != proof {
            bail!("409")
        }
        if sqlx::query("insert into invoices(id,provider,ref,amount,actor) values($1,$2,$3,$4,$5) on conflict do nothing")
 .bind(id).bind(provider).bind(key).bind(amount).bind(uid).execute(&mut **t).await?.rows_affected()!=1{bail!("409")}
    }
    let settle = !runtime::routes().is_empty()
        && prior > 0
        && sqlx::query_scalar::<_, bool>(
            "select exists(select from slots s join pilot_reports r on r.id=s.id where s.id=$1 and s.state='closed' and (s.rate='inbound-reserve-v1' or s.rate like 'incoming-%'))",
        )
        .bind(id)
        .fetch_one(&mut **t)
        .await?;
    if apply && settle {
        // Only reconcile after both independent amounts exist. Preserve the upper
        // reservation until then. No cost is inferred from media duration.
        let settled = sqlx::query("update slots set spent=$2,hold=0 where id=$1 and state='closed' and (rate='inbound-reserve-v1' or rate like 'incoming-%')
            and exists(select from pilot_reports where id=$1) and (select count(distinct provider) from invoices where id=$1)=2")
          .bind(id).bind(prior+amount).execute(&mut **t).await?;
        ensure!(settled.rows_affected() == 1, "409");
    }
    let budget = if settle {
        prior + amount
    } else {
        estimate.max(prior + amount)
    };
    Ok(json!({"proof":proof,"budget":budget,"invoiced":prior+amount}))
}
