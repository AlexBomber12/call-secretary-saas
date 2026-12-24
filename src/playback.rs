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
pub struct LiveBoundary {
    pub text: String,
    through: usize,
    epoch: u64,
}

#[derive(Default)]
pub struct Playback {
    consumed: usize,
    epoch: u64,
    parts: VecDeque<Part>,
    discarded: HashSet<String>,
    bytes: usize,
    spoken: String,
    sent_audio: bool,
    invalid_caption: bool,
    caption_part: Option<(String, u64)>,
    audio_part: Option<(String, u64)>,
}
impl Playback {
    pub fn caption(&mut self, event: &Value, text: &str, live: bool) {
        if !live {
            let (Some(id), Some(index)) =
                (event["item_id"].as_str(), event["content_index"].as_u64())
            else {
                self.invalid_caption = true;
                return;
            };
            if self.discarded.contains(id) {
                return;
            }
            if id.len() > 256 {
                self.invalid_caption = true;
                return;
            }
            let key = (id.to_owned(), index);
            if self
                .caption_part
                .as_ref()
                .is_some_and(|prior| prior != &key)
            {
                self.invalid_caption = true;
            }
            self.caption_part = Some(key);
        }
        if self.spoken.len() + text.len() > 4096 {
            self.invalid_caption = true;
            return;
        }
        self.spoken.push_str(text);
    }
    // Late punctuation from the last speaker can arrive after output for
    // the next question has started. It must not consume that prefix.
    pub fn live_input(&mut self, new_turn: bool, delta: &str) -> Option<LiveBoundary> {
        if !new_turn && !delta.chars().any(char::is_alphanumeric) {
            return None;
        }
        let boundary = self.live_boundary()?;
        (new_turn && boundary.text.chars().any(char::is_alphanumeric)).then_some(boundary)
    }
    // Live sends continuous PCM including silence. Freeze the byte position
    // at input onset rather than requiring the entire future queue to empty.
    pub fn live_boundary(&mut self) -> Option<LiveBoundary> {
        let text = std::mem::take(&mut self.spoken);
        let sent = std::mem::take(&mut self.sent_audio);
        let invalid = std::mem::take(&mut self.invalid_caption);
        (!invalid && (sent || self.bytes > 0) && !text.trim().is_empty()).then_some(LiveBoundary {
            text,
            through: self.consumed + self.bytes,
            epoch: self.epoch,
        })
    }
    // Called by the media loop only between successful writes.
    pub fn written(&self, boundary: &LiveBoundary) -> bool {
        self.epoch == boundary.epoch && self.consumed >= boundary.through
    }
    // Call only at an input boundary following successful AudioSocket writes.
    pub fn take_spoken(&mut self) -> Option<String> {
        let text = std::mem::take(&mut self.spoken);
        let sent = std::mem::take(&mut self.sent_audio);
        let invalid = std::mem::take(&mut self.invalid_caption);
        let same = self.caption_part.take() == self.audio_part.take();
        (sent && same && !invalid && self.bytes == 0 && !text.trim().is_empty()).then_some(text)
    }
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
        self.consumed += n;
        self.sent_audio = true;
        if !p.key.0.is_empty() {
            self.audio_part = Some(p.key.clone());
        }
        self.bytes -= n;
        raw.resize(FRAME, 0);
        let mut packet = vec![16, 1, 64];
        packet.extend(crate::resample(&raw, false));
        Some(packet)
    }
    pub fn interrupt(&mut self) -> Vec<Value> {
        self.epoch += 1;
        self.take_spoken();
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
