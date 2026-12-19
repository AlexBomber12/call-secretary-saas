use secretary::*;
#[test]
fn routes() {
    assert!(valid_route(
        "line1",
        "line1",
        "+39061234",
        Some("+39061234")
    ));
    assert!(!valid_route("", "", "+39061234", None));
    assert!(!valid_route("line2", "line1", "+39061234", None));
    assert!(!valid_route(
        "line1",
        "line1",
        "+39061234",
        Some("+3961234")
    ));
}
#[test]
fn bounds() {
    assert!(frame_ok(1, 16));
    assert!(!frame_ok(1, 17));
    assert!(!frame_ok(16, 321));
    assert!(!frame_ok(16, 65534));
    assert!(frame_ok(3, 1));
    assert!(!frame_ok(3, 0));
    assert_eq!(resample(&resample(&[42; 320], true), false).len(), 320);
    assert_eq!(reserve(&[(1, 1), (1001, 1)]), Some(3));
    assert_eq!(reserve(&[]), None);
    assert_eq!(reserve(&[(i64::MAX, 9)]), None);
}
