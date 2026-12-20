pub use crate::checkpoint::record;
use anyhow::Result;
use secretary::scope;
use sqlx::{PgPool, Row};
use uuid::Uuid;
pub async fn expire(p: &PgPool) -> Result<()> {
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
    Ok(())
}
