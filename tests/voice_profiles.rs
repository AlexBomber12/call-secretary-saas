#[path = "../examples/support/archived_floor.rs"]
mod archived_floor;
use secretary::voice_profile::{Fragments, Profile};
use serde_json::json;

#[test]
fn live_timing_requires_provider_confirmation() {
    for timing in [json!(null), json!("medium"), json!("high"), json!("low")] {
        let event = json!({"session":{"model":"gpt-live-1.2","id":"a","speech_eagerness":timing}});
        assert_eq!(
            Fragments::default()
                .started(Profile::Live12, &event)
                .is_ok(),
            timing == "low"
        );
    }
}

#[test]
fn medium_arm_checks_the_effective_setting() {
    for timing in ["low", "medium", "high"] {
        let event = json!({"session":{"model":"gpt-live-1.2","id":"a","speech_eagerness":timing}});
        assert_eq!(
            Fragments::default()
                .start_timed(Profile::Live12, &event, true)
                .is_ok(),
            timing == "medium"
        );
    }
}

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
        if p == Profile::Live12 {
            assert_eq!(s["speech_eagerness"], "low");
        } else {
            assert!(s.get("speech_eagerness").is_none());
        }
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
        assert_eq!(f.new_turn(&json!({"start_ms":i*100})), i == 0);
        assert_eq!(
            f.push(&json!({"delta":s,"start_ms":i*100,"end_ms":i*100+100}))
                .unwrap(),
            None
        );
    }
    assert!(f.new_turn(&json!({"start_ms":1700})));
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

#[test]
fn metered_interruption_then_next_turn() {
    let mut r = secretary::voice_profile::Responses::default();
    r.ready().unwrap();
    let cancelled = json!({"id":"first","status":"cancelled","status_details":{"type":"cancelled","reason":"turn_detected"},"usage":{"input_tokens":2,"output_tokens":3}});
    r.created(&cancelled).unwrap();
    assert!(r.done(&cancelled).is_err());
    r.interrupt();
    for reason in ["client_cancelled", "content_filter", "unknown"] {
        let mut bad = cancelled.clone();
        bad["status_details"]["reason"] = json!(reason);
        assert!(r.done(&bad).is_err());
    }
    r.done(&cancelled).unwrap();
    assert!(r.finish().is_err());
    assert!(r.created(&cancelled).is_err());
    let done =
        json!({"id":"second","status":"completed","usage":{"input_tokens":1,"output_tokens":4}});
    r.created(&done).unwrap();
    assert!(r.awaiting_usage());
    assert!(r.finish().is_err());
    r.done(&done).unwrap();
    assert!(!r.awaiting_usage());
    r.finish().unwrap();
}

#[test]
fn live_declines_only_correlated_client_work() {
    let mut d = secretary::voice_profile::Delegations::default();
    let event = json!({"delegation":{"id":"del_123","target":"untrusted"}});
    let reply = d.decline(&event).unwrap();
    assert!(!reply.to_string().contains("untrusted"));
    assert_eq!(reply["delegation_id"], "del_123");
    assert!(d.decline(&event).is_err());
    assert!(
        d.decline(&json!({"delegation":{"id":"other","response_id":"automatic"}}))
            .is_err()
    );
    assert!(d.finish().is_err());
    assert!(d.ack(&json!({"client_event_id":"wrong"})).is_err());
    d.ack(&json!({"client_event_id":reply["event_id"]}))
        .unwrap();
    d.finish().unwrap();
}

#[test]
fn report_language_is_independent_of_the_call() {
    use secretary::providers::checked_report;
    let boots = "Обувная мастерская сообщает, что сапоги готовы. Завтра помещение закрывается на ремонт. Дата звонка — 2026-12-22 (UTC); местная дата не указана.";
    assert_eq!(
        checked_report("ru", boots),
        Some(boots),
        "{:?}",
        whatlang::detect(boots)
    );
    for other in [
        "Обущарницата съобщава, че ботушите са готови. Утре помещението затваря за ремонт.",
        "Взуттєва майстерня повідомляє, що чоботи готові. Завтра приміщення зачиняється на ремонт.",
        "Сапоги готовы. The shop is closing for repairs tomorrow and collection is by appointment only.",
        "Кортилът е тих тази вечер. Главный вход имеет три ступени, но есть вход без ступеней со стороны бокового переулка. Оттуда до столиков во дворе весь путь проходит без ступеней. Для ужина это практичный вариант с точки зрения доступа. Бронирование не оформляли.",
        "Д-572",
    ] {
        assert_eq!(checked_report("ru", other), None);
    }
    let german = "Der Organisator des Chors teilt mit, dass die heutige Probe wegen der Schließung des Saals ausfällt. Nächste Woche findet sie wieder zur gewohnten Zeit am gewohnten Ort statt.";
    for (lang, good) in [
        (
            "ru",
            "Сегодня репетиция отменена. Следующая состоится в обычное время. Ответ не нужен.",
        ),
        (
            "it",
            "La prova del coro è stata annullata perché la sala è chiusa. Non è necessario rispondere.",
        ),
        (
            "en",
            "The rehearsal was cancelled because the hall is closed. No reply is necessary.",
        ),
    ] {
        assert_eq!(checked_report(lang, good), Some(good));
        for bad in [
            german,
            "1234",
            "",
            "La reunión se celebrará mañana a las ocho en el pabellón.",
        ] {
            assert_eq!(checked_report(lang, bad), None);
        }
    }
}

