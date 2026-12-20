use secretary::language::opening;

#[test]
fn regional_hints_beat_country_and_do_not_leak_between_calls() {
    for (prefix, language) in [
        ("4122", "fr"),
        ("4191", "it"),
        ("4144", "de"),
        ("4179", "de"),
        ("1514", "fr"),
        ("1416", "en"),
        ("1787", "es"),
        ("1809", "es"),
        ("3242", "fr"),
        ("3232", "nl"),
        ("3247", "nl"),
        ("3906", "it"),
        ("4930", "de"),
        ("3312", "fr"),
        ("7495", "ru"),
        ("7701", "kk"),
        ("3804", "uk"),
        ("3493", "ca"),
        ("3491", "es"),
        ("8190", "ja"),
    ] {
        assert_eq!(opening(prefix), Some(language), "{prefix}");
    }
    for invalid in [
        "", "00", "9999", "8001", "12345", "＋41", "4x22", "00\n1", "412",
    ] {
        assert_eq!(opening(invalid), None);
    }
}

#[test]
fn country_table_is_unambiguous() {
    let mut codes = std::collections::HashSet::new();
    for row in include_str!("../src/openings.txt").lines() {
        let (lang, numbers) = row.split_once(' ').unwrap();
        assert!(lang.bytes().all(|c| c.is_ascii_lowercase()));
        for code in numbers.split_whitespace() {
            assert!(codes.insert(code));
            assert_eq!(opening(&format!("{code:0<4}")), Some(lang));
        }
    }
    assert_eq!(codes.len(), 206);
}
