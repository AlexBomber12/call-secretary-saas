//! Reproduce closed turns-v1 diagnostics only. Never linked into voice.
/// One advisory per call. Observe 20 ms frames, never gate or truncate audio.
/// A short backchannel or an interruption initiated by the caller is not sufficient.
#[derive(Default)]
pub struct Floor {
    caller: u8,
    caller_gap: u8,
    assistant_gap: u8,
    speaking: bool,
    entered: bool,
    overlap: u8,
    notified: bool,
    prior_overlap: bool,
}
impl Floor {
    pub fn active(pcm: &[u8]) -> bool {
        if pcm.len() != 320 {
            return false;
        }
        let (mut lo, mut hi, mut sum) = (i32::MAX, i32::MIN, 0);
        for b in pcm.chunks_exact(2) {
            let v = i16::from_le_bytes([b[0], b[1]]) as i32;
            lo = lo.min(v);
            hi = hi.max(v);
            sum += v.abs();
        }
        hi - lo >= 600 && sum >= 160 * 80
    }
    pub fn frame(&mut self, caller: bool, assistant: bool) -> bool {
        if self.notified {
            return false;
        }
        if caller {
            self.caller_gap = 0;
            self.caller = self.caller.saturating_add(1);
        } else {
            self.caller_gap = self.caller_gap.saturating_add(1);
            if self.caller_gap >= 8 {
                self.caller = 0;
                self.entered = false;
                self.overlap = 0;
            }
        }
        if assistant {
            if !self.speaking {
                self.entered = caller && self.caller >= 8;
                self.speaking = true;
            }
            self.assistant_gap = 0;
        } else {
            self.assistant_gap = self.assistant_gap.saturating_add(1);
            if self.assistant_gap >= 8 {
                self.speaking = false;
                self.entered = false;
                self.overlap = 0;
            }
        }
        if self.entered && caller && assistant {
            self.overlap += 1;
            // 600 ms of double talk or a second separate 320 ms intrusion.
            if self.overlap == 16 {
                self.notified = self.prior_overlap;
                self.prior_overlap = true;
            }
            if self.overlap >= 30 {
                self.notified = true;
            }
        }
        self.notified
    }
}