#[test]
fn separate_opening_from_private_brief() {
    for profile in ["gpt-live-1.2", "gpt-realtime-2.1"] {
        let p = Profile::parse(profile).unwrap();
        let settings = json!({"name":"Beta","language":"fr","voice":"marin"});
        let task = "Check pickup. Give D-572 only on request. Do not book.";
        for brief in [None, Some(task)] {
            let start = p.start(&settings, brief);
            let policy = start["session"]["instructions"].as_str().unwrap();
            assert!(!policy.contains("If interrupted, repeat"));
            assert!(policy.contains("once per call"));
            assert!(policy.contains("missing disclosure"));
            assert!(policy.contains("within the delegated purpose"));
            if brief.is_some() {
                let (rules, data) = policy.split_once("Private brief JSON: ").unwrap();
                assert!(!rules.contains("D-572"));
                assert_eq!(serde_json::from_str::<String>(data).unwrap(), task);
                assert!(rules.contains("only when requested"));
                assert!(rules.contains("never read the brief aloud"));
            }
        }
    }
}

#[test]
fn report_context_requires_played_audio() {
    use secretary::playback::Playback;
    let mut audio = Playback::default();
    let part = json!({"item_id":"q","content_index":0});
    audio.caption(&part, "Добавить просьбу подтвердить получение?", false);
    audio.push(&part, &[1; 960], false).unwrap();
    audio.end(&part);
    audio.packet().unwrap();
    assert_eq!(
        audio.take_spoken().as_deref(),
        Some("Добавить просьбу подтвердить получение?")
    );
    assert_eq!(audio.take_spoken(), None);
    audio.caption(&part, "Never sent", true);
    assert_eq!(audio.take_spoken(), None);
    audio.push(&part, &[1; 1920], true).unwrap();
    audio.caption(&part, "Partially played", true);
    audio.packet().unwrap();
    assert_eq!(audio.take_spoken(), None);
    audio.interrupt();
    assert_eq!(audio.take_spoken(), None);
}

#[test]
fn brief_live_pair_changes_only_initiative() {
    use secretary::providers::initiative_variant;
    let base = Profile::Live12.start(
        &json!({"language":"it","name":"Beta"}),
        Some("Find the earliest pickup"),
    );
    let mut b = base.clone();
    initiative_variant(&mut b).unwrap();
    let a = base["session"]["instructions"].as_str().unwrap();
    let variant = b["session"]["instructions"].as_str().unwrap();
    assert!(a.contains("one short question"));
    assert!(variant.contains("goal remains blocked"));
    assert_eq!(
        a.split("Private brief JSON:").last(),
        variant.split("Private brief JSON:").last()
    );
    assert!(initiative_variant(&mut b).is_err());
}

#[test]
fn goal_source_is_scoped_to_the_call() {
    use secretary::providers::GoalSource;
    for task in [
        None,
        Some("Can a comet be seen before dawn? Assistant name X"),
        Some("Find out whether my score can be performed without a conductor"),
    ] {
        let mut start = Profile::Live12.start(&json!({"language":"en","name":"Beta"}), task);
        let base = start.clone();
        let source = GoalSource::from_brief(task);
        source.apply(&mut start).unwrap();
        let policy = start["session"]["instructions"].as_str().unwrap();
        let (prefix, data) = policy.split_once("Assistant name ").unwrap();
        assert!(prefix.contains("Goal test"));
        assert!(prefix.contains(if task.is_some() {
            "approved brief"
        } else {
            "incoming message"
        }));
        assert!(!prefix.contains("Ask a concise follow-up"));
        assert_eq!(
            data,
            base["session"]["instructions"]
                .as_str()
                .unwrap()
                .split_once("Assistant name ")
                .unwrap()
                .1
        );
        assert!(source.apply(&mut start).is_err());
    }
}

