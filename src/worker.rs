use anyhow::Result;
use secretary::{providers::*, *};
use sqlx::{PgPool, Row};
use tokio::time::{Duration, sleep};
use uuid::Uuid;
pub async fn run(p: PgPool) {
    loop {
        match step(&p).await {
            Ok(true) => continue,
            Err(_) => eprintln!("job_failure"),
            _ => {}
        }
        sleep(Duration::from_millis(200)).await;
    }
}
async fn step(p: &PgPool) -> Result<bool> {
    let scope_jobs = if !runtime::routes().is_empty() {
        let kinds = if crate::bot::bot().is_some() {
            "('summary','send')"
        } else {
            "('summary')"
        };
        // UUIDs parsed from the immutable, local deployment manifest only.
        let pins = runtime::routes()
            .iter()
            .map(|r| format!("'{}'::uuid", r.assignment))
            .collect::<Vec<_>>()
            .join(",");
        format!(
            " and kind in {kinds} and exists(select from pilot_reports r where r.id=jobs.id and r.assignment in ({pins}))"
        )
    } else {
        String::new()
    };
    sqlx::query(&format!(
        "update jobs set state='unknown',fence=null where state='running' and due<now(){scope_jobs}"
    ))
    .execute(p)
    .await?;
    let Some(j)=sqlx::query(&format!("update jobs set state='running',attempts=attempts+1,due=now()+interval '30 seconds',fence=gen_random_uuid() where id=(select id from jobs where state='pending' and due<=now(){scope_jobs}
        and not coalesce((select (settings->>'paused')::boolean from provider_profiles
          where target=case jobs.kind when 'summary' then 'responses' else 'telegram' end
          order by version desc limit 1),false)
        order by due limit 1 for update skip locked) returning *")).fetch_optional(p).await? else{return Ok(false)};
    let (id, w, f) = (
        j.get::<Uuid, _>("id"),
        j.get::<Uuid, _>("ws"),
        j.get::<Uuid, _>("fence"),
    );
    let mut t = p.begin().await?;
    scope(&mut t, w).await?;
    if j.get::<&str, _>("kind") == "summary" {
        let r=sqlx::query("select settings->>'summary' as lang,to_char(started at time zone 'UTC','YYYY-MM-DD HH24:MI:SS') as started_utc,outcome,(select title from outbound_tasks where attempt=calls.id and ws=calls.ws) as question,exists(select from outbound_tasks where attempt=calls.id and ws=calls.ws and booking) as booking,(select jsonb_agg(jsonb_strip_nulls(jsonb_build_object('assistant_before',assistant_before,'other_party',body)) order by seq) from utterances where id=$1 and ws=calls.ws) as body from calls where id=$1").bind(id).fetch_one(&mut *t).await?;
        t.commit().await?;
        let body = r
            .get::<Option<serde_json::Value>, _>("body")
            .unwrap_or_default();
        let booking: bool = r.get("booking");
        let summary = if body.is_null() {
            Ok((String::new(), serde_json::Value::Null))
        } else {
            let mut context = serde_json::json!({"started_utc":format!("{}Z",r.get::<&str,_>("started_utc").replace(' ',"T")),
               "report_language":r.get::<&str,_>("lang"),"outcome":r.get::<&str,_>("outcome"),"question":r.get::<Option<String>,_>("question"),"speech":body});
            if booking {
                context["booking"] = serde_json::json!(true);
            }
            summarize(id, p, &context.to_string(), r.get("lang")).await
        };
        // Do not retry an ambiguous paid request or settle its hold.
        let mut failed = summary.is_err();
        let (mut text, receipt) = summary.unwrap_or((String::new(), serde_json::Value::Null));
        let mut resolution = None;
        if booking {
            if let Some((summary, kind)) =
                booking_report(&text, &body, r.get::<&str, _>("outcome") == "complete")
            {
                text = summary;
                resolution = Some(kind);
            } else {
                text.clear();
                failed = true;
            }
        }
        let lang: &str = r.get("lang");
        // Offline marker echoes and the deterministic phrase oracle are not generated reports.
        let generated = !sandbox() || std::env::var("PRODUCT_PILOT").as_deref() == Ok("1");
        let mismatch =
            generated && !body.is_null() && !failed && checked_report(lang, &text).is_none();
        let unavailable = failed || mismatch;
        if mismatch {
            text = unavailable_report(lang).to_owned();
        }
        if !unavailable && let Some(kind) = resolution.as_deref() {
            let verdict = match lang {
                "ru" => [
                    "Собеседник подтвердил бронь",
                    "Только предложение",
                    "Бронь не подтверждена",
                ],
                "it" => [
                    "Prenotazione confermata a voce",
                    "Solo proposta",
                    "Prenotazione non verificata",
                ],
                "es" => [
                    "Reserva confirmada de palabra",
                    "Solo propuesta",
                    "Reserva sin verificar",
                ],
                "de" => [
                    "Buchung mündlich bestätigt",
                    "Nur ein Angebot",
                    "Buchung ungeklärt",
                ],
                "fr" => [
                    "Réservation confirmée oralement",
                    "Simple proposition",
                    "Réservation non vérifiée",
                ],
                _ => [
                    "Booking confirmed verbally",
                    "Offer only",
                    "Booking unverified",
                ],
            };
            let index = match kind {
                "confirmed" => 0,
                "proposed" => 1,
                _ => 2,
            };
            text = format!("{}. {text}", verdict[index]);
        }
        let mut t = p.begin().await?;
        scope(&mut t, w).await?;
        let locked=sqlx::query("select 1 from jobs where id=$1 and fence=$2 and state='running' and due>now() for update").bind(id).bind(f).fetch_optional(&mut *t).await?;
        if locked.is_none() {
            return Ok(true);
        }
        costs::meter(&mut t, id, "responses", &receipt).await?;
        if body.is_null() {
            sqlx::query("update slots set report_skipped=true where id=$1 and ws=$2 and price_book is not null")
                .bind(id).bind(w).execute(&mut *t).await?;
        }
        sqlx::query("update calls set summary=$2,resolution=$4,summary_unavailable=$3,outcome=case when $3 and outcome='complete' then 'partial' else outcome end where id=$1")
            .bind(id)
            .bind(text).bind(unavailable).bind(resolution)
            .execute(&mut *t)
            .await?;
        let send=(sandbox() || crate::bot::bot().is_some()) && sqlx::query("insert into outbox select c.ws,c.id,c.binding from calls c join bindings b on c.ws=b.ws and c.binding=b.id where c.id=$1 and b.revoked is null and b.confirmed on conflict do nothing").bind(id).execute(&mut *t).await?.rows_affected()==1;
        sqlx::query(
            "update jobs set kind=case when $3 then 'send' else kind end,attempts=case when $3 then 0 else attempts end,state=$2,fence=null,due=now() where id=$1",
        )
        .bind(id)
        .bind(if send { "pending" } else { "done" })
        .bind(send)
        .execute(&mut *t)
        .await?;
        if sandbox() && !unavailable {
            sqlx::query("update slots set spent=hold,hold=0 where id=$1 and state='closed' and exists(select from usage_events e where e.id=slots.id)")
                .bind(id)
                .execute(&mut *t)
                .await?;
        }
        t.commit().await?;
    } else {
        let key = if sandbox() {
            None
        } else {
            crate::bot::credential(p).await.ok()
        };
        let pin = if sandbox() {
            String::new()
        } else {
            format!(" and b.pilot_bot={}", crate::bot::bot().unwrap_or(0))
        };
        let binding=sqlx::query(&format!("select b.chat,b.full_text,c.summary,c.outcome,c.summary_unavailable,c.settings->>'summary' as lang,(select t.id from outbound_tasks t where t.attempt=c.id) as task from outbox o join bindings b on b.ws=o.ws and b.id=o.binding join calls c on c.id=o.id and c.binding=b.id join jobs j on j.id=c.id where o.id=$1 and b.confirmed and b.revoked is null and j.fence=$2 and j.state='running' and j.due>clock_timestamp(){pin}")).bind(id).bind(f).fetch_optional(&mut *t).await?;
        t.commit().await?;
        let result = if let Some(row) = binding {
            let missing = row.get::<bool, _>("summary_unavailable");
            let text = if missing {
                if sandbox() && std::env::var("PRODUCT_PILOT").as_deref() != Ok("1") {
                    "Summary unavailable"
                } else {
                    unavailable_report(row.get("lang"))
                }
            } else if row.get("full_text") {
                row.get::<&str, _>("summary")
            } else {
                match (sandbox(), row.get::<&str, _>("lang")) {
                    (false, "ru") => "Новое сообщение",
                    (false, "it") => "Nuovo messaggio",
                    (false, "de") => "Neue Nachricht",
                    (false, "es") => "Nuevo mensaje",
                    (false, "fr") => "Nouveau message",
                    _ => "New message",
                }
            };
            let task = row.get::<Option<Uuid>, _>("task");
            let label = if !missing && task.is_some() && row.get("full_text") {
                if row.get::<&str, _>("outcome") == "complete" && !text.trim().is_empty() {
                    "Task reply · "
                } else {
                    "Partial task · "
                }
            } else {
                ""
            };
            let msg = format!(
                "{label}{} · {} {}",
                text.chars().take(3500).collect::<String>(),
                &task.unwrap_or(id).to_string()[..10],
                env("ORIGIN")
            );
            if sandbox() {
                send(p, row.get("chat"), &msg)
                    .await
                    .unwrap_or(Delivery::Unknown)
            } else if let Some(key) = key {
                crate::bot::deliver(&key, row.get("chat"), &msg).await
            } else {
                Delivery::Blocked
            }
        } else {
            Delivery::Blocked
        };
        let (state, delay) = match result {
            Delivery::Sent => ("sent", 0),
            Delivery::Unknown => ("unknown", 0),
            Delivery::Later(d) if j.get::<i32, _>("attempts") < 4 && d <= 86400 => {
                ("pending", d.max(1 << j.get::<i32, _>("attempts")))
            }
            _ => ("blocked", 0),
        };
        sqlx::query("update jobs set state=$3,due=now()+$4::bigint*interval '1 second',fence=null where id=$1 and fence=$2 and state='running' and due>now()").bind(id).bind(f).bind(state).bind(delay).execute(p).await?;
    }
    Ok(true)
}
