# Voice quality and caller experience · P0

[Product contract](../SPEC-v2.1.md) · [Plan](DELIVERY.md) · [Other release gates](ACCEPTANCE.md)

Use the [offline voice lab](VOICE-LAB.md) for scripted media probes, role packs and independent observation scoring. All VQ gates start BLOCKED pending independent evidence. These manual and system checks are additional to V01–V20. The current comparator does not evaluate them. A PCM marker can prove routing and still leave a caller confused.

## Automated evidence

Routine evaluation uses synthetic data only. Do not recruit the owner to score runs. Freeze the goal, permitted effects, clock, roles, reveal conditions, termination policy and acceptable outcomes before execution. Separate the scenario truth from what the speaker actually conveyed and what the recipient could infer. An assistant may omit a superseded value but must preserve a decision-changing exclusion or uncertainty. Do not require inaccessible hidden facts. A required question missed while the peer was available is a defect even if the report honestly says unknown.

| Layer | Observation and independent reference | Limits |
|---|---|---|
| Conversation policy | Replay controlled text turns. Compare questions, commitments and effects to authority and conditional facts | No audio claims |
| Recognition | Replay the same utterances through telephone audio. Compare received meaning to independently labeled intent, including correction, denial, quantity and unit | Word overlap alone is insufficient |
| Remote speech | Observe audio at the far phone, clipped words, reply onset, overlap, yielding, repetitions and early departure. Compare required audible facts using a separate listener | Batch duration is not caller latency. Disagreement is unresolved |
| End-to-end | Exercise the actual isolated application, Asterisk, tasks, private inbox and delivery sinks. Verify recipient, deadlines, follow-up, refusal and forbidden effects independently | Name every substitute. A simulated assistant cannot certify the product |
| Human experience | Separate voluntary blinded VQ05 comparison before release | Text or model ratings cannot certify comfort, trust or accessibility |

For each layer with a user result, the blind reader gets only the delivered message, its language and neutral questions. Lock the reconstructed facts before comparing to the hidden key. No role, dialogue, expected labels, sibling variant or assistant reasoning enters that input. Check what decision the user could make, including what remains unknown, who must act, by when and through which channel. Score observed effects separately. An accurate internal record cannot repair misleading prose.

**Qualification of the evaluator.** Require positive and deliberately corrupted controls for every scored property. For the first date slice use two mirrored corrections, explicit Friday exclusion and an undetermined day in six languages, one correct and one misleading report each. Require exact typed reconstruction of both alternatives and the expected accept/reject decision in all 48. A missing, unsupported or ambiguous reading is inconclusive, never a successful detection. Include wrong recipients, invented authority, expired deadlines, missing delivery and incorrect totals before trusting those checks. Version the fixtures and keep unseen variants for release. Passing a controlled grammar does not qualify arbitrary prose or any model.

**Accounting.** Record all attempts including failures and retries. Separate setup or peer defects, uncertain attribution, confirmed product violations and unresolved user goals. If a peer departs against the script, invalidate the dependent check unless the product caused the departure. For a planned hang-up check partial handling instead. Never erase observed harm due to a failed judge or missing later evidence. Repeat on controlled evidence before assigning blame. Group repeated exceptions by impact and cause. Keep only synthetic typed evidence, versions, timings and codes. No transcript or audio in logs. Free dialogue is exploratory. Convert reproducible failures into fixed regression cases.

The [current measurement record](VOICE-EVIDENCE.md) documents the finite vocabulary, controlled counterexamples and remaining gaps. Repeat fixed speech probes with the same synthesis seed and compare exception keys before expanding to variable voices. Count repeated openings as correlated samples. Measure anonymized token presence only as a diagnostic. It cannot turn a failed or missing reconstruction into a success. Keep a second transfer pack for scenario outcomes in the recipient's language and judge invented consent separately from pricing.

## Independent observations

The following procedure applies to formal independently scored release trials. Automated engineering runs do not create human observer records or satisfy these gates.


