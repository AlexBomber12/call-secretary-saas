//! Website-only consent. The client can use, but cannot edit, its grant.
use super::*;
use anyhow::ensure;

const REGIONS: [&str; 5] = ["IT", "CH", "FR", "DE", "CA"];

// Deliberately narrow lab routes. Never use as a live tariff classifier.
fn region(number: &str) -> Option<&'static str> {
    if !outbound::valid(number) {
        return None;
    }
    let rules = [
        ("IT", &["+3902", "+3906"][..], 12..=13),
        ("CH", &["+4122", "+4144", "+4191"], 12..=12),
        ("FR", &["+331", "+332", "+333", "+334", "+335"], 12..=12),
        ("DE", &["+4930", "+4940", "+4989"], 12..=14),
        ("CA", &["+151455501", "+141655501"], 12..=12),
    ];
    rules.into_iter().find_map(|(code, prefixes, lengths)| {
        (lengths.contains(&number.len()) && prefixes.iter().any(|p| number.starts_with(p)))
            .then_some(code)
    })
}

pub async fn settings(tx: &mut Tx, w: Uuid, update: Option<&V>) -> Result<V> {
    if let Some(v) = update {
        let countries: Vec<String> =
            serde_json::from_value(v["countries"].clone()).map_err(|_| anyhow::anyhow!("422"))?;
        let limit = v["daily_calls"].as_i64().unwrap_or_default();
        let budget = v["daily_micro_eur"].as_i64().unwrap_or_default();
        let pairs = v["permissions"].as_array().ok_or(anyhow::anyhow!("422"))?;
        let stop = v["enabled"] == false && v.get("generation").is_some();
        let generation = if stop {
            Some(uuid(field(v, "generation")?)?)
        } else {
            None
        };
        ensure!(
            pairs.len() <= 12
                && countries.is_empty() == pairs.is_empty()
                && v.as_object()
                    .is_some_and(|o| o.len() == 6 + usize::from(stop))
                && v["enabled"] == !countries.is_empty()
                && countries
                    .iter()
                    .enumerate()
                    .all(|(i, c)| REGIONS.contains(&c.as_str()) && !countries[..i].contains(c))
                && (1..=10).contains(&limit)
                && (1..=200000).contains(&budget),
            "422"
        );
        let revision = uuid(field(v, "revision")?)?;
        for (i, pair) in pairs.iter().enumerate() {
            let number = field(pair, "number")?;
            let question = field(pair, "question")?;
            ensure!(
                pair.as_object()
                    .is_some_and(|o| o.len() == 2 + usize::from(o.contains_key("booking")))
                    && personal::booking(pair).is_ok()
                    && !pairs[..i]
                        .iter()
                        .any(|p| p["number"] == number && p["question"] == question)
                    && region(number).is_some_and(|c| countries.iter().any(|allowed| allowed == c))
                    && question.trim() == question
                    && !question.chars().any(char::is_control),
                "422"
            );
        }
        ensure!(sqlx::query("update ai_grants set edit_revision=gen_random_uuid(),policy_revision=gen_random_uuid(),countries=$3,daily_calls=case when $6::uuid is null then $4 else daily_calls end,daily_micro_eur=case when $6::uuid is null then $5 else daily_micro_eur end
            where ws=$1 and (($6::uuid is null and edit_revision=$2)
                 or (generation=$6 and cardinality($3::text[])=0))
                 and expires>clock_timestamp()
            and not exists(select from oauth_secrets where ws=$1 and kind='code')")
            .bind(w).bind(revision).bind(countries).bind(limit as i32).bind(budget).bind(generation)
            .execute(&mut **tx).await?.rows_affected()==1,"409");
        sqlx::query("delete from permitted_questions where ws=$1")
            .bind(w)
            .execute(&mut **tx)
            .await?;
        sqlx::query(
            "insert into permitted_questions(ws,generation,number,question,booking)
            select ws,generation,p.number,p.question,coalesce(p.booking,false) from ai_grants cross join
            jsonb_to_recordset($2::jsonb) as p(number text, question text, booking boolean) where ws=$1",
        )
        .bind(w)
        .bind(&v["permissions"])
        .execute(&mut **tx)
        .await?;
    }
    sqlx::query_scalar(
        "select jsonb_build_object('revision',edit_revision,'generation',generation,
        'permissions',coalesce((select jsonb_agg(jsonb_build_object('number',p.number,'question',p.question) || case when p.booking then jsonb_build_object('booking',true) else '{}'::jsonb end order by p.number,p.question)
         from permitted_questions p where p.ws=$1 and p.generation=ai_grants.generation),'[]'::jsonb),'enabled',cardinality(countries)>0,
        'countries',countries,'daily_calls',daily_calls,'daily_micro_eur',daily_micro_eur,
        'used_calls',used_calls,'used_micro_eur',used_micro_eur)
        from ai_grants cross join delegation_usage where ws=$1 and expires>clock_timestamp()
        and not exists(select from oauth_secrets where ws=$1 and kind='code')",
    )
    .bind(w)
    .fetch_optional(&mut **tx)
    .await?
    .ok_or(anyhow::anyhow!("409"))
}

