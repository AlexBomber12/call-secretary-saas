import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import review as r
import studio as s
from test_studio import Fake

VOICE = (b"\x00\x10" * 30 + b"\x00\xf0" * 30) * 16
REV = "c" * 40


def result(label="issue", at=40):
    data = {
        "verdict": label,
        "summary": "Call ended during clarification.",
        "evidence_ms": 0,
        "goal": "unknown",
        "remaining": "VAT",
        "attribution": "lab",
        "findings": [
            {"at_ms": at, "problem": "long silence", "change": "answer earlier"}
        ]
        if label == "issue"
        else [],
    }
    return {
        "model": "gpt-6.3-astra",
        "status": "completed",
        "usage": {"input_tokens": 120, "output_tokens": 30},
        "output": [
            {
                "type": "message",
                "role": "assistant",
                "content": [{"type": "output_text", "text": json.dumps(data)}],
            }
        ],
    }


class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "runs.db"
        t = s.Trace(REV, "garage", "it", ["gpt-live-1.2"] * 2)
        t.receipts = {0: 1, 1: 1}
        for a, b in [(0, 0), (0, 1), (1, 1), (1, 0), (0, 0), (0, 0), (0, 1)]:
            t.frame(VOICE if a else s.FRAME, VOICE if b else s.FRAME)
        t.caption(0, "NEVER_SEND_CAPTIONS", 0, 10)
        self.key = s.save(self.db, t, 100)
        self.data = s.get(self.db, self.key, 101)

    def test_owner_receipt_and_result(self):
        r.amend(
            self.db, self.key, 101, lambda meta: meta.update(termination="farewell")
        )
        for goal in ("achieved", "partial", "unresolved"):
            owner = result("ok")
            part = owner["output"][0]["content"][0]
            part["text"] = json.dumps(
                dict(
                    json.loads(part["text"]),
                    goal=goal,
                    remaining="" if goal == "achieved" else "cost",
                    evidence_ms=80,
                )
            )
            replies = iter([result("ok"), owner])
            saved = r.assess(
                self.db, self.key, 102, lambda body, replies=replies: next(replies)
            )
            self.assertEqual(saved["goal_result"], goal)
            self.assertEqual(saved["owner"]["state"], "complete")
            self.assertEqual(s.get(self.db, self.key, 103)["wav"], self.data["wav"])
        with patch.object(r, "completion", side_effect=ValueError):
            replies = iter([result("ok"), owner])
            with self.assertRaises(ValueError):
                r.assess(
                    self.db, self.key, 104, lambda body, replies=replies: next(replies)
                )
        last = s.get(self.db, self.key, 105)["reviews"][-1]
        self.assertEqual(last["owner"]["state"], "complete")
        self.assertNotIn("goal_result", last)

    def test_old_ok_is_no_proof(self):
        raw = result("ok")
        raw["output"][0]["content"][0]["text"] = '{"verdict":"ok","findings":[]}'
        with self.assertRaises(ValueError):
            r.read(raw, 40000)

    def test_cutoff_blocks_completion(self):
        self.assertEqual(
            r.completion(
                {"termination": "time_limit"}, {"goal": "achieved", "verdict": "ok"}
            ),
            "inconclusive",
        )
        self.assertEqual(r.completion({}, {"verdict": "ok"}), "inconclusive")
        self.assertEqual(
            r.completion(
                {**self.data, "termination": "farewell"},
                {"goal": "partial", "verdict": "ok", "evidence_ms": 80},
            ),
            "partial",
        )
        self.assertEqual(
            r.completion(
                {**self.data, "termination": "farewell"},
                {"goal": "achieved", "verdict": "ok", "evidence_ms": 80},
            ),
            "achieved",
        )

    def test_fact_boundaries(self):
        for updates in (
            {"goal": "achieved", "remaining": "tax unknown"},
            {"goal": "partial", "remaining": ""},
            {"evidence_ms": 40000},
            {"summary": " "},
        ):
            raw = result("ok")
            part = raw["output"][0]["content"][0]
            part["text"] = json.dumps({**json.loads(part["text"]), **updates})
            with self.assertRaises(ValueError):
                r.read(raw, 40000)

    def test_silence_with_grounded_result(self):
        data = {**self.data, "termination": "silence"}
        self.assertEqual(
            r.completion(data, {"goal": "achieved", "evidence_ms": 80}), "achieved"
        )
        data["wav"] = data["wav"][:44] + bytes(len(data["wav"]) - 44)
        import hashlib

        data["wav_sha256"] = hashlib.sha256(data["wav"]).hexdigest()
        self.assertEqual(
            r.completion(data, {"goal": "achieved", "evidence_ms": 80}), "inconclusive"
        )

    def test_full_length_replay_fits_transport(self):
        import base64

        import control

        t = s.Trace(REV, "garage_job", "it", ["gpt-live-1.2"] * 2)
        t.receipts = {0: 181, 1: 181}
        for n in range(4500):
            t.frame(VOICE if n % 2 else s.FRAME, s.FRAME if n % 2 else VOICE)
        t.caption(1, "end", 179960, 180000)
        with self.assertRaises(ValueError):
            t.frame(VOICE, s.FRAME)
        key = s.save(self.db, t, 101)
        data = s.get(self.db, key, 102)
        self.assertEqual(data["duration_ms"], 180000)
        self.assertLess(len(base64.b64encode(data["wav"])), control.LIMIT)
        for body in r.prepare(data).values():
            self.assertLess(len(json.dumps(body).encode()), 24 * 1024 * 1024)

    def test_end_diagnostics(self):
        t = s.Trace(REV, "brakes", "it", ["gpt-live-1.2"] * 2)
        t.receipts = {0: 180, 1: 180}
        t.termination = "time_limit"
        t.caption(0, "Arrivederci!", 101400, 102000)
        t.caption(0, "\n\n", 102800, 103000)
        t.caption(1, "arrivederci.", 98200, 99000)
        t.pcm.extend(bytes(96000 * 103))
        t.frame(VOICE, VOICE)
        t.pcm.extend(bytes(96000 * 77 - 3840))
        data = s.get(self.db, s.save(self.db, t, 101), 102)
        outcome = r.plan(data)["ending"]
        self.assertEqual(outcome["last_signal_ms"], [103040, 103040])
        self.assertEqual(outcome["trailing_quiet_ms"], 76960)
        self.assertEqual(outcome["trailing_padding_ms"], 76960)
        self.assertTrue(outcome["mutual_goodbye"])
        self.assertEqual(outcome["recorded_stop"], "time_limit")
        self.assertEqual(r.completion(data, {"goal": "achieved"}), "inconclusive")

    def test_metrics(self):
        m = r.metrics(self.data)
        self.assertEqual(
            (m["overlap_ms"], m["longest_silence_ms"], m["secretary_first_ms"]),
            (40, 80, 40),
        )
        self.assertEqual(m["caller_active_ms"], 80)
        self.data["wav"] += b"x"
        with self.assertRaises(ValueError):
            r.metrics(self.data)

    def test_strict_output(self):
        bodies = r.prepare(self.data)
        for view, body in bodies.items():
            fmt = body["text"]["format"]
            self.assertTrue(fmt["strict"])
            self.assertEqual(fmt["type"], "json_schema")
            schema = fmt["schema"]
            self.assertFalse(schema["additionalProperties"])
            self.assertEqual(
                set(schema["required"]),
                {
                    "summary",
                    "remaining",
                    "attribution",
                    "goal",
                    "verdict",
                    "findings",
                    "evidence_ms",
                },
            )
            if view == "peer":
                self.assertEqual(schema["properties"]["goal"]["enum"], ["unknown"])
            else:
                self.assertIn("partial", schema["properties"]["goal"]["enum"])

    def test_blind_replay(self):
        with patch.dict(s.ROLES, garage=("changed", "changed")):
            pair = r.prepare(self.data, report="PRIVATE_REPORT", actions=["NO_BOOKING"])
        a, b = [json.dumps(pair[x]) for x in ("peer", "owner")]
        for hidden in ["PRIVATE_REPORT", "NO_BOOKING", "including labour"]:
            self.assertNotIn(hidden, a)
            self.assertIn(hidden, b)
        for body in [a, b]:
            for forbidden in [
                "gpt-live",
                REV,
                self.key,
                "NEVER_SEND_CAPTIONS",
                "changed",
            ]:
                self.assertNotIn(forbidden, body)
            self.assertIn("150 euros", body)
        self.assertEqual(
            pair["peer"]["input"][0]["content"][0],
            pair["owner"]["input"][0]["content"][0],
        )
        self.assertFalse(pair["owner"]["store"])
        self.assertEqual(r.plan(self.data)["requests_sent"], 0)

    def test_evidence_digest(self):
        item = r.assess(
            self.db,
            self.key,
            102,
            lambda body: result(),
            report="synthetic",
            actions=[],
        )
        self.assertEqual(
            item["requests"], r.plan(s.get(self.db, self.key, 103))["sha256"]
        )

    def test_late_caption(self):
        class Late(Fake):
            async def recv(self):
                event = json.loads(await super().recv())
                if "end_ms" in event:
                    event["end_ms"] = 5000
                return json.dumps(event)

        peers = [Late("one", VOICE), Late("two", VOICE)]
        key = asyncio.run(
            r.capture(
                self.db, REV, "garage", "ru", peers, ["gpt-live-1.2"] * 2, frames=4
            )
        )
        d = s.get(self.db, key, 102)
        self.assertEqual(d["omitted_captions"], 2)
        self.assertTrue(d["wav"])

    def test_verdict(self):
        for at in (-1, 280, True, 0.5):
            with self.assertRaises(ValueError):
                r.read(result(at=at), 280)
        with self.assertRaises(ValueError):
            r.read(result("unknown"), 280)
        self.assertEqual(r.read(result(), 280)["findings"][0]["at_ms"], 40)

    def test_review_once(self):
        sent = []

        def exchange(body):
            sent.append(body)
            if len(sent) == 2:
                raise TimeoutError
            return result()

        with self.assertRaises(TimeoutError):
            r.assess(self.db, self.key, 101, exchange)
        d = s.get(self.db, self.key, 102)
        self.assertEqual(d["reviews"][0]["peer"]["verdict"], "issue")
        self.assertEqual(d["reviews"][0]["owner"]["state"], "pending")
        with self.assertRaises(ValueError):
            r.assess(self.db, self.key, 103, exchange)
        self.assertEqual(len(sent), 2)

    def test_rejected_response_is_distinct_from_timeout(self):
        with self.assertRaises(ValueError):
            r.assess(self.db, self.key, 102, lambda body: result("over"))
        d = s.get(self.db, self.key, 103)
        self.assertEqual(d["reviews"][0]["peer"]["failure"], "invalid_response")
        self.assertEqual(d["reviews"][0]["owner"], {"state": "pending"})

    def test_another_judge_pass_without_redial(self):
        for now in [102, 103]:
            r.assess(self.db, self.key, now, lambda body: result("ok"))
        d = s.get(self.db, self.key, 104)
        self.assertEqual(len(d["reviews"]), 2)
        self.assertFalse(d["reviews"][0]["report_available"])
        self.assertEqual(d["wav"], self.data["wav"])
        self.assertEqual(s.listing(self.db, 100 + s.TTL), [])

    def test_untimed_caption(self):
        class Untimed(Fake):
            async def recv(self):
                event = json.loads(await super().recv())
                event.pop("start_ms", None)
                event.pop("end_ms", None)
                return json.dumps(event)

        peers = [Untimed("one", VOICE), Untimed("two", VOICE)]
        key = asyncio.run(
            r.capture(
                self.db, REV, "garage", "ru", peers, ["gpt-live-1.2"] * 2, frames=4
            )
        )
        d = s.get(self.db, key, 102)
        self.assertEqual(d["captions"], [])
        self.assertEqual(d["omitted_captions"], 2)

    def test_pair_without_captions(self):
        class VoiceOnly(Fake):
            async def recv(self):
                while True:
                    event = await super().recv()
                    if "transcript" not in event:
                        return event

        peers = [VoiceOnly("one", VOICE), VoiceOnly("two", VOICE)]
        key = asyncio.run(
            r.capture(
                self.db, REV, "garage", "ru", peers, ["gpt-live-1.2"] * 2, frames=4
            )
        )
        d = s.get(self.db, key, 102)
        self.assertEqual(d["captions"], [])
        self.assertEqual(r.plan(d)["views"], ["peer", "owner"])


if __name__ == "__main__":
    unittest.main()
