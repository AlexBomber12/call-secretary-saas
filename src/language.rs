//! Opening language only. A dialing prefix is a weak hint, never a routing key.
//! Country defaults and data versions are documented in docs/LANGUAGE.md.
pub fn opening(prefix: &str) -> Option<&'static str> {
    if prefix.len() != 4 || !prefix.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    // More specific geographic hints take priority over numbering-plan defaults.
    match prefix {
        "4121" | "4122" | "4124" | "4126" | "4127" => return Some("fr"),
        "4191" => return Some("it"),
        "3210" | "3219" | "3242" | "3243" | "3260" | "3261" | "3263" | "3264" | "3265" | "3267"
        | "3268" | "3269" | "3271" | "3280" | "3281" | "3282" | "3283" | "3284" | "3285"
        | "3286" | "3287" => return Some("fr"),
        "1354" | "1367" | "1418" | "1438" | "1450" | "1468" | "1514" | "1579" | "1581" | "1819"
        | "1873" => return Some("fr"),
        "1787" | "1939" | "1809" | "1829" | "1849" => return Some("es"),
        "3483" | "3493" => return Some("ca"),
        _ if prefix.starts_with("76") || prefix.starts_with("77") => return Some("kk"),
        _ => {}
    }
    include_str!("openings.txt").lines().find_map(|row| {
        let (lang, codes) = row.split_once(' ')?;
        codes
            .split_whitespace()
            .any(|code| prefix.starts_with(code))
            .then_some(lang)
    })
}
