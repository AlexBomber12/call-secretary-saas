pub use crate::checkpoint::record;
use anyhow::Result;
use secretary::scope;
use sqlx::{PgPool, Row};
use uuid::Uuid;
// Commit only denials before witnessing. A failed receipt is not a successful
// response. Duplicate ledger entries after a crash repeat the same denial.
pub async fn restrict(
    p: &PgPool,
    mut tx: secretary::Tx,
    action: &'static str,
    target: Uuid,
) -> Result<()> {
    sqlx::query("insert into pending_restrictions(action,target) values ($1,$2)")
        .bind(action)
        .bind(target)
        .execute(&mut *tx)
        .await?;
    tx.commit().await?;
    flush(p).await
}

pub async fn flush(p: &PgPool) -> Result<()> {
    static DRAIN: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());
    let _guard = DRAIN.lock().await;
    loop {
        let mut tx = p.begin().await?;
        let row=sqlx::query("select id,action,target from pending_restrictions order by created,id limit 1 for update")
            .fetch_optional(&mut *tx).await?;
        let Some(row) = row else {
            return tx.commit().await.map_err(Into::into);
        };
        let action = match row.get::<&str, _>("action") {
            "disable" => "disable",
            "disconnect" => "disconnect",
            "revoke" => "revoke",
            "ai_revoke" => "ai_revoke",
            _ => anyhow::bail!("unexpected restriction"),
        };
        record(action, row.get("target")).await?;
        sqlx::query("delete from pending_restrictions where id=$1")
            .bind(row.get::<Uuid, _>("id"))
            .execute(&mut *tx)
            .await?;
        tx.commit().await?;
    }
}

pub async fn expire(p: &PgPool) -> Result<()> {
    for q in [
        "delete from ai_grants where expires<=now()",
        "delete from ai_subscriptions where expires<=now()",
        "update ai_subscriptions set previous=null,rotate_until=null where rotate_until<=now()",
        "delete from sessions where expires<now()",
        "delete from flows where expires<now()",
        "delete from oauth_pending where expires<now()",
        "delete from mail_codes where issued<now()-interval '1 hour'",
        "delete from link_index where expires<now()",
        "delete from events where created<now()-interval '90 days'",
        "delete from audit where created<now()-interval '90 days'",
    ] {
        sqlx::query(q).execute(p).await?;
    }
    let workspaces = sqlx::query_scalar::<_, Uuid>("select ws from accounts where ws is not null")
        .fetch_all(p)
        .await?;
    for w in workspaces {
        let mut t = p.begin().await?;
        scope(&mut t, w).await?;
        let rows=sqlx::query("select c.id from calls c join assistants a using(ws) where c.ended<now()-make_interval(days=>(a.settings->>'days')::int) limit 100 for update of c skip locked").fetch_all(&mut *t).await?;
        for r in rows {
            let id = r.get("id");
            record("delete", id).await?;
            sqlx::query("delete from calls where id=$1")
                .bind(id)
                .execute(&mut *t)
                .await?;
        }
        t.commit().await?;
    }
    Ok(())
}
