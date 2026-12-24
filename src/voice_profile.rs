//! OpenAI wire profiles. Release uses the workspace voice. Comparisons pin a common voice.
use anyhow::{Result, bail, ensure};
use serde_json::{Value as V, json};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Profile {
    Live11,
    Live12,
    Realtime,
    Mini,
}

impl Profile {
    pub fn parse(name: &str) -> Result<Self> {
        Ok(match name {
            "gpt-live-1.1" => Self::Live11,
            "gpt-live-1.2" => Self::Live12,
            "gpt-realtime-2.1" => Self::Realtime,
            "gpt-realtime-2.1-mini" => Self::Mini,
            _ => bail!("unknown voice profile"),
        })
    }
    pub fn probe() -> Result<Option<Self>> {
        let Some(name) = std::env::var_os("VOICE_BENCH_MODEL") else {
            return Ok(None);
        };
        ensure!(
            crate::sandbox()
                && std::env::var("VOICE_PROBE").as_deref() == Ok("1")
                && std::env::var("MODE").as_deref() == Ok("synthetic")
        );
        Ok(Some(Self::parse(name.to_str().unwrap_or_default())?))
    }
    pub fn name(self) -> &'static str {
        match self {
            Self::Live11 => "gpt-live-1.1",
            Self::Live12 => "gpt-live-1.2",
            Self::Realtime => "gpt-realtime-2.1",
            Self::Mini => "gpt-realtime-2.1-mini",
        }
    }
    pub fn live(self) -> bool {
        matches!(self, Self::Live11 | Self::Live12)
    }
    pub fn identity(self, event: &V) -> Result<&str> {
        let session = &event["session"];
        let id = session["id"].as_str().unwrap_or_default();
        ensure!(!id.is_empty() && id.len() <= 256 && session["model"] == self.name());
        Ok(id)
    }
    pub fn path(self) -> String {
        if self.live() {
            "/v1/live/sessions".into()
        } else {
            format!("/v1/realtime?model={}", self.name())
        }
    }
    pub fn owner_start(self, settings: &V, approved: Option<&str>) -> V {
        let mut start = self.start(settings, approved);
        start["session"]["audio"]["output"]["voice"] = settings["voice"].clone();
        start
    }
    pub fn start(self, settings: &V, approved: Option<&str>) -> V {
        let mut config = crate::providers::session(settings, approved);
        // Keep the comparison voice constant across candidates.
        config["session"]["audio"]["output"]["voice"] = json!("marin");
        if !self.live() {
            config["session"]["audio"]["input"]["transcription"]["model"] = json!("gpt-transcribe");
            return config;
        }
        let mut start = json!({"type":"session.start","session":{"model":self.name(),
   "instructions":config["session"]["instructions"], "store":false,
   "input":[{"type":"message","role":"developer","content":[{"type":"input_text",
   "text":"Begin now with the required disclosure and opening in the instructed language."}]}],
   "audio":{"format":{"type":"audio/pcm","rate":24000},"output":{"voice":"marin"}},
   "delegation":{"type":"client"}}});
        if self == Self::Live12 {
            start["session"]["speech_eagerness"] = json!("low");
        }
        start
    }
    pub fn append(self) -> &'static str {
        if self.live() {
            "session.input_audio.append"
        } else {
            "input_audio_buffer.append"
        }
    }
}

#[derive(Default)]
pub struct Fragments {
    id: String,
    model: String,
    text: String,
    end: u64,
}
impl Fragments {
    pub fn started(&mut self, profile: Profile, event: &V) -> Result<()> {
        self.start_timed(profile, event, false)
    }
    pub fn start_timed(&mut self, profile: Profile, event: &V, medium: bool) -> Result<()> {
        ensure!(profile.live() && self.id.is_empty());
        if profile == Profile::Live12 {
            ensure!(
                event["session"]["speech_eagerness"] == if medium { "medium" } else { "low" },
                "unconfirmed Live reply timing"
            );
        }
        self.id = profile.identity(event)?.to_owned();
        self.model = profile.name().into();
        Ok(())
    }
    pub fn has_input(&self) -> bool {
        !self.text.trim().is_empty()
    }
    pub fn new_turn(&self, event: &V) -> bool {
        self.text.is_empty()
            || event["start_ms"]
                .as_u64()
                .is_some_and(|a| a > self.end + 700)
    }
    pub fn push(&mut self, event: &V) -> Result<Option<String>> {
        let (Some(a), Some(b), Some(delta)) = (
            event["start_ms"].as_u64(),
            event["end_ms"].as_u64(),
            event["delta"].as_str(),
        ) else {
            bail!("invalid transcript")
        };
        ensure!(
            !self.id.is_empty() && a <= b && b <= 305000 && b >= self.end && delta.len() <= 4096
        );
        // Live has no turn IDs. Preserve fragments and split only on a timeline gap.
        let previous = if self.new_turn(event) {
            self.flush()
        } else {
            None
        };
        ensure!(self.text.len() + delta.len() <= 4096);
        self.text.push_str(delta);
        self.end = b;
        Ok(previous)
    }
    pub fn flush(&mut self) -> Option<String> {
        let text = std::mem::take(&mut self.text);
        (!text.trim().is_empty()).then_some(text)
    }
    pub fn closed(&self, event: &V) -> Result<f64> {
        ensure!(
            !self.id.is_empty()
                && event["session"]["id"] == self.id
                && event["session"]["model"] == self.model
                && event["reason"] == "close_requested"
        );
        let usage = &event["usage"];
        // The pilot never issues pause commands. Some Live receipts only give total seconds.
        if usage.get("active_seconds").is_none() && usage.get("paused_seconds").is_none() {
            let Some(total) = usage["seconds"].as_f64() else {
                bail!("missing duration")
            };
            ensure!(total > 0.0 && total <= 305.0);
            return Ok(total);
        }
        let (Some(total), Some(active), Some(paused)) = (
            usage["seconds"].as_f64(),
            usage["active_seconds"].as_f64(),
            usage["paused_seconds"].as_f64(),
        ) else {
            bail!("missing duration")
        };
        ensure!(
            total <= 305.0
                && active > 0.0
                && paused >= 0.0
                && (total - active - paused).abs() < 0.01
        );
        Ok(active)
    }
}

