//! Per-call 24 kHz PCM -> 8 kHz AudioSocket. No provider backpressure on input.
use anyhow::{Result, ensure};
use serde_json::{Value, json};
use std::collections::{HashSet, VecDeque};

const FRAME: usize = 960;
const LIMIT: usize = 30 * 50 * FRAME;
struct Part {
    key: (String, u64),
    data: VecDeque<u8>,
    sent: usize,
    ended: bool,
}
#[derive(Default)]
pub struct Playback {
    parts: VecDeque<Part>,
    discarded: HashSet<String>,
    bytes: usize,
}
impl Playback {
    pub fn push(&mut self, event: &Value, pcm: &[u8], live: bool) -> Result<()> {
        let key = if live {
            (String::new(), 0)
        } else {
            let id = event["item_id"].as_str().unwrap_or_default();
            ensure!(!id.is_empty() && id.len() <= 256);
            if self.discarded.contains(id) {
                return Ok(());
            }
            (
                id.to_owned(),
                event["content_index"]
                    .as_u64()
                    .ok_or(anyhow::anyhow!("missing audio index"))?,
            )
        };
        ensure!(!pcm.is_empty() && pcm.len().is_multiple_of(2) && pcm.len() <= LIMIT - self.bytes);
        if self.parts.back().is_none_or(|p| p.key != key) {
            ensure!(self.parts.len() < 32);
            if let Some(part) = self.parts.back_mut() {
                part.ended = true;
            }
            self.parts.push_back(Part {
                key,
                data: VecDeque::new(),
                sent: 0,
                ended: false,
            });
        }
        let p = self.parts.back_mut().unwrap();
        ensure!(!p.ended);
        p.data.extend(pcm);
        self.bytes += pcm.len();
        Ok(())
    }
    pub fn end(&mut self, event: &Value) {
        for part in &mut self.parts {
            if event["item_id"] == part.key.0 && event["content_index"] == part.key.1 {
                part.ended = true;
            }
        }
    }
    pub fn ready(&self) -> bool {
        self.parts
            .front()
            .is_some_and(|p| p.ended || p.data.len() >= FRAME)
    }
    pub fn packet(&mut self) -> Option<Vec<u8>> {
        while self
            .parts
            .front()
            .is_some_and(|p| p.ended && p.data.is_empty())
        {
            self.parts.pop_front();
        }
        if !self.ready() {
            return None;
        }
        let p = self.parts.front_mut()?;
        let n = FRAME.min(p.data.len());
        let mut raw: Vec<_> = p.data.drain(..n).collect();
        p.sent += n;
        self.bytes -= n;
        raw.resize(FRAME, 0);
        let mut packet = vec![16, 1, 64];
        packet.extend(crate::resample(&raw, false));
        Some(packet)
    }
    pub fn interrupt(&mut self) -> Vec<Value> {
        self.bytes = 0;
        let mut cuts = vec![];
        for part in self.parts.drain(..) {
            let (id, index) = part.key;
            if id.is_empty() {
                continue;
            }
            self.discarded.insert(id.clone());
            if !part.data.is_empty() {
                cuts.push(json!({"type":"conversation.item.truncate","item_id":id,"content_index":index,"audio_end_ms":part.sent/48}));
            }
        }
        cuts
    }
    pub fn within_limit(&self) -> bool {
        self.discarded.len() <= 128
    }
}
