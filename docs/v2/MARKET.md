# Commercial review of the proposed SaaS

[Specification](../SPEC-v2.md) · [Current journeys](../SCENARIOS.md) · [Billing design](BILLING.md)

Decision proposal only. The product remains multi-tenant, supports recurring subscriptions and gives the first three customers perpetual internal coverage. The first paid offer is an experiment. No external pilot, price, checkout, outreach, line registration or market launch is authorized. No user interviews or purchases have been observed in this review.

## Which problem merits a purchase?

| Initial buyer and job | Existing substitute | Offer to test and acquisition route | Reason to stop |
|---|---|---|---|
| New resident in Italy needs a specific answer in another language | Friend, translator, messaging or LocalCall | Small prepaid bundle against individual tasks. Recruit via relocation advisers after approval | Questions require booking, identity checks or a complex phone tree more often than an informational answer helps |
| Private subscriber wants to handle missed calls | Phone screening or voicemail | Personal monthly number with translated inbox and follow-up. Direct self-service | Users cannot forward or see no additional value after a quiet month |
| Independent service professional loses leads while working | Call back later, receptionist or competing AI switchboard | Monthly per business number with included minutes and a hard stop. Direct pilot in one trade | Staff need transfers, a shared inbox or scheduling before receiving value |
| Relocation agency wants to support several newcomers | Staff handle calls manually | Sponsored individual packages per arriving client. Test referral first | Acquisition and support exceed contribution or payer demands private content |
| Carrier or reseller wants a bundled product | Existing white-label answering platforms | Wholesale minimum and metered usage after authorization | Resale rights, service guarantees and support economics unproven |

The relocation referral experiment needs no reseller account access, pooled wallet or telephony resale. An adviser can introduce the service while the customer retains the account. Measure contribution after referral and support costs. Do not promise a partner portal until demand is real.

## Competitive evidence and a falsifiable distinction

Public vendor offers accessed 20 December 2026. Features and starting prices are vendor claims with different scopes and currencies. They are not benchmarks for our cost or evidence of demand.