/// Native responses are provider-managed. Never re-inject backend output or
/// execute requested work. A call with zero delegations is a valid observation.
#[derive(Default)]
pub struct Native {
    requests: std::collections::HashMap<String, (String, bool)>,
}
impl Native {
    pub fn configure(start: &mut V) -> Result<()> {
        let session = &mut start["session"];
        ensure!(
            session["model"] == Profile::Live12.name()
                && session["delegation"] == json!({"type":"client"})
        );
        let config: V = serde_json::from_str(include_str!("native.json"))?;
        let policy = session["instructions"]
            .as_str()
            .ok_or_else(|| anyhow::anyhow!("missing policy"))?;
        ensure!(policy.contains("Assistant name "));
        session["instructions"] = json!(policy.replacen(
            "Assistant name ",
            &format!("{} Assistant name ", config["cue"].as_str().unwrap()),
            1
        ));
        session["delegation"] = config["delegation"].clone();
        Ok(())
    }
    pub fn accept(&mut self, v: &V) -> Result<()> {
        if v["type"] == "session.delegation.created" {
            let d = &v["delegation"];
            let id = d["id"].as_str().unwrap_or_default();
            let rid = d["response_id"].as_str().unwrap_or_default();
            ensure!(d["target"] == "responses" && self.requests.len() < 4);
            for k in [id, rid] {
                ensure!((1..=256).contains(&k.len()) && k.bytes().all(|c| c.is_ascii_graphic()));
            }
            ensure!(
                !self.requests.contains_key(id) && !self.requests.values().any(|(r, _)| r == rid)
            );
            self.requests.insert(id.into(), (rid.into(), false));
            return Ok(());
        }
        ensure!(v["type"] == "response.event");
        let (rid, done) = self
            .requests
            .get_mut(v["delegation_id"].as_str().unwrap_or_default())
            .ok_or_else(|| anyhow::anyhow!("unmatched delegation"))?;
        let e = &v["event"];
        let t = e["type"].as_str().unwrap_or_default();
        ensure!(!*done && t.starts_with("response."));
        ensure!(!matches!(
            t,
            "response.failed" | "response.incomplete" | "response.cancelled" | "response.canceled"
        ));
        if t.starts_with("response.output_item.") {
            ensure!(matches!(
                e["item"]["type"].as_str(),
                Some("message" | "reasoning")
            ));
        }
        let r = &e["response"];
        if !r.is_null() {
            ensure!(r["id"] == rid.as_str());
        }
        if t == "response.completed" {
            if let Some(output) = r.get("output") {
                ensure!(output.as_array().is_some_and(|items| {
                    items
                        .iter()
                        .all(|item| matches!(item["type"].as_str(), Some("message" | "reasoning")))
                }));
            }
            ensure!(
                r["model"] == "gpt-6-luna"
                    && matches!(r["usage"]["input_tokens"].as_u64(), Some(1..=64000))
                    && matches!(r["usage"]["output_tokens"].as_u64(), Some(0..=96))
            );
            *done = true;
        }
        Ok(())
    }
    pub fn finish(&self) -> Result<()> {
        ensure!(self.requests.values().all(|(_, done)| *done));
        Ok(())
    }
}

/// No tools or side effects. Correlate each refusal with exactly one client request.
#[derive(Default)]
pub struct Delegations {
    #[cfg(test)]
    yielded: bool,
    quiet: std::collections::HashSet<String>,
    hints: std::collections::HashSet<String>,
    seen: std::collections::HashSet<String>,
    pending: std::collections::HashSet<String>,
}
impl Delegations {
    #[cfg(test)]
    fn yield_floor(&mut self) -> Result<V> {
        ensure!(!self.yielded);
        self.yielded = true;
        self.pending.insert("floor_once".into());
        Ok(
            json!({"type":"session.instructions.append","event_id":"floor_once","delegation_id":null,"content":include_str!("turn.txt").trim()}),
        )
    }

