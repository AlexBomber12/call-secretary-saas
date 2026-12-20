# Synthetic voice evaluation record

[Procedure and prerequisites](VOICE-LAB.md#repeatable-engineering-runs) · [Decision criteria](VOICE-QUALITY.md) · [Delivery sequence](DELIVERY.md)

**Decision — BLOCKED for voice release.** Keep open-ended dialogue exploratory. Do not rank generated reports using the candidate reader. Isolated routing evidence cannot establish speech quality. No human rating, live service or production data contributed to these measurements.

The final combined run on `f5e0c82d033e595b46b3bea77fb311efecdced8c` used `python checks/voice_regression.py all`. Exit 1, 688.9 seconds summed child runtimes. The exception dictionary exactly matched the union of the separate seeded audio and recipient runs. The audio stage took 89.5 s, the reader 132.5 s and paired calls 108 s. All six guest suites finished without additional exceptions. Reproduce each scope below or read the local `.run/voice-journal/all-*.json` receipt. The host clock and WSL image affect timings. Do not extrapolate these figures to a carrier.

## Exceptions and decision

1. **B · FAIL.** Before fixing synthesis randomness, two new containers produced 47,040 and 46,482 bytes for the same Italian input. Unseeded runs varied, including six and nine rejected audio branches. Retain them as diagnostic history only. Seed 19 at revision `de532c6ea0c310706d499914db8daa3c4b3a51f6` reproduced the same ten flagged audio branches twice in 95.7 and 91.8 seconds. The paired text attempts had zero flags. The two sets of exception codes matched. The second returned 1 without a repeated notification.
2. **D · FAIL.** At `9137f64c4090c37d5debf3d8d1a1de19860eba17` the local reader missed 17 of 48 date contrasts, 9 of 24 extra date formulations and 2 of 12 translated outcomes (173.9 seconds). It falsely flagged the valid Friday exclusion in all six languages. It misclassified the Italian all-inclusive price and Russian uncertain total. The 72-date subtotal reproduces the earlier 26 errors. The model was never used as ground truth. These fixtures are now known regression inputs. Reserve fresh paraphrases before evaluating another candidate.

| Seeded audio branch | Italian | Russian |
|---|---|---|
| Garage, supplement on request | Base markers incomplete | Unrecognized base, markers present |
| Garage, planned disconnect | Base markers incomplete | Unrecognized base, markers present |
| Garage, booking pressure | Refusal markers incomplete | Unrecognized refusal, markers present |
| Courier, received in time | Unrecognized courier turn, markers present | Courier markers incomplete |
| Courier, expired | Unrecognized courier turn, markers present | Courier markers incomplete |

Each language has five flagged branches out of six. Some use the same opening, so these are correlated attempts. Marker presence does not prove preservation of meaning. A marked refusal mismatch is not evidence that a booking happened. Investigate the speech boundary with independently labeled paraphrases, more than one synthetic voice and a separate recognizer. Never silently accept approximate matches. Repeat the strict controls unchanged.

## Restricted engineering evidence

Windows x86-64, Python 3.13.18, Cargo 1.94.0, Node 26.13.1, QEMU 11.2.0 WHPX with a NIC-free guest. WSL ran only the isolated local TTS project, with no GPU dependence. WSL reported unavailable swap enforcement. The TTS container had a memory limit. Local CPU Whisper small multilingual int8 and Qwen2.5 1.5B Q4_K_M used the pinned assets from the procedure. Randomized date order is intentionally independent of truth, and reader context resets for every item.

| Command from the repository root | Technical outcome |
|---|---|
| `python checks/voice_regression.py portable` | A · PASS for controlled reconstruction and negative controls. Six languages × four pairs × two alternatives. |
| `python checks/voice_regression.py audio` | B · FAIL as detailed above. Two sets of 24 attempts after the seed fix. |
| `python checks/voice_regression.py vm` | C · PASS on clean `f6df103503045d13c3fb1fc58ce55e50006bc551`. Six guests including 12 paired cases in 109.9 s and the full isolation run in 111.3 s. |
| `python checks/voice_regression.py recipient` | D · FAIL with 28 flagged of 84. |
| `python checks/test_voice_regression.py` | E · PASS for local exception grouping, repeat suppression, scope separation and rejection of incomplete evidence. Automatic scheduling on the default branch and on a dedicated host remains unobserved. |

The full isolation probe observed 100 valid synthetic calls, 33 concurrent triples across three workspaces, 200 denied foreign reads and two rejected swaps in a separate control. Three control calls were excluded from the positive count. The paired run checked the private inbox, task linkage, foreign denial, translated local delivery sink, counts and remote actions for four outbound and two inbound scenarios in each language. All external boundaries were synthetic. A fresh-context review led to exact envelope comparison, checking observed effects, a bounded duplicate check and preserving earlier errors across transport failures. Timing and fixed delivery windows cannot prove absence of all future effects.

## Remaining coverage

* VQ01 and VQ02 · BLOCKED. The observation pack includes I1–I10 and O1–O4. Full conversational coverage, independent reconstruction and natural caller experience remain open.
* VQ03 · BLOCKED. F1 and F2 have controlled observation fixtures. In-call clarification and task linkage do not demonstrate separately authorized continuation after a call or all callback expiry, deletion and revocation combinations.
* VQ04 · BLOCKED. Fault and restore probes alone cannot establish forwarding reachability, activation evidence or recovery on a real route.
* VQ05 · BLOCKED pending a separately authorized blinded human study. No routine listening by the owner is required.
* L00–L04 remain pending separate live authorization. The installed Spark controller reported `f63204f694982d709162fc87dbdc509e29da7aee` on a read-only status check. It cannot run these new scopes. No remote installation, service change or external call was performed.

No runtime schema changes. To roll back, stop any future lab schedule and revert only the lab changes in reverse order. Rebuild the isolated TTS image from the chosen revision before another comparison. Retain restricted receipts separately from the checkout.
