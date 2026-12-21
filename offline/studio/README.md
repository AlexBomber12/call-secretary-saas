# Spark synthetic studio

An opt-in diagnostics companion for an existing cs-lab host. It cannot place calls, open paid sessions, import arbitrary recordings, access Speakr or recover earlier runs. Installation uses the existing pinned local Piper image and voices to prepare four fixed utterances. No change to cs-lab is required.

## Bootstrap

On Spark as the owner in the lab checkout, set REV to the reviewed full Git commit. Verify the origin first. Installation creates two service accounts, /opt/cs-studio, two private service state paths under /var/lib, /usr/local/bin/cs-studio, four Unix sockets with systemd services and an expiry timer. Reinstallation over existing paths is refused. If installation stops, inspect the failing step before retrying.

```bash
git fetch origin feature/spark-voice-lab &&
test "$(git rev-parse FETCH_HEAD)" = "$REV" &&
bash -c "$(git show "$REV:offline/studio/install.sh")" cs-studio "$REV"
```

The installer creates one Russian scripted conversation and reads status as sg-audit. The operator or sg-audit can then run

```bash
cs-studio status
cs-studio exam
cs-studio demo it
cs-studio list
cs-studio show "$ID"
cs-studio export "$ID"
cs-studio update "$NEW_REV"
cs-studio rollback "$NEW_REV" "$REV"
```

Use a 32-character ID from list. Export only in an empty private directory outside the checkout. The new ID directory contains dialogue.wav (24 kHz stereo PCM16, caller left and secretary right) and dialogue.json (source, revision, language, case, timing, captions and WAV hash). Exports are outside automatic expiry. Remove them when finished. Do not copy evidence into version control, public logs or CI artifacts. The owner and sg-audit group can retrieve evidence. Local SQLite uses file permissions, without application encryption. Expiry runs hourly and on access. At 512 records or 512 MiB of payload writes fail until space expires. Filesystem overhead, journal and exports are additional. Fixed synthetic input samples remain with the installation.

## Trust and rollback

The fetch service checks the requested SHA against the public GitHub feature/spark-voice-lab tip over HTTPS. Only studio.py, exam.py and their two test modules are fetched by SHA. Trust depends on repository write access and GitHub TLS. A digest check detects inconsistent staging. No arbitrary URL, branch, shell, credential or remote root operation is accepted. At 32 cached revisions the owner must review storage. Stale promotion requests and failed candidate tests cannot replace the active revision. Rollback requires the exact active and previous revisions and re-runs the tests.

The worker runs downloaded code in a disposable systemd sandbox with read-only code, fixtures, no network egress and no archive mount. The fixed controller validates worker results, owns the active pointer and stores evidence. Changes to trusted code, units, fixtures, credentials or provider access still need an owner-reviewed installation. This does not update the existing paid runner.

## Astra judge calibration

`cs-studio exam` prepares 16 independent Responses API request bodies in the offline worker. It returns counts, model, SHA-256 and zero sent requests. The digest covers the seed-33 request sequence including audio. Preparation uses the installed Piper fixtures and requires this version of the fixed controller. A successful dry run is not an Astra result.

- J1 checks six Russian and six Italian report comparisons. Each language includes valid and faulty reports about a corrected appointment, tax inclusion and authorization to book. Name the issue and the decisive source turn.
- J2 checks two Russian and two Italian WAVs. Trim source edges on 20 ms frames, reject flat or insufficient audio, and place a 400 ms or 4400 ms gap between identical utterances. Require detection above three seconds and onset localization within 750 ms. No transcript accompanies audio. This narrow timing check cannot establish naturalness, empathy or conversational quality.
- J3 requires exactly one valid answer per control and all 16 correct for this initial screen. Missing evidence, a wrong location, a false alarm or changed control material blocks qualification. A model always accepting reports misses eight defects. Count unparseable responses separately. Subsequent evaluation requires unseen variants.

`exam.evaluate` takes an injected exchange function. It never gives that function the answer key, any previous conversation or an ID. The offline tests supply deterministic responses. A separate authorized transport must enforce a reconciled spending ceiling, preserve usage receipts and stop on ambiguous acknowledgements without retry. This installation contains no such transport. See [OpenAI audio inputs](https://developers.openai.com/api/docs/guides/audio-understanding).

## Measurement boundary

The demo captions are the Piper script. The two-session bridge accepts already authorized sockets, sends separate private instructions and relays only opposite-side PCM in 40 ms frames. It requests close on both sides, limits silence and duration, and requires both usage receipts before archiving. The transport owner must close sockets and reconcile any missing receipt. The library uses provider caption timings and rejects incomplete or out-of-range timing. Provider text does not establish what the listener heard. Next connect independent Whisper replay per channel, test the actual provider event format and integrate a shared budget reservation for both sessions before any paid experiment. No production qualification follows from the bridge tests.

Run the following offline from the repository root. Run the final smoke check only on a disposable Ubuntu system with systemd. It creates temporary units and synthetic samples, checks promotion and rollback, exercises export and verifies that a candidate attempting an archive write cannot activate.

```bash
python3 -B offline/studio/test_studio.py
python3 -B offline/studio/test_control.py
python3 -B offline/studio/test_exam.py
bash -n offline/studio/install.sh
sudo bash offline/studio/smoke.sh
```
