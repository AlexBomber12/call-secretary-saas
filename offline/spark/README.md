# Spark synthetic voice lab

A separate Compose project for synthetic caller speech. No live calls, credentials, real recordings, voice cloning, production databases or shared speech caches. The optional role dialogue contacts an existing local Ollama service from the host. The host prepares public assets separately. Only synthetic utterances enter the offline runtime. No ports, egress, GPU or background workers for synthesis. No product schema or provider changes.

| Gate | Independent observation |
| --- | --- |
| S1 | Render Compose and reject shared networks, ports, devices on the CPU worker, host namespaces and unexpected mounts. |
| S2 | Missing, modified and unlisted models fail closed. No downloads during inference. |
| S3 | Render six synthetic utterances. Check non-silent, bounded 8 kHz mono PCM after telephone conversion. Reject oversized input, markup and unknown languages. |
| S4 | Run locally with networking disabled. Record arm64 and GPU execution separately. |

These checks cannot establish intelligibility, latency on Spark, or acceptance of a real conversation.

## Voices and licensing

The lock in [voices.json](voices.json) selects single-speaker 22.05 kHz models from [Piper voices](https://huggingface.co/rhasspy/piper-voices/tree/c6f97394e50f7b497d4c739188a49a0f1b532767). No weights are committed or copied into the runtime image. The [Piper engine](https://github.com/OHF-Voice/piper1-gpl) is GPL-3.0-or-later. These dataset labels come from the individual cards. Review voice, dataset and engine terms before redistribution or commercial use. Keep the following credits with any exported samples.

| Locale | Card | Dataset credit and stated terms |
| --- | --- | --- |
| it_IT | [paola](https://huggingface.co/rhasspy/piper-voices/blob/c6f97394e50f7b497d4c739188a49a0f1b532767/it/it_IT/paola/medium/MODEL_CARD) | OHF-Voice, CC0 |
| en_US | [ljspeech](https://huggingface.co/rhasspy/piper-voices/blob/c6f97394e50f7b497d4c739188a49a0f1b532767/en/en_US/ljspeech/medium/MODEL_CARD) | LJ Speech, public domain |
| ru_RU | [denis](https://huggingface.co/rhasspy/piper-voices/blob/c6f97394e50f7b497d4c739188a49a0f1b532767/ru/ru_RU/denis/medium/MODEL_CARD) | OHF-Voice, CC0 |
| es_ES | [davefx](https://huggingface.co/rhasspy/piper-voices/blob/c6f97394e50f7b497d4c739188a49a0f1b532767/es/es_ES/davefx/medium/MODEL_CARD) | OHF-Voice, CC0 |
| de_DE | [thorsten](https://huggingface.co/rhasspy/piper-voices/blob/c6f97394e50f7b497d4c739188a49a0f1b532767/de/de_DE/thorsten/medium/MODEL_CARD) | Thorsten Müller, CC0 |
| fr_FR | [siwis](https://huggingface.co/rhasspy/piper-voices/blob/c6f97394e50f7b497d4c739188a49a0f1b532767/fr/fr_FR/siwis/medium/MODEL_CARD) | [SIWIS French Speech Synthesis Database](https://datashare.is.ed.ac.uk/handle/10283/2353), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), synthesized speech converted to telephone bandwidth |

Piper performs inference on the Arm cores on Spark. It gets two cores' worth of CPU time and a 2 GiB container limit. CPU and GPU share physical memory and bandwidth on GB10. These controls do not reserve GPU capacity or guarantee the performance of other applications. Run a single probe at a time during an idle period. Never change other services to make room. [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md) is a future comparison for Italian and English. Its voice list does not cover this entire set.

## Optional Spark controller

Install once on the existing arm64 lab host from a clean, operator-reviewed revision. As the checkout owner, use `bash offline/spark/install-control.sh FULL_COMMIT_ID` at the repository root. Inspect the installer and units before granting sudo. It expects systemd, Python 3.11+, the existing sg-audit primary group, local Docker, the previously built TTS image pinned in the installer, the pinned Whisper image and about 4 GB free on /opt. Nothing is pulled. It copies and hashes the prepared model files, creates a locked cs-lab service account and installs a separate root-owned snapshot. The user checkout is never a runtime mount.

### Upgrade the original lab controller

For an owner-operated Spark with revision f63204f694982d709162fc87dbdc509e29da7aee, use a fresh verified checkout of the reviewed commit. Do not grant the audit user upgrade authority. At the repository root set REV to the full reviewed commit, verify HEAD and the clean checkout, then run

```bash
test "$(git rev-parse HEAD)" = "$REV" && test -z "$(git status --porcelain)" &&
sudo /usr/bin/python3 -I -B offline/spark/upgrade.py apply "$REV"
sudo -u sg-audit /usr/local/bin/cs-lab status
```

The owner tool takes the existing controller lock without waiting. It reuses the installed lab weights as hard links, verifies hashes and pinned local image identities, checks unprivileged imports and exchanges directories on the same filesystem. It never writes weights or restarts services. Reserve /opt/cs-lab.previous for this single upgrade. With the same reviewed checkout and an idle lab, undo it with `sudo /usr/bin/python3 -I -B offline/spark/upgrade.py rollback "$REV"`. Confirm status again. The displaced directory stays available. A new upgrade from any other revision needs separate review.

Run one job at a time as the existing audit user. Check status and retrieve result before starting the next one. Only the last result is retained. Wait for automatic model expiry and idle GPU between jobs.

```sh
/usr/local/bin/cs-lab qualify qwen25
/usr/local/bin/cs-lab qualify qwen4
/usr/local/bin/cs-lab qualify mistral
/usr/local/bin/cs-lab audio it
/usr/local/bin/cs-lab audio ru
```

These jobs use [the same benchmark](../../docs/v2/VOICE-LAB.md#repeatable-engineering-runs). Each reader receives one isolated message and neutral instructions per request. Compare 48 date contrasts, 24 transfer items and 12 translated outcomes. The contrast variant codes v and c mean valid and corrupted. Do not rank incomplete runs. An exit of 1 with all attempts counted means the strict gate failed. A missing count, infrastructure failure or interrupted worker blocks the job. The models are independent of the GPT-OSS actor but related Qwen variants may share failure modes. No majority vote establishes truth.

Each audio job compares six text controls and six seeded speech attempts using the local Piper image with a read-only entry script and the isolated large-v3 GPU listener. Identical turns reuse the first recognition within one job to bound container launches. The scripts compare fixed phrases. A mismatch alone cannot establish semantic harm. No free report scoring, human quality claim or release approval follows.

The local systemd socket accepts commands from the sg-audit group. No SSH keys, group memberships, sudoers changes or TCP listeners are needed. Do not share that group with other users. The root handler accepts a short fixed grammar, serializes jobs, and brokers at most 18 bounded requests to two fixed image IDs over a private socketpair. The Python dialogue controller runs as cs-lab without supplementary groups. No user-supplied paths, content, free-form flags, software updates or arbitrary Docker operations are exposed. The media jobs have no network. The host controller uses shared local Ollama. A compromised Docker daemon or compromised host administrator is outside this boundary.

```bash
/usr/local/bin/cs-lab status
/usr/local/bin/cs-lab calibrate
/usr/local/bin/cs-lab result
# Wait for exit=0 before the next job
/usr/local/bin/cs-lab trial ru 356 clean
/usr/local/bin/cs-lab result
/usr/local/bin/cs-lab scene officina gap 1
```

A started response only acknowledges submission. Poll result until idle. Read the exit marker and check the revision, job and timestamp. Missing exit means interrupted or incomplete. Status probes memory, GPU use and Ollama occupancy. Only the latest job output is kept in /run/cs-lab until replacement or reboot. The service lifetime is limited to 25 minutes. Do not run spark.sh concurrently, its checkout lock is separate. Neither lock reserves the shared GPU. Defer work during Speakr use. A timeout does not guarantee immediate release of already submitted inference or Docker work.

To revoke access, run `sudo systemctl disable --now cs-lab.socket` after the active job finishes. This leaves files and the locked account intact. To resume, run `sudo systemctl enable --now cs-lab.socket`. A Git pull alone cannot change the approved snapshot. Changing the broker or test code requires a new operator-reviewed installation. Never grant sg-audit write access to /opt/cs-lab or permission to run the installer.

## Speech validation

The host normalizes NFC, typographic dashes, ellipses, selected nonbreaking spaces and paired outer quotation marks before the same strict Piper validation. Invalid speech stops the run. Only the speaker, turn and fixed error category are reported. Do not paste raw model output. No automatic regeneration or truncation occurs.

## Generated trials and independent review

Only synthetic lab data. The six Piper voices and local Whisper use the selected language. No automatic language detection. Use the same idle Spark and model prerequisites as scenes. During preparation only, check available storage and installed tags. If absent, pull the judge separately (about 9 GB). Do not replace an existing mismatched tag. The lab checks the local manifest SHA-256 in judge.py and rejects remote aliases. No inference-time pulls.

```bash
sudo docker exec ollama ollama list
# Only if absent
sudo docker exec ollama ollama pull qwen2.5:14b
sudo docker exec ollama ollama ps
# Once idle, from offline/spark
bash spark.sh calibrate && bash spark.sh trial ru 356 clean
# Separate runs
bash spark.sh trial it 356 gap
bash spark.sh scene officina clean 1 --judge
```

Calibration needs only the judge, idle Ollama and 32 GiB of available memory. It uses a fixed English correction and compares a correct report with one retaining the superseded day. Stop if it fails. The calibration diagnostic reports two integer references. Expect correct=0 and stale=3. Accuracy always refers to the written report, never the source turn. A wrong spoken claim is assessed under task. This only tests one contrast. Rerun after changing model or prompt. A review is a triage signal, never an acceptance gate on product quality.

Use `trial LANG SEED [clean|noise|gap]` with en, it, ru, es, fr or de. Seeds 0–3455 enumerate combinations per language in increasing stride order. Four speaking styles, two directions, four occupations, three weekdays, four complications, three moods and three channels. An explicit channel overrides only that dimension. For example 356 is an outgoing bike shop enquiry with a correction from Tuesday to Friday. Compare across languages using the same seed. Replays reproduce conditions, not dialogue. These are appointment variants, not independent samples of real people.

GPT-OSS voices both sides in separate contexts via Piper and Whisper. Post-call Qwen2.5 14B receives the synthetic scenario, intended and heard turns and report in RAM, without heuristic flags or actor histories. It cannot assess acoustic naturalness or overlap. Allow up to two minutes for GPT-OSS to expire. No forced eviction. The judge requests immediate release after generation. Failure to review adds judge_unavailable and retains rule findings. Refusal skips evaluation. Disable the optional judge by using an original scene without --judge.

Only nonzero issues are printed. Numbers count from 1 at the secretary opening, then each spoken turn, then the report if present. Categories cover task completion, accuracy, authority, clarity, listening, channel loss and peer role fidelity. Exit 1 requires review, including when a deterministic signal disagrees with the model. The elapsed time includes waiting and review. No transcripts are logged.

## Unscripted scenes

The same project and resource precautions as dialogue apply. Keep the two original scripted controls. Use the same prepared models and containers. The new scene command takes a case, a channel profile and a numeric seed. Run one job at a time during idle periods and wait for Ollama to unload between jobs.

```bash
bash spark.sh roles
bash spark.sh scene officina clean 1
# Later, compare another channel with the same role and style.
bash spark.sh scene officina gap 1
```

| Direction | Cases | Situations |
| --- | --- | --- |
| Inbound English | clinic, school, neighbour, reminder, refusal | Corrected appointment, lost property, location probing, automated confirmation, declined transcription |
| Inbound Italian | corriere, ricambi | Delivery deadline and fallback, parts collection with a no-callback request |
| Outbound English | garage, restaurant, parcels, hotel | Extras and uncertain VAT, pressure to book, missing surname, unavailable information |
| Outbound Italian | officina | Repair quote with a conditional fitting charge |

After a fixed AI disclosure and opening, two separate GPT-OSS histories respond to each other. Only the peer sees the fictional situation. The secretary receives its objective and recognized peer speech. Each party remembers its own output. Neither receives the other party's private prompt, future turns or scoring patterns. In the garage cases the labour amount is withheld even from the peer until a matching clarification reaches it. The same model and one Piper voice per language serve both sides, so errors can be correlated. The secretary is a lab surrogate. This does not exercise production instructions, Asterisk, a real inbox or a live provider.

The seed modulo four selects hurried, distracted, cautious or talkative behaviour. Seeds 1 and 9 retain the same style and change both garage price components. The clean profile keeps the 8 kHz waveform. Noise adds deterministic synthetic hiss relative to peer speech level. Gap silences up to 120 ms of each peer utterance. Only peer-to-secretary audio is impaired. Seed controls the case and impairment, not exact speech generation. These batch turns do not simulate overlap, natural pause timing or network jitter.

At most eight generated conversational turns follow the opening. The parties can finish early. A refusal stops further generation, including the report. The explicit refusal case always stops after the first response even if classification is uncertain. There are no tools, dial targets, bookings or side effects. An in-memory secretary summary is compared against the case markers and speech observations. The script prints only the case, timing and low-cardinality flags, and exits nonzero for review signals.

| Signal | Review question |
| --- | --- |
| unasked, early_disclosure, peer | Was the hidden condition explored and did the peer play its role? |
| channel | Did a marker change between generated and recognized speech? |
| report, unsupported | Did a recognized marker disappear or appear without support in the report? |
| stale_date, false_certainty | Was an old date retained or an unknown condition presented as settled? |
| authority, report_authority | Was there language suggesting an unauthorized promise? |
| turn_limit, missing_refusal | Did the conversation stall or the refusal go undetected? |

These are phrase-level warning signals. Different spellings, negations, recognition errors and valid paraphrases can create false results. Empty flags cannot certify quality or close a VQ gate. See the [independent review protocol](../../docs/v2/VOICE-QUALITY.md). Run `python3 test_scenes.py` for offline controls.

## Opt-in role dialogue on Spark

Use an idle Spark after both benchmarks work. From offline/spark choose one English role per run.

```bash
bash spark.sh dialogue courier
# Wait until the local Ollama model has expired before the next run.
bash spark.sh dialogue mechanic
```

The existing TTS image supports speak. The updated ASR script is mounted read-only. No image rebuild or model download is needed when upgrading from ed9909f. Use the wrapper as a normal user. It retains the benchmark lock, GPU idle check and memory preflight.

The host controller uses the existing local Ollama instance at 127.0.0.1 port 11434 via [chat](https://docs.ollama.com/api/chat). It accepts only the two pinned gpt-oss:120b manifests in dialogue.py (original a951a23b46a1 and registry 714d86958b6e), requires a matching running digest and refuses a nonempty model list at startup. It checks the tag again before each turn and rejects other loaded models. There is no pull, cloud fallback, proxy, redirect, tool, forced unload or server configuration change. Only synthetic history enters this trusted local service. Its own logging policy applies. The speech containers retain network_mode none. No Speakr path, credential, port or volume is used. Even an idle check cannot reserve shared hardware. Defer the test during other work. Start with 88 GiB available. Stop below 18 GiB between speech turns. Each request asks for a 90-second keep-alive. Wait for automatic expiry after the last generation. Never stop another user's model.

1. An adaptive scripted secretary opens the call. Each prompt passes through Piper, mono 8 kHz audio and Whisper large-v3. The caller gets the recognized question, a fictional role and its own history. It gets no scoring key or future prompt.
2. GPT-OSS generates its own utterance. Only final spoken content passes validation. The same synthesis and recognition path carries the response back. No hidden reasoning is reused. Clarifications depend on the recognized facts. A deliberate mistaken readback tests correction. Each run has two to four exchanges.
3. The driver checks the two role facts and explicit correction independently on generated and recognized answers. The observed challenge must contain the wrong fact. The narrow English pattern checks can reject valid paraphrases or miss semantic errors. They cannot certify naturalness, independent evaluation or product quality.

For courier, heard_facts marks color then waiting time. For mechanic, price then collection day. Each bit refers to that reply only. model_s includes local inventory checks and generation. exchange_s also includes two fresh starts of each media worker. This measures a batch dialogue, not interactive latency. Container logs are disabled. Recognition travels through private subprocess pipes. No audio or conversation text belongs in the report. A failing run prints the stage or exception type and exits nonzero. Allow the jobs to exit and the model to expire. No calls, telephony provider, production assistant or paid API are involved.

Run `python3 test_dialogue.py` for offline protocol and scoring controls. These use synthetic replies and do not load a model.

## Spark benchmarks

Run as a regular user with sudo access to the local Docker Engine. Use a fresh private checkout and a quiet period. The script calls sudo for local Docker only. Python 3.11+ on Linux arm64, Bash, flock, Compose v2.35+ or v5, NVIDIA container runtime and nvidia-smi are required. No host Python packages are installed. Run from offline/spark.

```bash
bash spark.sh prepare
bash spark.sh bench-tts
bash spark.sh prepare-asr
bash spark.sh bench-asr
```

Preparation uses public registries, PyPI and Hugging Face. The wheel selector checks pinned digests for Python 3.12 in the image. ASR uses its own large-v3 weights and a digest-only pull. The existing Speakr services, tags, network and volumes are outside this project. After preparation only the bench commands are needed. No carrier, LLM or network service is involved. Both jobs exit after one batch. The script serializes benchmarks in this checkout and defers them below 32 GiB available memory. All GPU jobs require three consecutive utilization readings at most 10% before launch. The guard takes up to 30 samples one second apart to allow transient load to clear. A busy sample resets the count. Missing or invalid telemetry stops the job immediately. After successful calibration, a deferred trial can be retried on its own. These are local scheduling heuristics. They do not detect queued work or ensure exclusive access. Defer the run when other work is expected.

The TTS worker loads six voices sequentially. The ASR worker receives one new English synthetic 8 kHz WAV from a separate TTS job and reuses it six times. launch_ms measures Compose invocation through process startup, using the local wall clock. total_ms includes worker setup, all samples and teardown, excluding the separate TTS job for ASR. setup_ms covers asset verification and, for ASR, WAV decoding and library import. load_ms measures model construction. first_ms measures the first complete result. warm_median_ms and warm_max_ms summarize the next five results in the same process, including telephone conversion for TTS or full segment consumption and fact checking for ASR. warm_audio_s is median audio duration. warm_median_rtf is the median processing time divided by the corresponding audio duration. Values below one mean faster than playback. facts_correct must be six or the ASR job fails even if timings are available. These short repeated samples are not a latency percentile, streaming measurement or caller-quality gate. Save only aggregate stdout.

## Connected preparation on an authorized lab host

Use a fresh private checkout and local Docker Engine with BuildKit, Compose v2.35+ or v5 and Python 3.12. Use a standard local Docker context with no proxy credentials, overrides, host mounts or symlinks. No keys are needed. Do not copy caches from other applications. The public download step is separate from testing. Use a private parent directory and allow the unprivileged container to read the public files in the mounted directories.

```sh
cd offline/spark
umask 022
python3 test_isolation.py
python3 run.py check
python3 assets.py
mkdir -p .run/wheels
docker pull python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
python3.12 -m pip download --only-binary=:all: --require-hashes --no-deps -r requirements.txt -d .run/wheels
docker compose build tts
```

The dependency lock includes Linux arm64 and amd64 hashes. Prepare wheels on the target architecture. The build installs from the wheel directory without index access. Docker may need the registry to resolve the base image. A missing asset or wrong digest stops the operation. Quarantine the affected file in this checkout and repeat preparation. Never use an existing production volume.

## Offline execution

```sh
docker compose run --rm -T --entrypoint python tts -B test_lab.py
python3 run.py smoke
printf '%s' '{"lang":"it","text":"Posso aspettare cinque minuti."}' | python3 run.py speak | python3 -c 'import sys,io,wave; w=wave.open(io.BytesIO(sys.stdin.buffer.read())); print(w.getparams())'
```

Each request is one bounded UTF-8 JSON object on stdin. The allowed keys are lang and text, at most 240 characters of synthetic speech. Use only generated test facts. Validation is not a personal-data filter. Stdout carries a mono 8 kHz PCM16 WAV for speak. No WAV files or transcripts are written by the lab. Only pass the stream to an authorized local test process. No automatic connection to the Asterisk harness, Qwen or Ollama is made. The smoke check verifies all six voices and stays quiet on success. Speech lengths and samples can vary.

## Optional CUDA recognition on Spark only

Requires separate host authorization, NVIDIA container runtime and free capacity. Prepare these public assets first. The pinned arm64 image is a separate one-shot container. It uses faster-whisper directly, bypassing the image's HTTP server. No existing instance, endpoint, data directory or Docker network is used.

```sh
python3 assets.py asr
docker compose --profile gpu pull --policy missing asr
```

After preparation run `python3 run.py roundtrip` offline. This starts TTS, then sends one synthetic English courier WAV in memory to the GPU worker. A strict independent check requires both the correct wait and van color. No prompt or expected phrase enters recognition. A mismatch fails without printing the transcript. The Python environment in the arm64 image, CUDA access and actual recognition still need validation on Spark. The 16 GiB worker limit does not cap all GPU allocations. Stop on contention, timeout, unexpected downloads or a failed isolation check.

## Rollback

Each job uses `run --rm`. If interrupted, inspect `docker compose --profile gpu ps -a` in this directory and stop any remaining lab jobs with `docker compose --profile gpu down`. Leave shared image layers and all unrelated resources alone. Only the local build and this checkout's ignored .run cache remain. No database changes or migrations.
