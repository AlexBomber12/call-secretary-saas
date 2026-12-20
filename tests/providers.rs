use secretary::providers::*;
use serde_json::json;
#[test]
fn ambiguous_is_terminal() {
    assert_eq!(ack(None), Delivery::Unknown);
    assert_eq!(ack(Some(json!({"ok":true}))), Delivery::Unknown);
    assert_eq!(
        ack(Some(json!({"ok":true,"result":{"message_id":7}}))),
        Delivery::Sent
    );
    assert_eq!(
        ack(Some(
            json!({"ok":false,"error_code":429,"parameters":{"retry_after":90}})
        )),
        Delivery::Later(90)
    );
    assert_eq!(
        ack(Some(json!({"ok":false,"error_code":403}))),
        Delivery::Blocked
    );
    assert!(telegram(4, "*<x>*").get("parse_mode").is_none());
}
#[test]
fn untrusted_prompt() {
    let p = session(
        &json!({"language":"it","name":"Beta","voice":"marin","greeting":"hello","tool":"dial","outbound":"dial"}),
        None,
    );
    assert!(
        p["session"]["instructions"]
            .as_str()
            .unwrap()
            .starts_with("Answer as")
    );
    assert_eq!(p["session"]["tools"], json!([]));
    assert_eq!(p["session"]["audio"]["input"]["format"]["rate"], 24000);
    assert!(!p.to_string().contains("dial"));
}
