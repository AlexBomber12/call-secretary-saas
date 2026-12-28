use super::*;

// A carrier statement row belongs either to a number or a call. Serialize
// concurrent commits for this one reference, never a call or the review step.
async fn carrier_reference(t: &mut Tx, key: &str, apply: bool, number: bool) -> Result<()> {
    if apply {
        sqlx::query("select pg_advisory_xact_lock(hashtextextended($1, 237))")
            .bind(key)
            .execute(&mut **t)
            .await?;
    }
    let sql = if number {
        "select exists(select from invoices where provider='carrier' and ref=$1)"
    } else {
        "select exists(select from line_fees where ref=$1)"
    };
    ensure!(
        !sqlx::query_scalar::<_, bool>(sql)
            .bind(key)
            .fetch_one(&mut **t)
            .await?,
        "409"
    );
    Ok(())
}

pub async fn line_fee(t: &mut Tx, uid: Uuid, v: &V, apply: bool) -> Result<V> {
    let line = uuid(field(v, "line")?)?;
    let reference = field(v, "reference")?;
    let period = field(v, "period")?;
    let amount = v["amount"]
        .as_i64()
        .filter(|n| (0..=1_000_000_000).contains(n))
        .ok_or(anyhow::anyhow!("422"))?;
    ensure!(
        v["currency"] == "EUR"
            && (8..=128).contains(&reference.len())
            && reference
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || b"._-".contains(&c)),
        "422"
    );
    ensure!(
        period.len() == 7
            && period.is_ascii()
            && period.as_bytes()[4] == b'-'
            && period[..4].bytes().all(|c| c.is_ascii_digit())
            && &period[..4] >= "2000"
            && period[5..].bytes().all(|c| c.is_ascii_digit())
            && ("01"..="12").contains(&&period[5..]),
        "422"
    );
    let key = hash(reference);
    carrier_reference(t, &key, apply, true).await?;
    let ok:bool=sqlx::query_scalar("select exists(select from lines l join assignments a on a.line=l.id join carrier_routes c on c.pin=a.id where l.id=$1)
    and $2<=to_char(now() at time zone 'Europe/Rome','YYYY-MM')
    and not exists(select from line_fees where (line=$1 and period=($2||'-01')::date) or ref=$3)")
        .bind(line).bind(period).bind(&key).fetch_one(&mut **t).await?;
    ensure!(ok, "409");
    let proof = digest(&format!(
        "line-fee-v1:{uid}:{line}:{period}:{amount}:EUR:{key}"
    ));
    if apply {
        ensure!(v["proof"] == proof, "409");
        let inserted=sqlx::query("insert into line_fees(line,period,amount,ref,actor) values($1,($2||'-01')::date,$3,$4,$5) on conflict do nothing")
            .bind(line).bind(period).bind(amount).bind(key).bind(uid).execute(&mut **t).await?;
        ensure!(inserted.rows_affected() == 1, "409");
    }
    Ok(json!({"proof":proof}))
}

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
    if provider == "carrier" {
        carrier_reference(t, &key, apply, false).await?;
    }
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
