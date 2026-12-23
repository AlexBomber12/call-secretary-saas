//! Stream private synthetic WSL results through the product language gate.
use anyhow::{Result, ensure};
use secretary::providers::checked_report;
use serde_json::Value;
use std::{
    io::{BufRead, BufReader},
    process::{Command, Stdio},
};

fn main() -> Result<()> {
    let mode = std::env::args().nth(1);
    let source = match mode.as_deref() {
        Some("decision" | "short") => "offline/decision_reports.py",
        Some("audio") => "offline/audio_reports.py",
        None => "offline/report_matrix.py",
        _ => anyhow::bail!("unknown report set"),
    };
    let mut child = Command::new("wsl.exe")
        .args([
            "-d",
            "CSFamilyLab",
            "--exec",
            "python3",
            "-IB",
            source,
            if mode.as_deref() == Some("short") {
                "short-metrics"
            } else {
                "metrics"
            },
        ])
        .stdout(Stdio::piped())
        .spawn()?;
    for line in BufReader::new(child.stdout.take().unwrap()).lines() {
        let mut row: Value = serde_json::from_str(&line?)?;
        let text = row["text"].take();
        let text = text.as_str().unwrap();
        row["complete"] = Value::Bool(!text.is_empty());
        row["accepted"] = Value::Bool(checked_report("ru", text).is_some());
        println!("{row}");
    }
    ensure!(child.wait()?.success());
    Ok(())
}
