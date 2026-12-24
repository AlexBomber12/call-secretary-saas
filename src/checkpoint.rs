//! Durable receipt for the exact suppression prefix on an independent server.
//! Single API writer. A missing receipt is an operator incident, never an auto-repair.
use anyhow::{Result, ensure};
use secretary::{env, hash};
use sqlx::{PgPool, postgres::PgPoolOptions};
use std::{
    fs::{File, OpenOptions},
    io::Write,
    path::Path,
    time::Duration,
};
use tokio::sync::{Mutex, OnceCell};
use uuid::Uuid;

static RECEIPTS: OnceCell<PgPool> = OnceCell::const_new();
static WRITER: Mutex<Option<(i64, String)>> = Mutex::const_new(None);
const DIR: &str = "/ledger";
const LIMIT: u64 = 16 * 1024 * 1024;

fn read_prefix() -> Result<String> {
    let root = Path::new(DIR);
    let path = root.join("events");
    let mark = root.join("watermark");
    ensure!(!root.join("next").try_exists()?, "unfinished checkpoint");
    if !path.try_exists()? && !mark.try_exists()? {
        return Ok(String::new());
    }
    let n = path.metadata()?.len();
    ensure!(
        n <= LIMIT && std::fs::read_to_string(mark)?.trim().parse::<u64>()? == n,
        "invalid ledger size"
    );
    let contents = std::fs::read_to_string(path)?;
    ensure!(contents.len() as u64 == n && contents.ends_with('\n'));
    Ok(contents)
}
async fn verified(pool: &PgPool) -> Result<(i64, String)> {
    let data = tokio::task::spawn_blocking(read_prefix).await??;
    let actual = (data.len() as i64, hash(&data));
    let expected = sqlx::query_as::<_, (i64, String)>(
        "select end_byte,digest from checkpoints order by end_byte desc limit 1",
    )
    .fetch_optional(pool)
    .await?
    .unwrap_or_else(|| (0, hash("")));
    ensure!(actual == expected, "suppression checkpoint mismatch");
    Ok(actual)
}
pub async fn init(primary: &PgPool) -> Result<()> {
    let pool = if secretary::sandbox() {
        let url = env("CHECKPOINT_URL");
        let host = url::Url::parse(&url)?;
        ensure!(
            host.username() == "cs_checkpoint"
                && matches!(host.host_str(), Some("witness" | "127.0.0.1"))
                && host.path() == "/checkpoint_test"
                && host.query().is_none()
        );
        PgPoolOptions::new()
            .max_connections(1)
            .acquire_timeout(Duration::from_secs(2))
            .connect(&url)
            .await?
    } else {
        secretary::runtime::connect("cs_checkpoint").await?
    };
    ensure!(sqlx::query_scalar::<_,bool>("select current_user='cs_checkpoint' and not has_table_privilege('checkpoints','UPDATE,DELETE,TRUNCATE')").fetch_one(&pool).await?);
    let head = verified(&pool).await?;
    if head.0 == 0 {
        ensure!(
            !sqlx::query_scalar::<_, bool>(
                "select exists(select from accounts where ws is not null)"
            )
            .fetch_one(primary)
            .await?,
            "missing suppression history"
        );
    }
    *WRITER.lock().await = Some(head);
    RECEIPTS.set(pool)?;
    Ok(())
}
pub async fn record(action: &'static str, target: Uuid) -> Result<()> {
    let mut head = WRITER.lock().await;
    let pool = RECEIPTS
        .get()
        .ok_or(anyhow::anyhow!("checkpoint unavailable"))?;
    let current = verified(pool).await?;
    ensure!(
        head.as_ref() == Some(&current),
        "checkpoint moved outside writer"
    );
    let (offset, previous) = current;
    let (end, digest) = tokio::task::spawn_blocking(move || -> Result<_> {
        let dir = Path::new(DIR);
        let path = dir.join("events");
        let mut file = OpenOptions::new().create(true).append(true).open(&path)?;
        ensure!(file.metadata()?.len() == offset as u64);
        let row = format!("{offset} {action} {target}");
        let line = format!("{} {}\n", row, hash(&row));
        let end = offset + line.len() as i64;
        ensure!(end <= LIMIT as i64);
        file.write_all(line.as_bytes())?;
        file.sync_all()?;
        let mut tmp = File::create(dir.join("next"))?;
        writeln!(tmp, "{end}")?;
        tmp.sync_all()?;
        std::fs::rename(dir.join("next"), dir.join("watermark"))?;
        File::open(dir)?.sync_all()?;
        let data = read_prefix()?;
        ensure!(data.len() as i64 == end);
        Ok((end, hash(&data)))
    })
    .await??;
    sqlx::query(
        "insert into checkpoints(start_byte,end_byte,parent_digest,digest) values ($1,$2,$3,$4)",
    )
    .bind(offset)
    .bind(end)
    .bind(previous)
    .bind(&digest)
    .execute(pool)
    .await?;
    *head = Some((end, digest));
    Ok(())
}