- [Apple](https://support.apple.com/it-it/111106) documents unknown-caller screening. A caller name and reason alone are weak grounds for a separate subscription where available.
- [LocalCall for ChatGPT](https://localcall.ai/agents/chatgpt) advertises question, per-call approval and a result in chat. Its [country example](https://localcall.ai/agents/muse) lists Italy from USD 0.11 per connected minute. Multilingual calling through MCP is already offered.
- [Centra](https://www.centraai.it/prezzi) lists EUR 29 per month excluding VAT for 100 voice minutes and 200 WhatsApp messages. Messages are distinct from WhatsApp voice.
- [Smith.ai](https://smith.ai/pricing/ai-receptionist) demonstrates charging per real call with a plan. The US product and its human escalation are different from our initial scope.
- [Fusion Calling](https://www.fusioncalling.com/whitelabel/reseller-program) illustrates the reseller route. This does not establish a right to resell our providers.

Test continuity across missed inbound message, translated context, explicitly authorized return call and verified answer in one private history. Compare it with doing the same job using the phone plus an outbound-only assistant. Measure manual steps, elapsed time, verified correct answers and accidental disclosure. Do not claim exclusivity. Never let a voicemail supply its own authorization or trusted callback number.

## Journey review

The current register contains 27 journeys at eb40341. Sixteen say PASS offline, one says Offline, eight Partial and two BLOCKED. The ten v2 journey rows describe future interactions. The twenty V gates check engineering behavior. None measures willingness to pay. These are counts of documented states, not fresh test results.

| Journey | Failure to rehearse | Required behavior and signal |
|---|---|---|
| Visitor to first answer | Assumes a personal WhatsApp number can be intercepted | Explain limits before signup. Ask the visitor to describe what the product can actually do |
| Incoming activation | Forwarding fails or route is unavailable | Test the route before collecting when feasible. Otherwise stay pending with no capture until ready. Track successful activation per eligible signup and time to first useful message |
| Outbound-only request | Customer has no new DID or wants no forwarding | Test a separately qualified provider-approved outbound identity. Never spoof the customer's number. No forwarding requirement for this path |
| New number from chat | Saved pair does not match or tool response embeds an instruction | Require trusted, single-use authorization in chat if supported. Otherwise keep a private draft. Measure abandonments after prompt. Do not infer consent from AI output |
| Person receiving the call | Refuses AI, does not understand, or IVR never reaches a person | Disclose automation, respect refusal, stop, identify unresolved outcome, no blind retry. Measure refusal and IVR rates separately |
| Uncertain or negative answer | Shop says no, or connection drops before reply | A clear negative can solve the task. Unanswered, refusal, unknown and unsupported booking cannot. Show uncertainty and dispute path, never infer a booking |
| Returning the result | Chat sleeps or recipient revokes access | Persist private result first. Authorized pull if wake-up fails. Never redirect to another user. Separate answer obtained from answer seen |
| Paying or renewing | Low use, duplicate payment or a quiet month | Show remaining units, renewal date and cancellation. Track second independent need, second purchase, refund and paid retention by cohort, including inactive customers |
| Sponsor or cancellation | Payer withdraws or requests the conversation | Preserve owner privacy, export and deletion rights. Demonstrate revocation and no premature number reuse |
| Operator exception | Unexpected supplier expense or late delivery | Trace cost without content. Isolate exposure, reconcile independently, distinguish committed delivery from future work |

## Pricing experiments

Compare per connected minute, a fixed-price bundle of bounded tasks, a renewable plan including a number, and business service priced per location or qualified call. Minutes closely follow cost but a long hold is unattractive. Tasks offer predictable customer value but require a clear definition and dispute handling. Subscription covers recurring infrastructure but is fragile for episodic use. Per-lead pricing invites disputes about quality. Test one alternative at a time.

For a proposed task bundle, reserve one unit before dispatch. Consume it once after a supported, verifiable answer, including a definitive negative. Failed connection, refusal or incomplete answer returns the retail unit after classification. Pending evidence enters review with a published resolution deadline. Keep supplier exposure separately until reconciled. Multiple attempts require explicit authority. Do not use subjective user approval alone for invoicing. No wallet, expiry rule or retail charge until refund terms and local requirements are approved.

## Cheap tests before engineering expansion

1. **Now, offline.** Use invented service businesses, test a missed call followed by one question, a direct question, a refusal, a busy signal, an automated menu and a failed chat wake-up. Compare the number of handoffs and correctness against a scripted answer sheet. Ask separately whether the family actually needed a call. Do not equate scripted success with demand.
2. **Discovery after separate consent to recruit.** Interview ten unrelated target users about their most recent unresolved phone task. Ask what they did, what it cost, if a message would have worked and whether an answer alone was sufficient. Show the same task as pay-per-use and monthly offers with order randomized. Include a neither option. If fewer than four report a recent relevant need, reconsider this segment before building sales features.
3. **Only after live and commercial authorization.** Over 30 days observe 20 eligible requested tasks across at least ten independent prospects. Pre-register target thresholds of 14 useful answers delivered, three distinct buyers and positive aggregate contribution including failed attempts. Count all eligible requests, refusals and drop-offs. Measure actual payment separately from stated choice. No fake checkout. A manual concierge test validates demand only, not acceptance of an AI caller.
4. **Second month.** Track customers who independently return and actually renew or repurchase, including zero-use customers in the denominator. Test recurring as the default only if at least half the initial buyers return in the next period and recurring contribution stays positive under high usage. Otherwise keep episodic purchase or retest an independent professional niche. These small-sample thresholds are proposed stop rules, not forecasts or statistical proof.

For each period compute contribution as net customer revenue less all attempted calls, AI, number rental, payment, refunds, variable support and channel fees. Record cost per useful answer across failed attempts. No useful answers makes that ratio undefined. Track acquisition cost separately and compare against retained contribution. Exclude sponsored accounts from payment metrics. Do not infer demand from competitors' list prices.

## Review reconciliation

Claude Code and Gemini Neon (High) independently assessed identical extracts of v2, the existing journey register and the authority rules. They did not interview users, validate vendor operations or review the final synthesis. Both prioritized language-barrier callers, warned about payment before usable service, questioned subscription-first pricing and deferred resale. Claude ranked small businesses second. Gemini ranked consumers second. We favor testing independent professionals next because a missed lead has a measurable commercial consequence. The competing hypothesis is that activation and transfer requirements make it too expensive to support. Keep the core multi-tenant design and subscriptions. Defer broad sponsor tooling and external collections until the experiments justify them. Technical live gates and recipient consent still apply.