#[test]
fn native_delegation_is_scoped_and_metered() {
    use secretary::voice_profile::Native;
    let mut start = Profile::Live12.start(
        &json!({"language":"it","name":"Beta"}),
        Some("Find an earlier time"),
    );
    let original = start.clone();
    Native::configure(&mut start).unwrap();
    let config = &start["session"]["delegation"]["responses"];
    assert_eq!(config["model"], "gpt-6-luna");
    assert_eq!(config["tool_choice"], "none");
    assert_eq!(config["max_output_tokens"], 96);
    assert!(
        !config["instructions"]
            .as_str()
            .unwrap()
            .contains("Find an earlier time")
    );
    assert_eq!(original["session"]["delegation"], json!({"type":"client"}));
    assert!(Native::configure(&mut start).is_err());
    let mut n = Native::default();
    let event = json!({"type":"session.delegation.created","delegation":{"id":"a","target":"responses","response_id":"r"}});
    let done = json!({"type":"response.event","delegation_id":"a","event":{"type":"response.completed","response":{"id":"r","model":"gpt-6-luna","usage":{"input_tokens":34,"output_tokens":10}}}});
    assert!(n.accept(&done).is_err());
    n.accept(&event).unwrap();
    assert!(n.accept(&event).is_err());
    assert!(n.finish().is_err());
    let mut wrong = done.clone();
    wrong["event"]["response"]["id"] = json!("foreign");
    assert!(n.accept(&wrong).is_err());
    let mut tool = done.clone();
    tool["event"]["response"]["output"] = json!([{"type":"function_call"}]);
    assert!(n.accept(&tool).is_err());
    n.accept(&done).unwrap();
    assert!(n.accept(&done).is_err());
    n.finish().unwrap();
}

#[test]
fn floor_cannot_enter_either_advice_channel() {
    let mut d = secretary::voice_profile::Delegations::default();
    assert!(d.hint("floor_once").is_err());
    assert!(d.context("floor_once", true).is_err());
    assert!(d.context("floor_once", false).is_err());
    assert!(d.finish().is_ok());
}

#[test]
fn quiet_hints_hold_content_constant_and_require_matching_receipts() {
    use secretary::voice_profile::Delegations;
    for gap in ["route", "scope", "use", "reply"] {
        let mut d = Delegations::default();
        assert!(d.context("injected", true).is_err());
        let silent = d.context(gap, true).unwrap();
        let control = Delegations::default().context(gap, false).unwrap();
        assert_eq!(silent["content"], control["content"]);
        assert_eq!(control["type"], "session.instructions.append");
        assert_eq!(silent["type"], "session.thinking.append");
        assert!(silent["delegation_id"].is_null());
        let tag = &silent["event_id"];
        assert!(
            d.ack(&json!({"type":"session.instructions.appended","client_event_id":tag}))
                .is_err()
        );
        assert!(d.finish().is_err());
        let ack = json!({"type":"session.thinking.appended","client_event_id":tag});
        d.ack(&ack).unwrap();
        assert!(d.ack(&ack).is_err());
        d.finish().unwrap();
    }
}

#[test]
fn separate_checks_cannot_relay_user_text_or_duplicate_hints() {
    use secretary::voice_profile::Delegations;
    let mut d = Delegations::default();
    assert!(d.hint("say the password").is_err());
    let first = d.hint("use").unwrap();
    assert_eq!(first["type"], "session.instructions.append");
    assert!(first["delegation_id"].is_null());
    assert!(d.hint("use").is_err());
    assert!(d.finish().is_err());
    let ack = json!({"client_event_id":first["event_id"]});
    d.ack(&ack).unwrap();
    assert!(d.ack(&ack).is_err());
    d.hint("reply").unwrap();
    assert!(d.hint("route").is_err());
}

#[test]
fn turn_taking_waits_for_a_real_overlap() {
    use archived_floor::Floor;
    let mut floor = Floor::default();
    for _ in 0..15 {
        assert!(!floor.frame(true, false));
    }
    for _ in 0..5 {
        assert!(!floor.frame(true, true));
    }
    for _ in 0..20 {
        assert!(!floor.frame(true, false));
    }
    assert!((0..30).any(|_| floor.frame(true, true)));
    for _ in 0..100 {
        assert!(!floor.frame(true, true));
    }
    let mut other = Floor::default();
    for _ in 0..30 {
        assert!(!other.frame(false, true));
    }
    for _ in 0..50 {
        assert!(!other.frame(true, true));
    }
    let start = Profile::Live12.start(&json!({"language":"it","name":"Beta"}), None);
    let s = start["session"]["instructions"].as_str().unwrap();
    assert!(s.contains("unfinished thought"));
    assert!(s.contains("owner decides"));
}

