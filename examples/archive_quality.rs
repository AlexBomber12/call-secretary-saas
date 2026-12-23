//! Run locally in Windows, stream synthetic WSL recordings without saving copies.
use anyhow::{Result, ensure};
#[path = "support/archived_floor.rs"]
mod archived_floor;
use archived_floor::Floor;
use secretary::providers::{checked_report, report_request, report_text};
use serde_json::Value;
use std::{
    io::{BufRead, BufReader, Read},
    process::{Command, Stdio},
};

fn main() -> Result<()> {
    let mut child = Command::new("wsl.exe")
        .args([
            "-d",
            "CSFamilyLab",
            "--exec",
            "python3",
            "-IB",
            "offline/archive_frames.py",
        ])
        .stdout(Stdio::piped())
        .spawn()?;
    let mut stream = BufReader::new(child.stdout.take().unwrap());
    for idx in 0..48 {
        let mut line = String::new();
        stream.read_line(&mut line)?;
        let header: Value = serde_json::from_str(&line)?;
        let frames = header["frames"].as_u64().unwrap();
        ensure!((1..=6000).contains(&frames));
        let mut floor = Floor::default();
        let mut alert = None;
        let mut count = 0;
        for i in 0..frames {
            let mut raw = [0u8; 1920];
            stream.read_exact(&mut raw)?;
            let mut channels = [[0u8; 320]; 2];
            for (j, chunk) in raw.chunks_exact(12).enumerate() {
                for (k, c) in channels.iter_mut().enumerate() {
                    c[j * 2..j * 2 + 2].copy_from_slice(&chunk[k * 2..k * 2 + 2]);
                }
            }
            let [a, b] = channels.each_ref().map(|c| Floor::active(c));
            if a && b {
                count += 20;
            }
            if floor.frame(a, b) {
                ensure!(alert.is_none());
                alert = Some((i + 1) * 20);
            }
        }
        let mut gates = [None; 2];
        if !header["context"].is_null() {
            ensure!(report_request(&header["context"].to_string(), "ru")? == header["request"]);
            for (k, field) in ["before", "after"].iter().enumerate() {
                if !header[field].is_null() {
                    gates[k] = Some(checked_report("ru", report_text(&header[field])?).is_some());
                }
            }
        }
        println!(
            "{}",
            serde_json::json!({"index":idx,"overlap_ms":count,"hint_ms":alert,"accepted":gates})
        );
    }
    ensure!(child.wait()?.success());
    Ok(())
}
