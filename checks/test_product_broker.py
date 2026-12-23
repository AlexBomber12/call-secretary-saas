import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))
from product_broker import Attempt, reserve


class Admission(unittest.TestCase):
    def test_astra_campaigns(self):
        from product_broker import astra_report
        for experiment in ("turns-v1", "timing-v1", "context-low-v1", "context-medium-v1"):
            self.assertTrue(astra_report(experiment))
        for experiment in (None, "sufficiency-v1", "context-fake-v1"):
            self.assertFalse(astra_report(experiment))

    def test_capture_survives_abrupt_process_exit(self):
        import subprocess, wave, json

        with TemporaryDirectory() as d:
            crash = """
import sys,os
from pathlib import Path
from product_broker import Partial
p=Partial(Path(sys.argv[1]))
for _ in range(10):p.frame(bytes(1920))
p.caption("realtime",dict(type="conversation.item.input_audio_transcription.delta",delta="before exit"))
os._exit(17)
"""
            result = subprocess.run(
                [sys.executable, "-B", "-c", crash, d],
                cwd=Path(__file__).resolve().parents[1] / "offline",
            )
            self.assertEqual(result.returncode, 17)
            with wave.open(str(Path(d) / "partial.wav"), "rb") as wav:
                self.assertEqual(len(wav.readframes(4800)), 19200)
            self.assertEqual(
                json.loads((Path(d) / "partial.jsonl").read_bytes())["text"],
                "before exit",
            )
            self.assertFalse((Path(d) / "result.json").exists())

    def test_partial_survives_without_success(self):
        from product_broker import Partial
        import wave, json

        with TemporaryDirectory() as d:
            root = Path(d)
            trace = Partial(root)
            trace.frame(b"\x01\x00" * 960)
            trace.caption(
                "live", {"type": "session.input_transcript.delta", "delta": "two"}
            )
            trace.caption(
                "live", {"type": "session.output_transcript.delta", "delta": "three"}
            )
            with wave.open(str(root / "partial.wav"), "rb") as wav:
                self.assertEqual(wav.getnframes(), 480)
                self.assertEqual(wav.getnchannels(), 2)
            events = [
                json.loads(line)
                for line in (root / "partial.jsonl").read_text().splitlines()
            ]
            self.assertEqual([x["text"] for x in events], ["two", "three"])
            trace.caption(
                "live",
                {
                    "type": "error",
                    "error": {"code": "invalid_request", "message": "NEVER"},
                },
            )
            log = (root / "events.jsonl").read_text()
            self.assertIn("invalid_request", log)
            self.assertNotIn("NEVER", log)
            with self.assertRaises(ValueError):
                trace.frame(b"x")
            trace.verify(b"\x01\x00" * 960 + bytes(1920))
            with self.assertRaises(ValueError):
                trace.verify(bytes(3840))
            with self.assertRaises(ValueError):
                trace.verify(b"\x01\x00" * 1920)
            trace.close()
            self.assertFalse((root / "result.json").exists())
            with self.assertRaises(FileExistsError):
                Partial(root)

    def test_interruption_requires_vad_and_usage(self):
        from product_broker import Meter

        m = Meter()
        m.start("first")
        cancelled = dict(
            id="first",
            status="cancelled",
            status_details=dict(type="cancelled", reason="turn_detected"),
            usage=dict(input_tokens=2, output_tokens=3),
        )
        with self.assertRaises(ValueError):
            m.finish(cancelled)
        m.interrupt()
        for bad in (
            dict(usage=None),
            dict(status_details={"reason": "client_cancelled"}),
        ):
            with self.assertRaises(ValueError):
                m.finish({**cancelled, **bad})
        m.finish(cancelled)
        with self.assertRaises(ValueError):
            m.receipt()
        m.start("second")
        m.finish(
            dict(
                id="second",
                status="completed",
                usage=dict(input_tokens=3, output_tokens=5),
            )
        )
        self.assertEqual(m.receipt()["interrupted"], ["first"])
        self.assertEqual(len(m.receipt()["responses"]), 2)

    def test_unsettled_realtime(self):
        from product_broker import Meter

        m = Meter()
        done = {
            "id": "a",
            "status": "completed",
            "usage": {"input_tokens": 10, "output_tokens": 5},
        }
        with self.assertRaises(ValueError):
            m.finish(done)
        m.start("a")
        for u in (None, {}, {"input_tokens": True, "output_tokens": 1}):
            with self.assertRaises(ValueError):
                m.finish({**done, "usage": u})
        m.finish(done)
        with self.assertRaises(ValueError):
            m.start("a")
        m.start("b")
        with self.assertRaises(ValueError):
            m.receipt()
        m.finish({**done, "id": "b"})
        self.assertEqual(len(m.receipt()["responses"]), 2)

    def test_once_only_campaign(self):
        from product_provider import admit, schedule, summary_request

        rows = schedule()
        self.assertEqual(len(rows), 12)
        with TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaises((ValueError, FileNotFoundError)):
                admit(root, 0)
            reserve(root, 0)
            with self.assertRaises(ValueError):
                admit(root, 1)
            self.assertEqual(admit(root, 0), rows[0])
            with self.assertRaises(FileExistsError):
                admit(root, 0)
            with self.assertRaises(ValueError):
                admit(root, 1)
        for k in ("tools", "metadata", "previous_response_id"):
            with self.assertRaises(ValueError):
                summary_request(
                    dict(
                        model="gpt-6-luna",
                        store=False,
                        max_output_tokens=400,
                        reasoning={"effort": "none"},
                        instructions="Summarize",
                        input="{}",
                        **{k: "extra"},
                    )
                )

    def test_blind_review_uses_phone_and_real_report(self):
        import hashlib, io, json, wave
        from unittest.mock import patch
        from product_provider import Provider, schedule
        from test_review import result

        data = io.BytesIO()
        with wave.open(data, "wb") as w:
            w.setparams((2, 2, 24000, 0, "NONE", "NONE"))
            w.writeframes(bytes(960 * 8))
        wav = data.getvalue()
        with (
            TemporaryDirectory() as d,
            patch("transport.exchange", side_effect=[result(), result()]) as exchange,
        ):
            p = Provider("synthetic", Path(d))
            p.assess(
                schedule()[0],
                dict(
                    wav=wav,
                    wav_sha256=hashlib.sha256(wav).hexdigest(),
                    channels=["caller", "secretary"],
                    duration_ms=80,
                    termination="silence",
                    report="actual delivered text",
                    transcript=["hidden transcript"],
                ),
            )
            peer, owner = [json.dumps(c.args[1]) for c in exchange.call_args_list]
            self.assertNotIn("actual delivered text", peer)
            self.assertIn("actual delivered text", owner)
            for view in (peer, owner):
                self.assertNotIn("hidden transcript", view)
                self.assertNotIn("gpt-live", view)
                self.assertIn("data:audio/wav;base64", view)
            with self.assertRaises(FileExistsError):
                p.assess(
                    schedule()[0],
                    dict(
                        wav=wav,
                        wav_sha256=hashlib.sha256(wav).hexdigest(),
                        channels=["caller", "secretary"],
                        duration_ms=80,
                        termination="silence",
                        report="actual delivered text",
                    ),
                )
            self.assertEqual(exchange.call_count, 2)

    def test_isolated_stack(self):
        from product_stack import validate
        import copy

        base = {
            "networks": {
                "default": {"internal": True},
                "checkpoints": {"internal": True},
            },
            "services": {
                n: {}
                for n in (
                    "postgres",
                    "witness",
                    "api",
                    "voice",
                    "asterisk",
                    "peer",
                    "acceptance",
                    "web",
                )
            },
        }
        base["services"]["acceptance"]["network_mode"] = "service:asterisk"
        validate(base)
        for key, value in (
            ("privileged", True),
            ("ports", [8000]),
            ("volumes", [{"type": "bind"}]),
            ("network_mode", "host"),
            ("devices", ["gpu"]),
            ("cap_add", ["NET_ADMIN"]),
        ):
            bad = copy.deepcopy(base)
            bad["services"]["peer"][key] = value
            with self.assertRaises(ValueError):
                validate(bad)
        base["networks"]["default"]["internal"] = False
        with self.assertRaises(ValueError):
            validate(base)

    def test_confirmed_headroom_preserves_unknown_spend(self):
        import json
        from product_provider import admit

        with TemporaryDirectory() as d:
            root = Path(d)
            for invalid in ("remaining-29.99", "remaining-30.01", None, "yes"):
                with self.assertRaises(ValueError):
                    reserve(root, invalid)
            reserve(root, "remaining-30.00")
            path = root / "reserved.json"
            ledger = json.loads(path.read_bytes())
            self.assertIsNone(ledger["prior"])
            self.assertEqual(ledger["owner_confirmed_remaining"], 30_000_000)
            for field, value in (
                ("held", 1),
                ("prior", 0),
                ("owner_confirmed_remaining", 29_999_999),
            ):
                path.write_text(json.dumps({**ledger, field: value}))
                with self.assertRaises(ValueError):
                    admit(root, 0)
            path.write_text(json.dumps(ledger))
            self.assertEqual(admit(root, 0)["lang"], "it")
            with self.assertRaises(FileExistsError):
                reserve(root, 0)

    def test_decline_external_work_only_on_peer(self):
        from product_broker import PeerBoundary

        p = PeerBoundary()
        event = {
            "type": "session.delegation.created",
            "delegation": {"id": "del_123", "extra": "untrusted"},
        }
        with self.assertRaises(ValueError):
            p.handle("live", event)
        reply = p.handle("caller", event)
        self.assertEqual(reply["delegation_id"], "del_123")
        self.assertNotIn("untrusted", str(reply))
        self.assertEqual(reply["type"], "session.instructions.append")
        with self.assertRaises(ValueError):
            p.handle("caller", event)
        with self.assertRaises(ValueError):
            p.handle("caller", {"type": "session.delegation.video.delta"})

    def test_interrupted_audio_review_is_blind_and_never_promoted(self):
        import json
        from unittest.mock import patch
        import product_provider as p
        from product_broker import Partial

        row = p.schedule()[1]
        with TemporaryDirectory() as d:
            root = Path(d)
            partial = Partial(root)
            for _ in range(51):
                partial.frame(bytes([0, 0, 0, 0, 0, 8, 0, 8]) * 240)
            partial.close()
            (root / "status.json").write_text(
                json.dumps({"partial_ms": 1020, "failure": "MissingFinalTranscript"})
            )
            seen = []

            def exchange(_, body):
                seen.append(json.loads(body["input"][0]["content"][1]["text"]))
                return {}

            with (
                patch.object(p.transport, "exchange", exchange),
                patch.object(
                    p.review,
                    "read",
                    return_value={"goal": "achieved", "evidence_ms": 10},
                ),
            ):
                p.Provider(None, root).assess_partial(row)
                self.assertEqual(len(seen), 2)
                self.assertNotIn("goal", seen[0])
                self.assertIsNone(seen[1]["report"])
                for view in p.review.VIEWS:
                    answer = json.loads((root / (view + ".json")).read_bytes())
                    self.assertEqual(answer["completion"], "inconclusive")
                self.assertFalse((root / "result.json").exists())
                with self.assertRaises((ValueError, FileExistsError)):
                    p.Provider(None, root).assess_partial(row)
                self.assertEqual(len(seen), 2)

    def test_no_review_for_unverified_or_short_media(self):
        import product_provider as p
        import json

        with TemporaryDirectory() as d:
            root = Path(d)
            for failure in ("InvalidStatus", "MissingFinalTranscript"):
                (root / "status.json").write_text(
                    json.dumps(dict(failure=failure, partial_ms=0))
                )
                with self.assertRaises(ValueError):
                    p.Provider(None, root).assess_partial(p.schedule()[1])

    def test_deadline_is_visible_to_both_reviewers_and_cannot_pass(self):
        import hashlib, io, json, wave
        from unittest.mock import patch
        import product_provider as p

        audio = io.BytesIO()
        with wave.open(audio, "wb") as w:
            w.setparams((2, 2, 24000, 0, "NONE", "NONE"))
            w.writeframes(bytes(3840))
        data = audio.getvalue()
        evidence = dict(
            wav=data,
            wav_sha256=hashlib.sha256(data).hexdigest(),
            channels=["caller", "secretary"],
            duration_ms=40,
            report="test",
            termination="time_limit",
        )
        seen = []

        def exchange(_, body):
            seen.append(
                json.loads(body["input"][0]["content"][1]["text"])["termination"]
            )
            return {}

        with (
            TemporaryDirectory() as d,
            patch.object(p.transport, "exchange", exchange),
            patch.object(
                p.review, "read", return_value={"goal": "achieved", "evidence_ms": 1}
            ),
        ):
            root = Path(d)
            p.Provider(None, root).assess(p.schedule()[1], evidence)
            self.assertEqual(seen, ["time_limit", "time_limit"])
            for view in ("owner", "peer"):
                self.assertEqual(
                    json.loads((root / (view + ".json")).read_bytes())["completion"],
                    "inconclusive",
                )

    def test_cutoff_needs_both_sessions_and_exact_frame_count(self):
        from types import SimpleNamespace

        a = Attempt({"profile": "gpt-realtime-2.1"}, None)
        a.partial = SimpleNamespace(frames=5950)
        a.identities.update({"one", "two"})
        self.assertFalse(a.phone_cutoff())
        a.receipts["caller"] = {"seconds": 120}
        self.assertTrue(a.phone_cutoff())
        a.partial.frames -= 1
        self.assertFalse(a.phone_cutoff())

    def test_partial_is_not_proof_of_live_timeout(self):
        a = Attempt({"profile": "gpt-live-1.2"}, None)
        a.identities.update({"one", "two"})
        a.receipts["caller"] = {"seconds": 80}
        self.assertFalse(a.close_overdue(100))
        a.close_started["live"] = 95
        self.assertFalse(a.close_overdue(100))
        self.assertTrue(a.close_overdue(103))
        a.receipts["live"] = {"seconds": 80}
        self.assertFalse(a.close_overdue(103))

    def test_budget_and_replay(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            for previous in (-1, 100_000_000, True):
                with self.assertRaises(ValueError):
                    reserve(root, previous)
            reserve(root, 0)
            with self.assertRaises(FileExistsError):
                reserve(root, 0)

    def test_untrusted_or_duplicate_connections(self):
        a = Attempt({"profile": "gpt-live-1.2"}, None)
        for k in ("realtime", "caller", "evidence", "url"):
            with self.assertRaises(ValueError):
                a.admit(k)
        a.admit("plan")
        a.admit("live")
        a.admit("caller")
        for k in ("plan", "live", "caller", "realtime", "evidence"):
            with self.assertRaises(ValueError):
                a.admit(k)


if __name__ == "__main__":
    unittest.main()