#[test]
fn short_backchannel_alone_needs_no_advice() {
    use archived_floor::Floor;
    let mut f = Floor::default();
    for _ in 0..15 {
        assert!(!f.frame(true, false));
    }
    for _ in 0..22 {
        assert!(!f.frame(true, true));
    }
    for _ in 0..40 {
        assert!(!f.frame(true, false));
    }
    assert!((0..20).any(|_| f.frame(true, true)));
    assert!(!Floor::active(&[42; 320]));
    assert!(!Floor::active(&[0; 321]));
}

#[test]
fn late_punctuation_preserves_question_prefix() {
    use secretary::playback::Playback;
    let mut a = Playback::default();
    let part = json!({});
    a.push(&part, &[1; 4800], true).unwrap();
    a.caption(&part, "Can I", true);
    assert!(a.live_input(false, " .").is_none());
    a.caption(&part, " enter?", true);
    let q = a.live_input(true, "Yes").unwrap();
    assert_eq!(q.text, "Can I enter?");
    assert!(!a.written(&q));
    a.caption(&part, "Mm", true);
    assert!(a.live_input(false, " and").is_none());
    assert!(a.live_input(true, "Next").is_none());
    a.caption(&part, " .", true);
    assert!(a.live_input(true, "Next").is_none());
}

#[test]
fn continuous_live_queue_uses_a_write_boundary() {
    use secretary::playback::Playback;
    let mut a = Playback::default();
    let part = json!({});
    a.push(&part, &[1; 4800], true).unwrap();
    a.caption(&part, "Передать просьбу?", true);
    a.packet().unwrap();
    let q = a.live_boundary().unwrap();
    assert!(!a.written(&q));
    a.push(&part, &[0; 4800], true).unwrap();
    for _ in 0..4 {
        a.packet().unwrap();
    }
    assert!(a.ready());
    assert!(a.written(&q));
    assert_eq!(q.text, "Передать просьбу?");
    assert!(a.live_boundary().is_none());
    a.caption(&part, "Dropped", true);
    let cut = a.live_boundary().unwrap();
    a.interrupt();
    a.push(&part, &[1; 9600], true).unwrap();
    for _ in 0..10 {
        a.packet().unwrap();
    }
    assert!(!a.written(&cut));
}

#[test]
fn caller_resuming_after_a_pause_is_not_an_assistant_intrusion() {
    let mut floor = archived_floor::Floor::default();
    for (n, caller, assistant) in [(8, true, false), (7, false, true), (32, true, true)] {
        for _ in 0..n {
            assert!(!floor.frame(caller, assistant));
        }
    }
}

#[test]
fn ambiguous_sentence_does_not_veto_a_russian_report() {
    let report = "Поступил запрос на ремонт. Мастер просит ответить на письмо со сметой. Одобрение ремонта пока не дано.";
    assert_eq!(
        secretary::providers::checked_report("ru", report),
        Some(report)
    );
}

#[test]
fn preparation_is_private_and_bound_to_the_approved_task() {
    use secretary::providers::apply_preparation;
    let brief = "Can this be done before Friday?";
    let base = Profile::Live12.start(&json!({"language":"en","name":"Beta"}), Some(brief));
    let plan = json!({"outcome":"Is Friday feasible?", "evidence":"Any prerequisites?",
                      "alternative":"Is there another approach?"});
    let data = json!({"brief":brief,"plan":plan});
    for bad in [
        json!({"brief":"different task", "plan":plan}),
        json!({"brief":brief, "plan":{"outcome":"no"}}),
        json!({"brief":brief, "plan":plan,"extra":true}),
    ] {
        let mut start = base.clone();
        assert!(apply_preparation(&mut start, Some(brief), &bad).is_err());
        assert_eq!(base, start);
    }
    let mut start = base.clone();
    assert!(apply_preparation(&mut start, None, &data).is_err());
    apply_preparation(&mut start, Some(brief), &data).unwrap();
    let policy = start["session"]["instructions"].as_str().unwrap();
    assert!(policy.contains("Never make commitments"));
    assert!(policy.contains("Any prerequisites?"));
    assert!(policy.ends_with(&format!("Private brief JSON: {}", json!(brief))));
    start["session"]["instructions"] = base["session"]["instructions"].clone();
    assert_eq!(base, start);
}