pub async fn start(tx: &mut Tx, w: Uuid, g: Uuid, a: &V) -> Result<V> {
    ensure!(
        sandbox()
            && a.as_object()
                .is_some_and(|o| o.len() == 5 + usize::from(o.contains_key("booking")))
            && a["version"] == 1
    );
    let id = uuid(field(a, "id")?)?;
    let reference = uuid(field(a, "reference")?)?;
    let title = field(a, "title")?;
    let number = field(a, "destination")?;
    let country = region(number).ok_or(anyhow::anyhow!("route"))?;
    // The RPC has locked the active grant. Never wait here behind a revocation.
    ensure!(
        sqlx::query_scalar::<_, bool>(
            "select pg_try_advisory_xact_lock(hashtextextended($1::uuid::text,0))"
        )
        .bind(w)
        .fetch_one(&mut **tx)
        .await?
    );
    let (hold, _) = profiles::reservation(tx).await?;
    sqlx::query("select 1 from outbound_tasks t join ai_grants g on g.ws=t.ws and g.generation=t.origin_generation
        cross join delegation_usage u where t.ws=$1 and t.id=$2 and t.dedupe=$3 and t.title=$4 and t.destination=$5
        and g.generation=$6 and t.policy_revision=g.policy_revision and $7=any(g.countries)
        and exists(select from permitted_questions p where p.ws=t.ws and p.generation=g.generation
             and p.number=t.destination and p.question=t.title and p.booking=t.booking and t.booking=$9)
        and t.created>clock_timestamp()-interval '10 minutes' and t.version=1 and t.state='draft'
        and g.expires>clock_timestamp() and (g.access_until is null or g.access_until>clock_timestamp())
        and u.used_calls<g.daily_calls and u.used_micro_eur+$8<=g.daily_micro_eur for update of t")
        .bind(w).bind(id).bind(reference).bind(title).bind(number).bind(g).bind(country).bind(hold).bind(personal::booking(a)?)
        .fetch_one(&mut **tx).await?;
    if personal::booking(a)? {
        // Consume once in the same transaction, including ambiguous dispatches.
        ensure!(sqlx::query("delete from permitted_questions where ws=$1 and generation=$2 and number=$3 and question=$4 and booking")
          .bind(w).bind(g).bind(number).bind(title).execute(&mut **tx).await?.rows_affected()==1);
        sqlx::query("update ai_grants set edit_revision=gen_random_uuid(), countries=case when exists(select from permitted_questions where ws=$1) then countries else '{}'::text[] end where ws=$1 and generation=$2")
          .bind(w).bind(g).execute(&mut **tx).await?;
    }
    outbound::approve(
        tx,
        w,
        id,
        &json!({"version":1,"destination":number,"booking":personal::booking(a)?}),
        Some(hold),
    )
    .await
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn narrow_lab_routes() {
        for (number, expected) in [
            ("+390200000000", "IT"),
            ("+41220000000", "CH"),
            ("+33100000000", "FR"),
            ("+49300000000", "DE"),
            ("+14165550124", "CA"),
        ] {
            assert_eq!(region(number), Some(expected));
        }
        for number in [
            "700",
            "+398990000000",
            "+19005550123",
            "+41900000000",
            "+491900000000",
            "+33800000000",
            "+151455501230",
            "+15145550123@host",
        ] {
            assert!(region(number).is_none());
        }
    }
}
