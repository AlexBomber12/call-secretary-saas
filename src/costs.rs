use super::*;
use serde_json::Value;

pub async fn meter(t: &mut Tx, id: Uuid, provider: &str, v: &Value) -> Result<()> {
    let (Some(event), Some(input), Some(output)) = (
        v["id"].as_str(),
        v["usage"]["input_tokens"].as_i64(),
        v["usage"]["output_tokens"].as_i64(),
    ) else {
        return Ok(());
    };
    if event.is_empty()
        || !(0..=1_000_000_000).contains(&input)
        || !(0..=1_000_000_000).contains(&output)
    {
        return Ok(());
    }
    sqlx::query("insert into metering(id,provider,event,input,output) values($1,$2,$3,$4,$5) on conflict do nothing")
    .bind(id).bind(provider).bind(hash(event)).bind(input).bind(output).execute(&mut **t).await?;
    Ok(())
}
