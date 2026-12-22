use secretary::voice_profile::{Fragments, Profile};
use serde_json::json;

#[test]
fn routes_and_contracts() {
    for name in [
        "gpt-live-1.1",
        "gpt-live-1.2",
        "gpt-realtime-2.1",
        "gpt-realtime-2.1-mini",
    ] {
        let p = Profile::parse(name).unwrap();
        assert!(
            p.identity(&json!({"session":{"id":"a","model":name}}))
                .is_ok()
        );
        assert!(
            p.identity(&json!({"session":{"id":"a","model":"wrong"}}))
                .is_err()
        );
        assert!(p.identity(&json!({"session":{"model":name}})).is_err());
        let start = p.start(
            &json!({"language":"it","name":"Beta","voice":"marin"}),
            Some("Ask a price"),
        );
        let s = &start["session"];
        assert!(s["instructions"].as_str().unwrap().contains("Ask a price"));
        if name.starts_with("gpt-live-") {
            assert_eq!(p.path(), "/v1/live/sessions");
            assert_eq!(start["type"], "session.start");
            assert_eq!(s["model"], name);
            assert_eq!(s["store"], false);
            assert_eq!(s["input"][0]["role"], "developer");
            assert!(
                s["input"][0]["content"][0]["text"]
                    .as_str()
                    .unwrap()
                    .contains("Begin")
            );
            assert_eq!(s["delegation"], json!({"type":"client"}));
            assert_eq!(p.append(), "session.input_audio.append");
        } else {
            assert_eq!(p.path(), format!("/v1/realtime?model={name}"));
            assert_eq!(start["type"], "session.update");
            assert_eq!(s["tools"], json!([]));
            assert_eq!(
                s["audio"]["input"]["transcription"]["model"],
                "gpt-transcribe"
            );
            assert_eq!(p.append(), "input_audio_buffer.append");
        }
    }
    for bad in [
        "",
        "gpt-live",
        "gpt-realtime",
        "gpt-live-1.1?x=y",
        "gpt-realtime-2.1-mini ",
    ] {
        assert!(Profile::parse(bad).is_err());
    }
}
#[test]
fn fragments_and_finalization() {
    let mut f = Fragments::default();
    let p = Profile::parse("gpt-live-1.1").unwrap();
    assert!(
        f.started(p, &json!({"session":{"id":"a","model":"gpt-live-1.2"}}))
            .is_err()
    );
    f.started(p, &json!({"session":{"id":"a","model":"gpt-live-1.1"}}))
        .unwrap();
    for (i, s) in ["No", " no", "!"].into_iter().enumerate() {
        assert_eq!(
            f.push(&json!({"delta":s,"start_ms":i*100,"end_ms":i*100+100}))
                .unwrap(),
            None
        );
    }
    assert_eq!(
        f.push(&json!({"delta":"Next","start_ms":1700,"end_ms":1800}))
            .unwrap()
            .as_deref(),
        Some("No no!")
    );
    assert_eq!(f.flush().as_deref(), Some("Next"));
    assert!(
        f.push(&json!({"delta":"bad","start_ms":2300,"end_ms":1900}))
            .is_err()
    );
    assert!(
        f.push(&json!({"delta":"x".repeat(4097),"start_ms":2400,"end_ms":2500}))
            .is_err()
    );
    let close = json!({"reason":"close_requested","session":{"id":"a","model":"gpt-live-1.1"},"usage":{"active_seconds":3.0,"seconds":3.0,"paused_seconds":0}});
    assert!(f.closed(&close).is_ok());
    let mut simple = close.clone();
    simple["usage"] = json!({"seconds":13});
    assert_eq!(f.closed(&simple).unwrap(), 13.0);
    for bad in [
        json!({"seconds":0}),
        json!({"seconds":306}),
        json!({"seconds":13,"active_seconds":13}),
        json!({"seconds":13,"paused_seconds":null}),
    ] {
        simple["usage"] = bad;
        assert!(f.closed(&simple).is_err());
    }
    for (k, v) in [
        ("reason", json!("connection_lost")),
        ("session", json!({"id":"b"})),
        ("usage", json!({})),
        ("usage", json!({"active_seconds":-1})),
    ] {
        let mut bad = close.clone();
        bad[k] = v;
        assert!(f.closed(&bad).is_err());
    }
}

#[test]
fn realtime_receipts() {
    use secretary::voice_profile::Responses;
    let mut r = Responses::default();
    let done =
        json!({"id":"r1","status":"completed","usage":{"input_tokens":10,"output_tokens":4}});
    assert!(r.transcript().is_err());
    assert!(r.finish().is_err());
    assert!(r.done(&done).is_err());
    r.ready().unwrap();
    r.transcript().unwrap();
    assert!(r.finish().is_err());
    r.created(&done).unwrap();
    assert!(r.finish().is_err());
    assert!(r.done(&json!({"id":"other"})).is_err());
    assert!(r.done(&json!({"id":"r1","status":"completed"})).is_err());
    r.done(&done).unwrap();
    assert!(r.done(&done).is_err());
    assert!(r.created(&done).is_err());
    r.finish().unwrap();
    r.created(&json!({"id":"r2"})).unwrap();
    assert!(r.finish().is_err());
}
