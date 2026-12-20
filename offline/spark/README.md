# Spark synthetic voice lab

A separate Compose project for synthetic caller speech. No live calls, credentials, real recordings, voice cloning, production databases, existing container connections or shared model caches. The host prepares public assets separately. Only synthetic utterances enter the offline runtime. No ports, egress, GPU or background workers for synthesis. No product schema or provider changes.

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
