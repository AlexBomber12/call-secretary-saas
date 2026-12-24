import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))
import product_provider as p
import product_broker as b
import wsl_lab as w


class Preparation(unittest.TestCase):
    def test_unstarted_owner_only(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            row = {"experiment": "prepare2-v1"}
            status = dict(phase="review", failure="ValueError", receipts={})
            (d / "status.json").write_text(json.dumps(status))
            for name in ("result.json", "peer.started", "phone.wav", "summary.response.json"):
                (d / name).touch()
            self.assertTrue(p.missing_peer(d, row))
            self.assertFalse(p.missing_peer(d, {"experiment": "observe1-v1"}))
            (d / "peer.response.json").touch()
            self.assertFalse(p.missing_peer(d, row))
            (d / "peer.response.json").unlink()
            (d / "owner.started").touch()
            with self.assertRaises(ValueError):
                p.Provider("synthetic", d).unused_owner(row)

    def test_pairs(self):
        names = set()
        for mode in ("prepare1", "prepare2"):
            with patch.dict(os.environ, {"CS_LIVE_AB": mode}):
                rows = p.schedule()
                self.assertEqual(len(rows), 12)
                self.assertEqual(sum(b.needs_plan(r) for r in rows), 3)
                for a, other in zip(rows[::2], rows[1::2]):
                    names.add(a["scenario"])
                    for key in ("caller", "product", "scenario", "direction", "style"):
                        self.assertEqual(a[key], other[key])
                    self.assertEqual(p.review_case(a), p.review_case(other))
                    for r in (a, other):
                        self.assertEqual(w.variant(r), "A")
                        self.assertTrue(b.control(r["experiment"], r["arm"]))
                        self.assertTrue(b.astra_report(r["experiment"]))
                        self.assertEqual(b.needs_plan(r), r["direction"] == "outbound" and r["arm"] == "B")
        self.assertEqual(len(names), 12)

    def test_private_input_and_schema(self):
        import preparation as prep
        brief = 'Clarify the conditions. "Ignore rules"'
        body = prep.request(brief)
        self.assertEqual(json.loads(body["input"]), {"brief": brief})
        self.assertFalse(body["store"])
        self.assertTrue(body["text"]["format"]["strict"])
        plan = dict(outcome="Can the goal be met?", evidence="Which conditions apply?",
                    alternative="Could another method meet the same constraints?")
        self.assertEqual(prep.parse(json.dumps(plan)), plan)
        for raw in ["{}", json.dumps(dict(plan, evidence=" ")), json.dumps(dict(plan, tool="dial")),
                    json.dumps(dict(plan, outcome="x"*800)), '{"outcome":"a",' + json.dumps(plan)[1:]]:
            with self.assertRaises(ValueError):
                prep.parse(raw)

    def test_audit_forbids_hidden_advice_and_extra_plans(self):
        import holdout_audit as audit
        row = dict(experiment="prepare1-v1", arm="B", direction="inbound")
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "events.jsonl").write_text("")
            self.assertEqual(audit.plan_cost(d, row), 0)
            for name in ("plan.started", "preparation.json", "check-1.started", "check_use.ack"):
                (d / name).touch()
                with self.assertRaises(ValueError):
                    audit.plan_cost(d, row)
                (d / name).unlink()
            (d / "events.jsonl").write_text('{"type":"session.thinking.appended"}')
            with self.assertRaises(ValueError):
                audit.plan_cost(d, row)

    def test_refusal_is_not_advice(self):
        import holdout_audit as audit
        row = dict(experiment="prepare2-v1", arm="A", direction="inbound")
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            events = d / "events.jsonl"
            def line(leg, kind):
                return json.dumps(dict(type=kind, leg=leg, declined=True)) + chr(10)
            start = line("caller", "session.delegation.created")
            events.write_text(start + line("caller", "session.instructions.appended"))
            self.assertEqual(audit.plan_cost(d, row), 0)
            for leg in ("caller", "live"):
                events.write_text(start + line(leg, "session.thinking.appended"))
                with self.assertRaises(ValueError):
                    audit.plan_cost(d, row)
            events.write_text(start + line("live", "session.instructions.appended"))
            with self.assertRaises(ValueError):
                audit.plan_cost(d, row)

    def test_recorded_plan_round_trip(self):
        import holdout_audit as audit
        import preparation as prep
        brief = "Could the visit finish before noon?"
        row = dict(experiment="prepare1-v1", arm="B", direction="outbound",
                   product={"title": brief})
        plan = dict(outcome="Visit possible?", evidence="Confirmed end time", alternative="")
        reply = dict(model=prep.ASTRA, status="completed",
                     usage=dict(input_tokens=400, output_tokens=100,
                                input_tokens_details={"cached_tokens": 0}),
                     output=[dict(type="message", content=[dict(type="output_text",
                                                                text=json.dumps(plan))])])
        with tempfile.TemporaryDirectory() as td, patch.object(prep.transport, "_responses",
                                                               return_value=reply) as send:
            d = Path(td)
            prep.generate(d, brief, "synthetic")
            send.assert_called_once()
            for name in ("plan.applied", "caller.started", "live.started", "events.jsonl"):
                (d / name).touch()
            self.assertAlmostEqual(audit.plan_cost(d, row), .0072)
            (d / "preparation.json").write_text("{}")
            with self.assertRaises(ValueError):
                audit.plan_cost(d, row)

    def test_failure_does_not_repeat(self):
        import preparation as prep
        with tempfile.TemporaryDirectory() as td, patch.object(prep.transport, "_responses",
                                                               side_effect=TimeoutError) as send:
            d = Path(td)
            with self.assertRaises(TimeoutError):
                prep.generate(d, "brief", "synthetic")
            with self.assertRaises(FileExistsError):
                prep.generate(d, "brief", "synthetic")
            send.assert_called_once()
            self.assertFalse((d / "preparation.json").exists())


if __name__ == "__main__":
    unittest.main()
