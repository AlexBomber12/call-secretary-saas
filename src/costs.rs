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
    let details = &v["usage"]["input_tokens_details"];
    let model = v["model"].as_str().filter(|s| *s == "gpt-6.3-astra");
    let cached = details["cached_tokens"].as_i64();
    let written = details["cache_write_tokens"].as_i64();
    sqlx::query("insert into metering(id,provider,event,input,output,model,cached,written) values($1,$2,$3,$4,$5,$6,$7,$8) on conflict do nothing")
    .bind(id).bind(provider).bind(hash(event)).bind(input).bind(output).bind(model).bind(cached).bind(written).execute(&mut **t).await?;
    Ok(())
}
