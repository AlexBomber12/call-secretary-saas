//! Separate from PostgreSQL snapshots. Single API writer in this beta.
use anyhow::Result;
use secretary::{hash, scope};
use sqlx::{PgPool, Row};
use std::io::Write;
use uuid::Uuid;
pub async fn record(action: &'static str, target: Uuid) -> Result<()> {
    tokio::task::spawn_blocking(move || -> Result<()> {
        use std::fs::{File, OpenOptions};
        static LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());
        let _guard = LOCK.lock().unwrap();
        let dir = std::path::Path::new("/ledger");
        let path = dir.join("events");
        let mut file = OpenOptions::new().create(true).append(true).open(&path)?;
        let seq = file.metadata()?.len();
        let row = format!("{seq} {action} {target}");
        writeln!(file, "{} {}", row, hash(&row))?;
        file.sync_all()?;
        let mut tmp = File::create(dir.join("next"))?;
        writeln!(tmp, "{}", file.metadata()?.len())?;
        tmp.sync_all()?;
        std::fs::rename(dir.join("next"), dir.join("watermark"))?;
        File::open(dir)?.sync_all()?;
        Ok(())
    })
    .await?
}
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
        "delete from sessions where expires<now()",
        "delete from flows where expires<now()",
        "delete from link_index where expires<now()",
        "delete from events where created<now()-interval '90 days'",
        "delete from audit where created<now()-interval '90 days'",
    ] {
        sqlx::query(q).execute(p).await?;
    }
    Ok(())
}