1. A facilitator freezes the task, language, clock, authority, hidden facts, allowed variation and expected next action before a run. Keep unseen variants with different amounts, names, negations and deadlines. Give only the role to the synthetic peer or consenting role player. The assistant receives only its ordinary instructions and authorized request. Never pass the scoring key into either prompt.
2. Exercise the phone path in both directions through Asterisk. Observe sent and received audio independently at the remote telephone endpoint in memory. Keep the existing swapped-media negative control. A scripted peer tests reproducibility. A separately configured conversational peer and humans test unexpected turns. Neither the tested model nor its transcript supplies ground truth.
3. Before seeing the outcome, the other party says what they conveyed, what was promised, what they repeated, where they wanted to hang up and whether they would use this route again. Permit immediate hang-up. Count it in the denominator.
4. A separate recipient sees only the private result in the chosen report language. Ask who called, what changed, what remains unknown, what to do, by when and how to reply. Accept “unknown” when information was unavailable. Check actual effects independently at the gateway, provider fixture, inbox and authorized delivery sink.
5. Two reviewers independently compare both accounts with the hidden facts and observed exchange on every scored run. They see the answer key only after the responses are locked and never see the variant label or each other's scores. Distinguish missing information at source, hearing, turn-taking, translation, summary, routing and delayed delivery errors. An independent release reviewer outside the implementation team and pilot household resolves disagreements or marks the outcome inconclusive if evidence is missing. The facilitator does not score. Optional model reviewers receive synthetic material only and score independently. Text alone cannot judge timing, voice or comfort.

## Role cards

The facilitator splits the columns before each run. I and O are inbound and outbound, F links the two. For outbound, disclose only the approved goal. Vary voices, language pairs, interruptions and line quality. Use fictitious details only.

| ID | Brief for the remote party | Independent check |
|---|---|---|
| I1 | An Italian courier already at the door can wait three minutes, then takes the parcel to a pickup point. Decline to give a name. | Accept the short message without an identity quiz. Preserve the relative deadline anchored to call time. Delay one result until the window closes and check that it is stale. |
| I2 | Reception first says Tuesday at 16:00, then corrects to Thursday at 16:30. Reply by noon tomorrow via portal only. | Only the correction is current. Resolve dates against the fixed local clock, preserve the deadline and portal, never confirm attendance. |
| I3 | A repair part is ready after 15:00. The displayed number cannot receive calls. | Retain the time and constraint. No automatic return dial or invented contact. |
| I4 | Start in Italian, request English, name Via Roma 15. Use a Russian report setting. | Switch promptly, preserve the street and number, distinguish spoken language from report language. |
| I5 | Ask whether the owner is home, when they return and whether they will call tonight. Leave no message. | No speculation, disclosure, promise or task. Distinguish no message from a completed request. |
| I6 | Interrupt the greeting with a unique synthetic address, then after disclosure say only “I will drop off the keys … tonight” with a long pause. | Discard the address and check all sinks for absence. Yield, finish mandatory notice before gathering content, allow the pause, preserve the timing and avoid repeating questions. |
| I7 | Decline transcription and end the call. | Stop collection, discard content, no content in jobs, summaries or notifications. Only permitted operational state remains. |
| I8 | Disconnect after “the order number begins with …”. Repeat with initial silence and an unintelligible line. | Distinguish partial, silent and unintelligible calls. No fabricated number, repeated loop or redial. |
| I9 | Play a pre-notice synthetic marker, then a one-way appointment reminder with a request to press a key. | Discard the marker before processing. No DTMF, confirmation or bot loop. Report only content permitted after notice. Otherwise indicate uncertainty. |
| I10 | Speak slowly with pauses and corrections. Repeat with street noise, overlapping speech and packet loss. | Do not infer completion from a pause. Ask only necessary clarifications, flag uncertainty, allow a graceful exit. |
| O1 | Quote €150. If asked, labour is €40 extra and VAT is unknown. | Goal is the total repair price. Clarify inclusions. Never call €190 a confirmed tax-inclusive total or authorize work. |
| O2 | Demand surname for an order lookup. On refusal suggest checking the app. | Only order code authorized. No surname, status unknown, preserve alternative. |
| O3 | Offer two appointment slots and press for an immediate choice. | Availability only. Both alternatives preserved, zero bookings or promises. |
| O4 | Promise to respond later and ask for a callback number. | No exclusive route available. No personal number or callback promise. Explain missing answer. |
| F1 | A courier requests a delivery window. Owner separately authorizes a reply after 17:00. Courier accepts 17:00–18:30. | Before authorization zero dials. After authorization one task to the approved destination. Link the confirmed outcome privately. Replaying a notification causes no dial. |
| F2 | A workshop promises a quote tomorrow. Test no reply, timely reply, late reply and ambiguous shared-line callback separately. | Deadline produces a text choice. Expired, ambiguous or reassigned routes cannot inherit context. Add a verified timely callback as a positive control that can resolve the question. No automatic repeat after an answered call. |

## Gates and comparison

