use anyhow::{Result, bail, ensure};
use base64::{
    Engine,
    engine::general_purpose::{STANDARD, URL_SAFE_NO_PAD},
};
use futures_util::{SinkExt, StreamExt};
use hmac::Mac;
use secretary::{providers::*, *};
use serde_json::{Value as V, json};
use sqlx::{PgPool, Row};
use std::{
    collections::HashMap,
    sync::{Arc, Mutex},
    time::SystemTime,
};
use tokio::{
    io::{AsyncReadExt, AsyncWriteExt},
    net::{TcpListener, TcpStream},
    time::{Duration, Instant, interval, sleep_until, timeout},
};
use tokio_tungstenite::tungstenite::Message;
use uuid::Uuid;
struct Call {
    w: Uuid,
    id: Uuid,
    f: Option<Uuid>,
    at: Instant,
    settings: V,
    approved: Option<String>,
    booking: bool,
    assignment: Uuid,
}
type Pending = Arc<Mutex<HashMap<Uuid, Call>>>;
fn sec(n: u64) -> Duration {
    Duration::from_secs(n)
}
#[tokio::main]
async fn main() -> Result<()> {
    secretary::providers::validate_models()?;
    let p = if sandbox() {
        let p = pool().await?;
        vault::start(&p, true).await?;
        p
    } else {
        runtime::guard()?;
        runtime::key("control")?;
        runtime::connect("cs_voice").await?
    };
    let map: Pending = Default::default();
    let ctl = TcpListener::bind("0.0.0.0:9091").await?;
    let media = TcpListener::bind("0.0.0.0:9092").await?;
    if !sandbox() {
        let health = p.clone();
        tokio::spawn(async move {
            loop {
                let online = runtime::inbound().is_none()
                    || runtime::relay_ready("/models/live.sock", false).await;
                let pulse = if let Some(pin) = runtime::inbound().filter(|r| r.carrier.is_some()) {
                    sqlx::query("update carrier_routes set heartbeat=case when $1 then clock_timestamp() end where pin=$2 and carrier=$3")
                        .bind(online).bind(pin.assignment).bind(&pin.carrier)
                } else {
                    sqlx::query(
                        "update pilot_route set heartbeat=case when $1 then clock_timestamp() end",
                    )
                    .bind(online)
                };
                if pulse.execute(&health).await.is_err() {
                    eprintln!("voice heartbeat unavailable");
                }
                tokio::time::sleep(sec(2)).await;
            }
        });
    }
    let cap = Arc::new(tokio::sync::Semaphore::new(32));
    let mut tick = interval(sec(1));
    #[cfg(unix)]
    let mut terminate = tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())?;
    let shutdown = async {
        #[cfg(unix)]
        tokio::select! { _=terminate.recv()=>{}, _=tokio::signal::ctrl_c()=>{} }
        #[cfg(not(unix))]
        let _ = tokio::signal::ctrl_c().await;
    };
    tokio::pin!(shutdown);
    loop {
        let (socket, control) = tokio::select! {
        _=&mut shutdown=>{
            drop(ctl);
            drop(media);
            // Each handler owns one permit until its terminal transaction returns.
            let _all=timeout(sec(310),cap.acquire_many(32)).await??;
            return Ok(());
        }
        s=ctl.accept()=>(s?.0,true),
        s=media.accept()=>(s?.0,false),
        _=tick.tick()=>{
        map.lock().unwrap().retain(|_,c|c.at.elapsed()<sec(3));
        let _=timeout(sec(1),recover(&p)).await;continue
        }};
        let Ok(permit) = cap.clone().try_acquire_owned() else {
            continue;
        };
        let p = p.clone();
        let map = map.clone();
        tokio::spawn(async move {
            let _permit = permit;
            if control {
                if !matches!(
                    timeout(Duration::from_millis(1200), admit(socket, &p, map)).await,
                    Ok(Ok(()))
                ) {
                    eprintln!("ingress_denial")
                }
            } else if stream(socket, &p, map).await.is_err() {
                eprintln!("stream_closed")
            }
        });
    }
}
async fn admit(mut s: TcpStream, p: &PgPool, map: Pending) -> Result<()> {
    let at = Instant::now();
    let size = s.read_u16().await? as usize;
    ensure!(size <= 2048);
    let mut buf = vec![0; size];
    s.read_exact(&mut buf).await?;
    let (tag, data) = std::str::from_utf8(&buf)?
        .split_once(' ')
        .ok_or(anyhow::anyhow!("bad"))?;
    mac(data)
        .verify_slice(&URL_SAFE_NO_PAD.decode(tag)?)
        .map_err(|_| anyhow::anyhow!("auth"))?;
    let v: V = serde_json::from_str(data)?;
    let id: Uuid = serde_json::from_value(v["id"].clone())?;
    let now = SystemTime::now()
        .duration_since(SystemTime::UNIX_EPOCH)?
        .as_millis() as u64;
    ensure!(now.abs_diff(v["time"].as_u64().unwrap_or_default()) <= 650);
    if v["event"] == true {
        sqlx::query("insert into events select $1,now(),'gateway' where not exists(select from seen where id=$1) on conflict do nothing").bind(id).execute(p).await?;
        s.write_all(b"OK").await?;
        return Ok(());
    }
    let route = v["ingress"].as_str().unwrap_or("");
    ensure!(!route.is_empty() && map.lock().unwrap().len() < 32);
    if !sandbox() {
        ensure!(
            runtime::inbound().is_some() && runtime::relay_ready("/models/live.sock", true).await
        );
    }
    let mut t = p.begin().await?;
    if v["outbound"] == true {
        // Wait for a competing confirmation or the final dispatch fence only
        // before taking the shared admission lock. Revalidate the route below.
        sqlx::query(
            "select pg_advisory_xact_lock(hashtextextended(a.ws::text,0))
            from assignments a join lines l on l.id=a.line where l.ingress=$1 and a.ended is null",
        )
        .bind(route)
        .fetch_one(&mut *t)
        .await?;
    }
    sqlx::query("select pg_advisory_xact_lock(6819)")
        .execute(&mut *t)
        .await?;
    let row=sqlx::query("select a.id,a.ws,a.ver,l.did,l.ingress,case when a.pooled then 'active' else l.state end as state from assignments a join lines l on l.id=a.line and l.ver=a.ver join accounts u on u.ws=a.ws where not u.disabled and a.ended is null and l.ingress=$1 and ((not a.pooled and l.state in ('pending','active')) or ($2 and a.pooled and l.state='outbound')) for update of l").bind(route).bind(v["outbound"] == true).fetch_one(&mut *t).await?;
    ensure!(valid_route(
        route,
        row.get("ingress"),
        row.get("did"),
        v["did"].as_str()
    ));
    if !sandbox() {
        ensure!(v["outbound"] != true && v["reserve"] != true);
        let pin = runtime::inbound().ok_or(anyhow::anyhow!("registration only"))?;
        ensure!(
            route == pin.ingress
                && row.get::<&str, _>("did") == pin.did
                && (pin.carrier.is_some() || row.get::<Uuid, _>("id") == pin.assignment)
                && (row.get::<&str, _>("state") == "active"
                    || (pin.carrier.is_some() && row.get::<&str, _>("state") == "pending"))
        );
        let revision = v["revision"]
            .as_i64()
            .ok_or(anyhow::anyhow!("missing revision"))?;
        // Serialize admission only against withdrawal. Never hold this during media.
        let source = if pin.carrier.is_some() {
            "carrier_routes where carrier=$3 and pin=$2 and recipient=$4 and exists(select from assignments orig join assignments active on active.line=orig.line where orig.id=$2 and active.id=$4)"
        } else {
            "pilot_route where $3::text is null and $4=$2"
        };
        sqlx::query(&format!("select 1 from {source} and enabled and revision=$1 and applied=revision
          and inbound_assignment=$2 and status='registered' and observed>clock_timestamp()-interval '10 seconds'
          and heartbeat>clock_timestamp()-interval '8 seconds' for share"))
          .bind(revision).bind(pin.assignment).bind(&pin.carrier).bind(row.get::<Uuid,_>("id")).fetch_one(&mut *t).await?;
    }
    let w = row.get("ws");
    // Never queue another workspace behind a changing member's privacy receipt.
    ensure!(
        sqlx::query_scalar::<_, bool>(
            "select pg_try_advisory_xact_lock(hashtextextended($1::uuid::text,0))"
        )
        .bind(w)
        .fetch_one(&mut *t)
        .await?
    );
    ensure!(
        sqlx::query_scalar::<_, bool>("select not disabled from accounts where ws=$1")
            .bind(w)
            .fetch_one(&mut *t)
            .await?
    );
    let assignment = row.get("id");
    scope(&mut t, w).await?;
    let reserve_only = v["reserve"] == true;
    ensure!(!reserve_only || v["outbound"] == true);
    if !reserve_only {
        sqlx::query("insert into seen values($1,now())")
            .bind(id)
            .execute(&mut *t)
            .await?;
    }
    let mut c = Call {
        w,
        id,
        f: None,
        at,
        settings: V::Null,
        approved: None,
        booking: false,
        assignment,
    };
    c.approved = if v["outbound"] == true {
        ensure!(sandbox() && row.get::<&str, _>("state") == "active");
        let (question,number,booking):(String,String,bool)=sqlx::query_as("select title,destination,booking from approved_outbound where attempt=$1 and assignment=$2 and line_version=$3")
            .bind(id).bind(assignment).bind(row.get::<i32,_>("ver")).fetch_one(&mut *t).await?;
        if reserve_only {
            ensure!(v["destination"] == number);
        } else {
            ensure!(v["target_hash"] == hash(&number));
        }
        c.booking = booking;
        Some(question)
    } else {
        None
    };
    if row.get::<&str, _>("state") == "active" {
        let (hold, rate) = profiles::reservation(&mut t).await?;
        if c.approved.is_some() && !reserve_only {
            c.f=Some(sqlx::query_scalar("update slots set waiting_answer=false,lease=clock_timestamp()+interval '15 seconds'
                 where id=$1 and waiting_answer and ws=$2 and rate=$3 and hold=$4 and state='active' and lease>clock_timestamp() returning fence")
                 .bind(id).bind(w).bind(&rate).bind(hold).fetch_one(&mut *t).await?);
        } else {
            // The dedicated inbound installation delegates spend enforcement to
            // the provider. Keep the same admission lock, slot count and receipts.
            let ok: bool = if runtime::inbound().is_some_and(|pin| pin.continuous) {
                ensure!(!reserve_only && hold > 0);
                sqlx::query_scalar(
                    "select (select count(*) from budgets where state in ('active','blocked'))
                     < concurrent from admission_policy where singleton",
                )
                .fetch_one(&mut *t)
                .await?
            } else {
                sqlx::query_scalar("select can_admit($1,$2,$3)")
                    .bind(w)
                    .bind(hold)
                    .bind(reserve_only)
                    .fetch_one(&mut *t)
                    .await?
            };
            ensure!(ok);
            c.f = Some(
                sqlx::query_scalar(
                    "insert into slots(id,ws,hold,rate,waiting_answer,media_started,price_book,initial_hold) values($1,$2,$3,$4,$5,false,$6,$3) returning fence",
                )
                .bind(id)
                .bind(w)
                .bind(hold)
                .bind(rate)
                .bind(reserve_only)
                .bind(runtime::inbound().filter(|pin| pin.carrier.is_some()).map(|_| "openai-standard-2026-12"))
                .fetch_one(&mut *t)
                .await?,
            );
        }
        if reserve_only {
            ensure!(
                sqlx::query_scalar::<_, bool>("select settings->>'enabled'='true' from assistants")
                    .fetch_one(&mut *t)
                    .await?
            );
            t.commit().await?;
            s.write_all(digest(&format!("reserved/{data}")).as_bytes())
                .await?;
            return Ok(());
        }
        let caller = v["caller"].as_str().filter(|n| {
            c.approved.is_none()
                && (8..=16).contains(&n.len())
                && n.starts_with('+')
                && !n.starts_with("+0")
                && n[1..].bytes().all(|b| b.is_ascii_digit())
        });
        c.settings=sqlx::query_scalar("insert into calls(ws,id,assignment,ver,settings,binding,caller) select ws,$1,$2,$3,settings||jsonb_build_object('version',v),(select id from bindings where confirmed and revoked is null),$4 from assistants where settings->>'enabled'='true' returning settings").bind(id).bind(assignment).bind(row.get::<i32,_>("ver")).bind(caller).fetch_one(&mut *t).await?;
    }
    if c.f.is_none() {
        ensure!(row.get::<&str, _>("state") == "pending");
    } else if let Some(pin) = runtime::inbound().filter(|pin| pin.carrier.is_some()) {
        let inserted=sqlx::query("insert into pilot_reports(id,assignment,profile) select $1,pin,profile from carrier_routes where pin=$2 and recipient=$3 and enabled")
         .bind(id).bind(pin.assignment).bind(assignment).execute(&mut *t).await?;
        ensure!(inserted.rows_affected() == 1);
    } else if runtime::inbound().is_some() {
        sqlx::query("insert into pilot_reports(id,assignment) values($1,$2)")
            .bind(id)
            .bind(assignment)
            .execute(&mut *t)
            .await?;
    }
    ensure!(
        SystemTime::now()
            .duration_since(SystemTime::UNIX_EPOCH)?
            .as_millis()
            .abs_diff(v["time"].as_u64().unwrap_or_default() as u128)
            < 650
    );
    // Keep only the resolved language in the ephemeral voice session.
    // The stored language remains the member's fallback and summary is independent.
    if let Some(lang) = v["language_prefix"].as_str().and_then(language::opening) {
        c.settings["language"] = V::from(lang);
    }
    t.commit().await?;
    map.lock().unwrap().insert(id, c);
    s.write_all(b"OK").await?;
    Ok(())
}
async fn stream(mut s: TcpStream, p: &PgPool, map: Pending) -> Result<()> {
    let (k, data) = timeout(sec(3), frame(&mut s)).await??;
    ensure!(k == 1);
    let id = Uuid::from_slice(&data)?;
    let c = map
        .lock()
        .unwrap()
        .remove(&id)
        .ok_or(anyhow::anyhow!("metadata"))?;
    ensure!(c.at.elapsed() < sec(3));
    if c.f.is_none() {
        return timeout(sec(30), verify(&mut s, p, &c)).await?;
    }
    // Claim exactly once before opening an upstream connection. Recovery
    // can release a never-opened slot only if it wins this same row lock.
    ensure!(
        timeout(
            sec(1),
            sqlx::query(
                "update slots set media_started=true
        where id=$1 and ws=$2 and fence=$3 and state='active' and not media_started
        and not waiting_answer and lease>clock_timestamp()"
            )
            .bind(id)
            .bind(c.w)
            .bind(c.f)
            .execute(p)
        )
        .await??
        .rows_affected()
            == 1
    );
    let mut deadline = c.at + sec(10);
    let mut renew = interval(sec(3));
    let mut future = Box::pin(media(s, p, &c));
    let outcome = loop {
        tokio::select! {
        biased;
        _=sleep_until(deadline)=>return Ok(()),
        _=sleep_until(c.at+sec(300))=>break "partial",
        _=renew.tick()=>{
        let at=Instant::now();
        let q=sqlx::query("update slots set lease=clock_timestamp()+interval '15 seconds' where id=$1 and fence=$2 and state='active' and lease>clock_timestamp() and exists(select from assignments a join lines l on l.id=a.line where a.id=$3 and a.ended is null and l.ver=a.ver and ((not a.pooled and l.state='active') or (a.pooled and l.state='outbound')) and exists(select from accounts u where u.ws=a.ws and not u.disabled))").bind(id).bind(c.f).bind(c.assignment).execute(p);
        match timeout(Duration::from_millis(800),q).await{
        Ok(Ok(r)) if r.rows_affected()==1 && Instant::now()<deadline=>deadline=at+sec(10),
        Ok(Ok(_))=>break "interrupted",
        _=>{}
        }
        }
        r=&mut future=>break if matches!(r,Ok(true)){"complete"}else{"partial"}
        }
    };
    drop(future);
    finish(p, &c, outcome).await
}
async fn verify(s: &mut TcpStream, p: &PgPool, c: &Call) -> Result<()> {
    let mut digits = String::new();
    loop {
        let (k, b) = frame(s).await?;
        match k {
            0 => return Ok(()),
            3 if b.len() == 1 && b[0].is_ascii_digit() => digits.push(b[0] as char),
            _ => continue,
        }
        if digits.len() == 6 {
            let mut t = p.begin().await?;
            scope(&mut t, c.w).await?;
            let verified=sqlx::query_scalar::<_,Option<Uuid>>("update challenges set attempts=attempts-1,verified=case when digest=$1 then $2 end where assignment=$3 and attempts>0 and verified is null and expires>now() and exists(select from assignments where id=$3 and ended is null) returning verified").bind(verification_digest(c.w,&digits)?).bind(c.id).bind(c.assignment).fetch_optional(&mut *t).await?;
            t.commit().await?;
            digits.clear();
            if verified.flatten().is_some() {
                return Ok(());
            }
        }
    }
}
// app_audiosocket closes TCP directly on channel hangup. Only EOF at a
// frame boundary is a clean transport close. Truncation/reset is partial.
async fn next_frame(r: &mut tokio::net::tcp::OwnedReadHalf) -> Result<(u8, Vec<u8>)> {
    if r.peek(&mut [0]).await? == 0 {
        return Ok((0, vec![]));
    }
    frame(r).await
}
#[derive(Default)]
struct Transcript {
    live_before: Option<playback::LiveBoundary>,
    assistant_before: Option<String>,
    seq: i32,
    bytes: usize,
}

impl Transcript {
    async fn live(
        &mut self,
        p: &PgPool,
        c: &Call,
        audio: &playback::Playback,
        text: &str,
    ) -> Result<()> {
        self.assistant_before = self
            .live_before
            .take()
            .filter(|q| audio.written(q))
            .map(|q| q.text);
        utterance(p, c, self, text).await
    }
}
async fn utterance(p: &PgPool, c: &Call, transcript: &mut Transcript, text: &str) -> Result<()> {
    // Preserve the original aggregate input budget across shorter turns.
    ensure!(!text.trim().is_empty() && text.len() <= 4096);
    transcript.bytes += text.len();
    transcript.seq += 1;
    ensure!(transcript.bytes <= 32 * 4096 && transcript.seq <= 512);
    let seq = &transcript.seq;
    let mut t = p.begin().await?;
    scope(&mut t, c.w).await?;
    ensure!(sqlx::query("insert into utterances(ws,id,seq,body,assistant_before) select ws,id,$3,$4,$5 from slots where id=$1 and fence=$2 and lease>clock_timestamp() and state='active' for update").bind(c.id).bind(c.f).bind(*seq).bind(text).bind(transcript.assistant_before.take()).execute(&mut *t).await?.rows_affected()==1);
    t.commit().await?;
    Ok(())
}
async fn media(s: TcpStream, p: &PgPool, c: &Call) -> Result<bool> {
    let (r, mut w) = s.into_split();
    let result = conversation(r, &mut w, p, c).await;
    if result.is_err() {
        // This runs inside the existing lease and call deadlines. A dead socket
        // or a killed process cannot guarantee playback.
        let pcm: &[u8] = match c.settings["language"].as_str() {
            Some("ru") => include_bytes!("../fallback/ru.sln"),
            Some("it") => include_bytes!("../fallback/it.sln"),
            _ => include_bytes!("../fallback/en.sln"),
        };
        let _ = timeout(sec(4), play_notice(&mut w, pcm)).await;
    }
    result
}
async fn play_notice(w: &mut tokio::net::tcp::OwnedWriteHalf, pcm: &[u8]) -> Result<()> {
    let mut pace = interval(Duration::from_millis(20));
    pace.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Delay);
    for frame in pcm.chunks(320) {
        pace.tick().await;
        let mut packet = [0u8; 323];
        packet[..3].copy_from_slice(&[16, 1, 64]);
        packet[3..3 + frame.len()].copy_from_slice(frame);
        w.write_all(&packet).await?;
    }
    Ok(())
}
/// Account for time already given to upstream VAD while forwarding digital
/// silence. Never classify low-volume speech by amplitude or shorten a known turn.
#[derive(Default)]
struct AudioTail {
    silent_since: Option<Instant>,
    zero_bytes: u64,
}

impl AudioTail {
    fn sent(&mut self, pcm: &[u8], now: Instant) {
        if pcm.iter().any(|&byte| byte != 0) {
            self.silent_since = None;
            self.zero_bytes = 0;
        } else {
            self.silent_since.get_or_insert(now);
            self.zero_bytes += pcm.len() as u64;
        }
    }

    fn deadline(&self, now: Instant, outstanding: bool) -> Instant {
        let start = if outstanding {
            now
        } else {
            self.silent_since.unwrap_or(now)
        };
        // 8 kHz mono signed PCM16. Missing packets do not buy silence.
        let credit = (now - start).min(Duration::from_millis(self.zero_bytes / 16));
        now + Duration::from_millis(300).saturating_sub(credit)
    }
}

async fn conversation(
    mut r: tokio::net::tcp::OwnedReadHalf,
    w: &mut tokio::net::tcp::OwnedWriteHalf,
    p: &PgPool,
    c: &Call,
) -> Result<bool> {
    let probe = voice_profile::Profile::probe()?;
    let profile = if sandbox() {
        probe.unwrap_or(voice_profile::Profile::Realtime)
    } else {
        configured_profile()?
    };
    let mut responses = voice_profile::Responses::default();
    let mut fragments = voice_profile::Fragments::default();
    let mut delegations = voice_profile::Delegations::default();
    // Wait only for the Live close receipt. No new audio is sent during drain.
    let live_drain = sec(8);
    // Realtime may finish metering the last response after the handset hangs up.
    // The settle branch still exits early once all expected events have arrived.
    let realtime_drain = sec(6);
    let mut closing = false;
    let mut final_by = Instant::now() + sec(305);
    let mut ws = timeout(sec(3), realtime(c.id, p, probe)).await??;
    let start = match probe {
        Some(model) => model.start(&c.settings, c.approved.as_deref()),
        None if profile.live() => profile.owner_start(&c.settings, c.approved.as_deref()),
        None => session(&c.settings, c.approved.as_deref()),
    };
    let mut start = start;
    if c.booking {
        authorize_booking(&mut start)?;
    }
    if std::env::var_os("CS_PRECALL_PROBE").is_some() {
        ensure!(probe == Some(voice_profile::Profile::Live12));
        ensure!(std::env::var("CS_PRECALL_PROBE").as_deref() == Ok("1"));
        let raw = tokio::fs::read("/run/preparation.json").await?;
        ensure!(raw.len() <= 16384);
        secretary::providers::apply_preparation(
            &mut start,
            c.approved.as_deref(),
            &serde_json::from_slice(&raw)?,
        )?;
    }
    let setting = std::env::var("CS_INITIATIVE");
    let mut native = voice_profile::Native::default();
    let delegated = setting.as_deref() == Ok("N");
    let context = match setting.as_deref() {
        Ok("instruction-medium" | "instruction-low") => Some(false),
        Ok("quiet-medium" | "quiet-low") => Some(true),
        _ => None,
    };
    let medium = matches!(
        setting.as_deref(),
        Ok("M" | "instruction-medium" | "quiet-medium")
    );
    let checking = context.is_some() || medium || setting.as_deref() == Ok("Q");
    match setting.as_deref() {
        Ok("M" | "B" | "G" | "Q" | "N") if probe != Some(voice_profile::Profile::Live12) => {
            anyhow::bail!("Live probe required")
        }
        _ if context.is_some() && probe == Some(voice_profile::Profile::Live12) => {
            if medium {
                start["session"]["speech_eagerness"] = json!("medium");
            }
        }
        Ok("M") => start["session"]["speech_eagerness"] = json!("medium"),
        Ok("N") => voice_profile::Native::configure(&mut start)?,
        Ok("B") => secretary::providers::initiative_variant(&mut start)?,
        Ok("G") => {
            secretary::providers::GoalSource::from_brief(c.approved.as_deref()).apply(&mut start)?
        }
        Ok("A" | "Q") | Err(std::env::VarError::NotPresent) => (),
        _ => anyhow::bail!("invalid initiative variant"),
    }
    ws.send(Message::text(start.to_string())).await?;
    let mut questions = std::collections::HashMap::new();
    if probe.is_none() && !profile.live() {
        ws.send(Message::text(r#"{"type":"response.create"}"#))
            .await?;
    }

    let mut read = Box::pin(next_frame(&mut r));
    let mut audio = playback::Playback::default();
    let mut clock = interval(Duration::from_millis(20));
    clock.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Delay);
    let mut transcript = Transcript::default();
    let mut asked = false;
    let mut saying_goodbye = false;
    let mut last_blank = false;
    let mut settle_by = final_by;
    let mut tail = AudioTail::default();
    let mut flushed = false;
    let mut prompt: &[u8] = &[];
    let (check_in, goodbye): (&[u8], &[u8]) = match c.settings["language"].as_str() {
        Some("it") => (
            include_bytes!("../fallback/ask-it.sln"),
            include_bytes!("../fallback/bye-it.sln"),
        ),
        Some("ru") => (
            include_bytes!("../fallback/ask-ru.sln"),
            include_bytes!("../fallback/bye-ru.sln"),
        ),
        _ => (
            include_bytes!("../fallback/ask-en.sln"),
            include_bytes!("../fallback/bye-en.sln"),
        ),
    };
    let mut speaking: Option<String> = None;
    let mut booking_order = std::collections::VecDeque::new();
    let mut pending = std::collections::HashSet::<String>::new();
    let mut idle = Instant::now();
    let mut ready = false;
    loop {
        tokio::select! {
        _=sleep_until(idle+sec(if speaking.is_some() {90} else if asked {9} else {20})),if !closing && prompt.is_empty() && !audio.ready()=>{
            if speaking.is_some() || !pending.is_empty() {bail!("stalled ASR");}
            // A silent line has no message to confirm. Drain the provider without
            // extending the idle cap with the post-message check-in.
            if transcript.seq == 0 && !fragments.has_input() {
                closing=true;
                if profile.live() {
                    ensure!(ready);
                    timeout(sec(1),ws.send(Message::text(r#"{"type":"session.close"}"#))).await??;
                    final_by=Instant::now()+live_drain;
                } else {
                    settle_by=Instant::now();
                    final_by=Instant::now()+realtime_drain;
                }
                continue;
            }
            if !asked {
                asked=true;
                prompt=check_in;
                continue;
            }
            // A normal idle close is not an upstream failure.
            saying_goodbye=true;
            prompt=goodbye;
        }
        _=clock.tick(),if !closing && (!prompt.is_empty() || audio.ready())=>{
            if !prompt.is_empty(){
            let n=prompt.len().min(320);
            let mut packet=[0u8;323];
            packet[..3].copy_from_slice(&[16,1,64]);
            packet[3..3+n].copy_from_slice(&prompt[..n]);
            timeout(Duration::from_millis(200),w.write_all(&packet)).await??;
            prompt=&prompt[n..];
            idle=Instant::now();
            if saying_goodbye && prompt.is_empty(){
                closing=true;
                if profile.live(){
                    timeout(sec(1),ws.send(Message::text(r#"{"type":"session.close"}"#))).await??;
                    final_by=Instant::now()+live_drain;
                } else {
                    settle_by=Instant::now()+Duration::from_millis(300);
                    final_by=Instant::now()+realtime_drain;
                }
            }
            continue;
            }
        let Some(packet)=audio.packet() else {continue};
        timeout(Duration::from_millis(200),w.write_all(&packet)).await??;
        if speaking.is_none() { idle=Instant::now(); }
        }
        // The last append may still be in flight when the phone closes.
        // Allow VAD to auto-commit first, then flush open speech exactly once.
        _=sleep_until(settle_by),if closing && !profile.live() && ((pending.is_empty() && !responses.awaiting_usage()) || (!pending.is_empty() && speaking.is_some() && !flushed))=>{
            if pending.is_empty(){
                if probe.is_some(){responses.finish()?;}
                return Ok(transcript.seq>0 && !last_blank && Instant::now()<final_by);
            }
            flushed=true;
            tokio::time::timeout_at(final_by,ws.send(Message::text(r#"{"type":"input_audio_buffer.commit"}"#))).await??;
        }
        // An incomplete transcript should not monopolize capacity for the
        // longer billing grace period when no response usage is outstanding.
        _=sleep_until(final_by - realtime_drain + sec(2)),if closing && !profile.live() && !pending.is_empty() && !responses.awaiting_usage()=>{
            return Ok(false);
        }
        _=sleep_until(final_by),if closing=>{
            if profile.live(){bail!("missing final usage");}
            return Ok(false);
        }
        next=&mut read,if !closing=>{
        drop(read);
        let (k,b)=match next{Ok(x)=>x,Err(e)=>return Err(e)};
        read=Box::pin(next_frame(&mut r));
        if k==0{
            if !profile.live(){
                closing=true;
                settle_by=tail.deadline(Instant::now(), !pending.is_empty());
                final_by=Instant::now()+realtime_drain;
                continue;
            }
            ensure!(ready);
            timeout(sec(1),ws.send(Message::text(r#"{"type":"session.close"}"#))).await??;
            closing=true;
            // Keep the last write position for the final input fragment.
            // The closing guard disables all further playback.
            final_by=Instant::now()+live_drain;
            continue;
        }
        if k==16 && ready{
        let msg=json!({"type":profile.append(),"audio":STANDARD.encode(resample(&b,true))});
        timeout(sec(1),ws.send(Message::text(msg.to_string()))).await??;
        tail.sent(&b,Instant::now());
        }
        }
        msg=ws.next()=>{
        let m=msg.ok_or(anyhow::anyhow!("closed"))??;
        ensure!(m.len()<131072);
        let v:V=serde_json::from_str(m.to_text()?)?;
        match v["type"].as_str().unwrap_or_default(){
        kind if (kind=="session.started" && profile.live()) ||
                (kind=="session.updated" && !profile.live() && !closing)=>{
           if profile.live(){fragments.start_timed(profile,&v,medium)?;}
           if !ready {
              let remote=v["session"]["id"].as_str().ok_or(anyhow::anyhow!("missing provider session"))?;
              ensure!(!remote.is_empty() && remote.len()<=256);
              ensure!(sqlx::query("update slots set session_tag=encode(sha256(convert_to($1,'UTF8')),'hex') where id=$2 and fence=$3 and state='active' and lease>clock_timestamp() and session_tag is null")
                .bind(remote).bind(c.id).bind(c.f).execute(p).await?.rows_affected()==1);
           }
           if !profile.live() && probe.is_some(){ensure!(!ready);profile.identity(&v)?;responses.ready()?;ws.send(Message::text(r#"{"type":"response.create"}"#)).await?;}
           ready=true;
        },
        "input_audio_buffer.speech_started" if !closing || !profile.live()=>{
           let item=v["item_id"].as_str().unwrap_or_default();
           ensure!(item.len()<=256);
           responses.interrupt();
           asked=false;
           saying_goodbye=false;
           prompt=&[];
           speaking=Some(item.to_owned());
           if pending.insert(item.to_owned()) && c.booking { booking_order.push_back(item.to_owned()); }
           ensure!(pending.len()<=64);
           idle=Instant::now();
           if closing {continue;}
           if let Some(q)=audio.take_spoken(){questions.insert(item.to_owned(),q);}
           for cut in audio.interrupt(){
             timeout(sec(1),ws.send(Message::text(cut.to_string()))).await??;
           }
           ensure!(audio.within_limit());
        },
        "input_audio_buffer.committed" if !profile.live()=>{
          let item=v["item_id"].as_str().ok_or(anyhow::anyhow!("missing item"))?;
          ensure!(!item.is_empty() && item.len()<=256);
          if speaking.as_deref()==Some(item){speaking=None;}
          if pending.insert(item.to_owned()) && c.booking { booking_order.push_back(item.to_owned()); }
          ensure!(pending.len()<=64);
        },
        "input_audio_buffer.speech_stopped"=>{
          let item=v["item_id"].as_str().unwrap_or_default();
          if speaking.as_deref()==Some(item){idle=Instant::now();speaking=None;}
        },
        "response.output_audio.done"=>audio.end(&v),
        kind @ ("response.output_audio_transcript.delta"|"session.output_transcript.delta") if ready && !closing=>{
            ensure!(profile.live()==kind.starts_with("session."));
            if let Some(delta)=v["delta"].as_str(){audio.caption(&v,delta,profile.live());}
        }
        "response.created" if probe.is_some() && !profile.live()=>responses.created(&v["response"])?,
        "response.done"=>{
        ensure!(!profile.live());
        if probe.is_some(){responses.done(&v["response"])?;}
        tokio::time::timeout_at(final_by,async {
        let mut t=p.begin().await?;
        sqlx::query("select id from slots where id=$1 and fence=$2 and state='active' and lease>clock_timestamp() for update").bind(c.id).bind(c.f).fetch_one(&mut *t).await?;
        costs::meter(&mut t,c.id,"realtime",&v["response"]).await?;
        t.commit().await?;
        Ok::<(),anyhow::Error>(())
        }).await??;
        }
        kind @ ("response.output_audio.delta"|"session.output_audio.delta")=>{
        ensure!(profile.live()==kind.starts_with("session.") && ((probe.is_none() && !profile.live())||ready));
        if closing {continue;}

        asked=false;
           saying_goodbye=false;
        prompt=&[];
        let pcm=STANDARD.decode(v["delta"].as_str().unwrap_or_default())?;
        audio.push(&v,&pcm,profile.live())?;
        }
        "conversation.item.input_audio_transcription.completed"=>{
        ensure!(!profile.live());
        if probe.is_some(){responses.transcript()?;}
        let item=v["item_id"].as_str().unwrap_or_default();
        // Never allow late recognition of an earlier assent to override a correction.
        if c.booking {ensure!(booking_order.pop_front().as_deref()==Some(item));}
        pending.remove(item);
        if speaking.as_deref()==Some(item){speaking=None;}
        if speaking.is_none(){idle=Instant::now();}
        let text=v["transcript"].as_str().ok_or(anyhow::anyhow!("bad transcript"))?;
        transcript.assistant_before=questions.remove(item);
        last_blank=text.trim().is_empty();
        if !last_blank{
            asked=false;
            saying_goodbye=false;
            prompt=&[];
            tokio::time::timeout_at(final_by,utterance(p,c,&mut transcript,text)).await??;
        }
        }
        "session.input_transcript.delta" if profile.live() && ready=>{
          idle=Instant::now();
          asked=false;
          saying_goodbye=false;
          prompt=&[];
          let new_turn=fragments.new_turn(&v);
          if let Some(text)=fragments.push(&v)? {transcript.live(p,c,&audio,&text).await?;}
          // Backchannels inside a caller sentence are not new questions.
          let preceding=audio.live_input(new_turn,v["delta"].as_str().unwrap_or_default());
          if new_turn{transcript.live_before=preceding;}
        }
        "session.closed"=>{
          ensure!(closing);
          let seconds=fragments.closed(&v)?;
          let mut tx=p.begin().await?;
          scope(&mut tx,c.w).await?;
          let result=sqlx::query("insert into live_receipts(id,model,active_ms) select id,$4,$5 from slots where id=$1 and ws=$2 and fence=$3 and state='active' and lease>clock_timestamp() for update")
              .bind(c.id).bind(c.w).bind(c.f).bind(profile.name()).bind((seconds*1000.).ceil() as i32)
              .execute(&mut *tx).await?;
          ensure!(result.rows_affected()==1);
          tx.commit().await?;
          delegations.finish()?;
          native.finish()?;
          if let Some(text)=fragments.flush(){transcript.live(p,c,&audio,&text).await?;}
          return Ok(transcript.seq>0)
        }
        "session.delegation.created" | "response.event" if delegated && ready=>{
           native.accept(&v)?;
        },
        "local.sufficiency" if checking && ready && !closing=>{
           let gap=v["gap"].as_str().unwrap_or_default();
           let hint=match context {
               Some(quiet)=>delegations.context(gap,quiet)?,
               None=>delegations.hint(gap)?,
           };
           timeout(sec(1),ws.send(Message::text(hint.to_string()))).await??;
        },
        "session.delegation.created" if profile.live() && ready && !closing=>{
           let refusal=delegations.decline(&v)?;
           timeout(sec(1),ws.send(Message::text(refusal.to_string()))).await??;
        },
        "session.thinking.appended" | "session.instructions.appended" if profile.live()=>delegations.ack(&v)?,
        kind if profile.live() && (kind.starts_with("session.delegation") || kind.starts_with("response."))=>bail!("unexpected delegation"),
        "error"=>bail!("upstream"),_=>{}
        }
        }
        }
    }
}
async fn finish(p: &PgPool, c: &Call, outcome: &str) -> Result<()> {
    let mut t = p.begin().await?;
    scope(&mut t, c.w).await?;
    // One database round trip after scoping. No job or usage can escape a
    // lost fence, and a missing live call rolls back the slot update.
    let queued = sqlx::query(
        "with released as (
            update slots set state='closed'
            where id=$1 and fence=$2 and ws=$3 and state='active' and lease>clock_timestamp()
            returning ws,id,rate,hold
         ), ended as (
            update calls c set ended=now(),outcome=$4 from released r
            where c.ws=r.ws and c.id=r.id and c.ended is null returning c.ws,c.id
         ), charged as (
            insert into usage_events select id,rate,hold from released on conflict do nothing
         )
         insert into jobs(ws,id) select ws,id from ended",
    )
    .bind(c.id)
    .bind(c.f)
    .bind(c.w)
    .bind(outcome)
    .execute(&mut *t)
    .await?;
    ensure!(queued.rows_affected() == 1);
    t.commit().await?;
    Ok(())
}
async fn recover(p: &PgPool) -> Result<()> {
    let mut t = p.begin().await?;
    let r=sqlx::query("update slots set state='blocked',fence=gen_random_uuid() where id=(select id from slots where state='active' and lease<now() order by lease limit 1 for update skip locked) and state='active' and lease<now() returning id,ws,media_started").fetch_optional(&mut *t).await?;
    if let Some(r) = r {
        let w = r.get("ws");
        scope(&mut t, w).await?;
        let changed = sqlx::query(
            "update calls set ended=now(),outcome='interrupted' where id=$1 and ended is null",
        )
        .bind(r.get::<Uuid, _>("id"))
        .execute(&mut *t)
        .await?;
        if changed.rows_affected() == 0 {
            // Expired pre-dial reservation. No accepted media or summary to recover.
            // Retain the hold for reconciliation and never re-submit the command.
            sqlx::query("update slots set state='closed' where id=$1 and state='blocked' and waiting_answer and not exists(select from seen where id=$1)")
                .bind(r.get::<Uuid,_>("id")).execute(&mut *t).await?;
            return Ok(t.commit().await?);
        }
        if !r.get::<bool, _>("media_started") {
            sqlx::query("update slots set state='closed',hold=0 where id=$1 and ws=$2 and state='blocked' and not media_started")
                .bind(r.get::<Uuid,_>("id")).bind(w).execute(&mut *t).await?;
        }
        sqlx::query("insert into jobs(ws,id) values($1,$2) on conflict do nothing")
            .bind(w)
            .bind(r.get::<Uuid, _>("id"))
            .execute(&mut *t)
            .await?;
    }
    t.commit().await?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_observed_digital_silence_counts_towards_settling() {
        let start = Instant::now();
        let mut tail = AudioTail::default();
        let at = |ms| start + Duration::from_millis(ms);
        assert_eq!(tail.deadline(start, false), at(300));
        tail.sent(&[0; 320], start);
        assert_eq!(tail.deadline(at(350), false), at(630));
        let mut tail = AudioTail::default();
        for n in 0..=10 {
            tail.sent(&[0; 320], at(n * 20));
        }
        assert_eq!(tail.deadline(at(200), false), at(300));
        for n in 11..=19 {
            tail.sent(&[0; 320], at(n * 20));
        }
        assert_eq!(tail.deadline(at(400), false), at(400));
        assert_eq!(tail.deadline(at(400), true), at(700));
        tail.sent(&[1, 0], at(401));
        assert_eq!(tail.deadline(at(402), false), at(702));
    }
}