    // Separate from model requests. Only locally authored, session-scoped
    // prompts can pass this boundary. Never relay generated or spoken text.
    pub fn hint(&mut self, gap: &str) -> Result<V> {
        self.make_hint(gap, include_str!("sufficiency.json"), false)
    }
    pub fn context(&mut self, gap: &str, quiet: bool) -> Result<V> {
        self.make_hint(gap, include_str!("context.json"), quiet)
    }
    fn make_hint(&mut self, gap: &str, source: &str, quiet: bool) -> Result<V> {
        let cues: V = serde_json::from_str(source)?;
        let cue = cues[gap]
            .as_str()
            .ok_or_else(|| anyhow::anyhow!("unknown gap"))?;
        ensure!(self.hints.len() < 2 && self.hints.insert(gap.to_owned()));
        let tag = format!("check_{}", gap);
        self.pending.insert(tag.clone());
        let kind = if quiet {
            self.quiet.insert(tag.clone());
            "session.thinking.append"
        } else {
            "session.instructions.append"
        };
        Ok(json!({"type":kind,"event_id":tag,"delegation_id":null,"content":cue}))
    }

    pub fn decline(&mut self, event: &V) -> Result<V> {
        let d = &event["delegation"];
        let key = d["id"].as_str().unwrap_or_default();
        ensure!(!key.is_empty() && key.len() <= 256 && key.bytes().all(|b| b.is_ascii_graphic()));
        ensure!(
            d["response_id"].is_null()
                && (d["video_frame_count"].is_null() || d["video_frame_count"].as_u64() == Some(0))
        );
        ensure!(self.seen.len() < 4 && self.seen.insert(key.into()));
        let tag = format!("secretary_decline_{}", self.seen.len());
        self.pending.insert(tag.clone());
        Ok(
            json!({"type":"session.instructions.append","event_id":tag,"delegation_id":key,
            "content":"No external action was taken. Continue within your original instructions. Do not claim a result."}),
        )
    }
    pub fn ack(&mut self, event: &V) -> Result<()> {
        let tag = event["client_event_id"].as_str().unwrap_or_default();
        ensure!(self.quiet.contains(tag) == (event["type"] == "session.thinking.appended"));
        ensure!(self.pending.remove(tag));
        self.quiet.remove(tag);
        Ok(())
    }
    pub fn finish(&self) -> Result<()> {
        ensure!(self.pending.is_empty());
        Ok(())
    }
}

/// One synthetic Realtime exchange at a time, including the opening greeting.
#[derive(Default)]
pub struct Responses {
    ready: bool,
    vad: bool,
    interrupted: usize,
    pending: Option<String>,
    completed: std::collections::HashSet<String>,
}
impl Responses {
    pub fn ready(&mut self) -> Result<()> {
        ensure!(!self.ready);
        self.ready = true;
        Ok(())
    }
    pub fn transcript(&self) -> Result<()> {
        ensure!(self.ready);
        Ok(())
    }
    pub fn created(&mut self, response: &V) -> Result<()> {
        let id = response["id"].as_str().unwrap_or_default();
        ensure!(
            self.ready
                && self.pending.is_none()
                && !id.is_empty()
                && id.len() <= 256
                && self.completed.len() < 513
                && !self.completed.contains(id)
        );
        self.vad = false;
        self.pending = Some(id.into());
        Ok(())
    }
    pub fn awaiting_usage(&self) -> bool {
        self.pending.is_some()
    }
    pub fn interrupt(&mut self) {
        self.vad = self.pending.is_some();
    }
    pub fn done(&mut self, response: &V) -> Result<()> {
        let Some(id) = self.pending.as_ref() else {
            bail!("unexpected usage")
        };
        let details = &response["status_details"];
        let cut = self.vad
            && response["status"] == "cancelled"
            && details["type"] == "cancelled"
            && details["reason"] == "turn_detected";
        ensure!(response["id"] == *id && (response["status"] == "completed" || cut));
        for key in ["input_tokens", "output_tokens"] {
            ensure!(matches!(
                response["usage"][key].as_u64(),
                Some(0..=1_000_000_000)
            ));
        }
        if cut {
            self.interrupted += 1;
        }
        self.completed.insert(id.clone());
        self.pending = None;
        Ok(())
    }
    pub fn finish(&self) -> Result<()> {
        ensure!(self.pending.is_none() && self.completed.len() > self.interrupted);
        Ok(())
    }
}

#[cfg(test)]
#[test]
fn archived_floor_receipt_is_single_use() {
    let mut d = Delegations::default();
    let cue = d.yield_floor().unwrap();
    assert!(d.yield_floor().is_err());
    assert!(cue["delegation_id"].is_null());
    assert!(d.finish().is_err());
    d.ack(&json!({"client_event_id":cue["event_id"]})).unwrap();
    d.hint("reply").unwrap();
    d.hint("route").unwrap();
}