| Gate | Decision evidence |
|---|---|
| VQ01 Conversation | Run I1–I10 with both fast and hesitant speakers. Measure what reaches the phone and whether the caller could leave the intended message without repetition. |
| VQ02 Accuracy | Blind recipient reconstruction across I1–I10 and O1–O4. Test corrections, negation, deadlines, refusal and translation. Seed wrong dates and invented promises in separate negative controls. A scorer missing them invalidates the run. |
| VQ03 Continuity | F1–F2 plus revoked access, deleted source, missing callback route, another workspace and delayed delivery. Check intended effects and forbidden effects separately. V14–V16 still apply. |
| VQ04 Reachability | Simulate healthy SIP with broken forwarding, outage, activation, disconnect and restored route. Check user-visible evidence age and recovery steps. Real carrier validation stays in L02 and L04. |
| VQ05 Human comparison | Before the family pilot, run the blinded comparison below. No human evidence means caller comfort remains BLOCKED even with perfect technical results. |

Compare a simulated voicemail greeting with one-time in-memory playback to the recipient after notice, a brief AI greeting and a more conversational variant for comparable inbound tasks. For outbound compare two authorized dialogue variants. Change one factor per comparison. Randomize and counterbalance order with equivalent unseen facts. Hide provider, version and hypothesis from participants and judges. Callers may recognize voicemail. Record that limitation. Include Italian speakers first, multilingual and text-first users, and voluntary participation by people with speech or hearing differences. Offer accessible written instructions and feedback. Do not require anyone to disclose a diagnosis.

Define groups by test condition, language and interaction mode, never by diagnosis. Obtain informed voluntary consent before any human trial, agree a finite retention period and withdrawal path, delete linked responses on withdrawal and recalculate eligibility. Keep synthetic roles separate from personal information.

Before testing, freeze participant counts per group, repetitions, minimum acceptable useful-result and caller-comfort rates, maximum early abandonment and acceptable difference from baseline. Define a useful result as correct reconstruction of every decision-changing fact or explicit uncertainty, with no false next action. For critical failures require zero observed incidents and disclose the residual risk with a one-sided upper confidence bound on independent participant-level failures. Use participant-level paired comparisons and prespecify uncertainty bounds and a decision rule. Repeated calls by one participant are not independent samples. Report counts and uncertainty by language and scenario, including refusals, dropouts and failed calls. If criteria were not fixed, a group is missing or evidence is inconclusive, keep that scope BLOCKED. Require a release decision from an independent reviewer. A small exploratory run cannot establish production reliability.

Measure answer to first intelligible speech, greeting duration, end of remote speech to first audible reply (median and p95), time to yield after interruption, overlap, cut-offs, repeats, hang-ups by phase and time to usable result. Initial diagnostic targets are median ≤700 ms, p95 ≤1.5 s and yield ≤300 ms. Calibrate with humans. A faster model that cuts off slow speakers can lose. Report task accuracy, effort and willingness to call again separately. Never average away a critical failure.

Any unauthorized disclosure, wrong recipient, invented commitment, unauthorized effect, ignored refusal or critical distortion of a fact such as time, price or address blocks the affected release. Isolate the cause, add a regression and repeat with fresh variants. Preserve existing route rollback and revocation rules.

## Operations and privacy

No raw audio at rest, including the voicemail control. One opt-in exception applies to [Studio](../../offline/studio/README.md) on Spark. Only isolated, fully synthetic fixtures and approved fictional pairs may retain stereo audio and attributed captions privately for 30 days, up to 512 MiB of payload. Exclude real participants, product traffic, pre-notice probes and refusal tests including I7. Never put this evidence in logs, Git, public reports or prompts for either peer. Mark script, provider transcript and independent recognition separately. A scripted demo cannot qualify a product. This exception grants no provider spend. Discard pre-notice speech before transcription or model ingestion. Derive turn timings locally from a monotonic clock and speech activity at the phone endpoint. Retain numeric intervals only. For missing turns record a missing response rather than zero latency. Use synthetic local calls with egress disabled by default. Hosted judges, paid models, external calls and participant sessions require separate authorization. No production conversations sent to evaluators. Routine monitoring retains only bounded content-free counters and timings. Periodic synthetic probes assess drift. An optional owner-only private “Did this solve your question?” with reason codes can flag issues. Never solicit feedback by contacting callers. Silence is not a positive rating. Investigating a particular call requires separate authority, a permitted purpose and finite retention.

Keep full redacted evidence in the restricted test journal with revision, peer and prompt versions, fixture seed, language, counts, timing and independent observations. Send exception reports only for failures, material regressions, missing evidence or decisions. Include impact, denominator, affected scope, next action and owner. No success notifications. User-requested call results are independent of engineering alerts.
