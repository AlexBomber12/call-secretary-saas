use secretary::playback::Playback;
use serde_json::json;
#[test]
fn burst_interrupt_and_late_deltas() {
    let mut p = Playback::default();
    let e = json!({"item_id":"a","content_index":2});
    for _ in 0..40 {
        p.push(&e, &vec![0; 9600], false).unwrap();
    }
    for _ in 0..50 {
        assert_eq!(p.packet().unwrap().len(), 323);
    }
    let cuts = p.interrupt();
    assert_eq!(
        cuts,
        vec![
            json!({"type":"conversation.item.truncate","item_id":"a","content_index":2,"audio_end_ms":1000})
        ]
    );
    p.push(&e, &[0; 960], false).unwrap();
    assert!(p.packet().is_none());
    assert!(p.interrupt().is_empty());
    let second = json!({"item_id":"b","content_index":0});
    p.push(&second, &[1; 960], false).unwrap();
    assert_eq!(p.packet().unwrap()[3], 1);
    assert!(p.interrupt().is_empty());
}
#[test]
fn bounded_and_resampled_across_deltas() {
    let mut p = Playback::default();
    let e = json!({"item_id":"a","content_index":0});
    for _ in 0..240 {
        p.push(&e, &[1; 4], false).unwrap();
    }
    assert_eq!(p.packet().unwrap()[322], 1);
    for _ in 0..30 {
        p.push(&e, &[0; 48000], false).unwrap();
    }
    assert!(p.push(&e, &[0; 960], false).is_err());
}
