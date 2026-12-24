import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))
import sufficiency as s


class Observers(unittest.TestCase):
    def test_strict_grounding(self):
        snap = dict(turns=[dict(assistant="their question"), dict(other="only  tomorrow")])
        for q, why in [("only tomorrow", "spacing"), ("their question", "assistant"),
                       ("next week", "absent"), ("ok", "length"), ("only  tomorrow", None)]:
            text = json.dumps(dict(gap="reply", quote=q))
            self.assertEqual(s.diagnose(snap, text), ("reply" if not why else None, why))
            self.assertEqual(s.decision(snap, text), "reply" if not why else None)
        self.assertEqual(s.diagnose(snap, '{"gap":"none","quote":"","quote":""}')[1], "duplicate")

    def test_text_transport(self):
        import observer_replay as o
        from unittest.mock import patch
        with patch.object(o, "save"), patch.object(o.transport, "HTTPSConnection") as conn:
            with patch.object(o, "once", lambda root, name, body, send: send(body)):
                with self.assertRaises(ValueError):
                    o.run(b"synthetic", ("case", {}))
            conn.return_value.request.assert_called_once()

    def test_budget_counts_uncertain_before_next_attempt(self):
        import wsl_lab
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for i in range(3):
                d = root / str(i)
                d.mkdir()
                (d / "summary.started").touch()
                for n in range(1, 5):
                    (d / f"check-{n}.started").touch()
            wsl_lab.observer_budget(root, 1, True)
            with self.assertRaises(ValueError):
                wsl_lab.observer_budget(root, 3, True)

    def test_arm_wiring(self):
        import product_provider as p
        from unittest.mock import patch
        provider = p.Provider("synthetic", Path("."))
        with patch.object(s, "assess") as assess:
            for arm in "AB":
                provider.configure_check(dict(experiment="observe2-v1", arm=arm))
                if arm == "A":
                    with self.assertRaises(ValueError):
                        provider.check(1, {})
                    assess.assert_not_called()
                else:
                    provider.check(1, {})
                    self.assertEqual(assess.call_args.kwargs, dict(legacy=False, model=p.OBSERVER))
            provider.configure_check(dict(experiment="blind1-v1", arm="A"))
            provider.check(1, {})
            self.assertEqual(assess.call_args.kwargs, dict(legacy=True, model=s.LUNA))

    def test_quarantined_disconnect(self):
        import product_provider as p
        status = dict(failure="ConnectionClosedError", phase="live", receipts={},
                      routes=["caller", "live", "plan"], partial_ms=39000)
        row = dict(experiment="observe1-v1")
        self.assertTrue(p.disconnected(row, status))
        for change in (dict(phase="summary"), dict(receipts={"live": {}}),
                       dict(routes=["plan"]), dict(failure="ValueError")):
            self.assertFalse(p.disconnected(row, {**status, **change}))
        self.assertFalse(p.disconnected({}, status))

    def test_refused_upgrade_requires_empty_media(self):
        import wsl_lab
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as td:
            d = Path(td)
            status = dict(failure="InvalidStatus", phase="caller", routes=["caller", "plan"],
                          receipts={}, recent_event_types={}, partial_ms=0,
                          location=["handshake:114", "parse:325", "process_response:142"])
            for p in ("claimed", "caller.started", "partial.jsonl", "events.jsonl"):
                (d / p).touch()
            (d / "socket").mkdir()
            (d / "partial.wav").write_bytes(bytes(44))
            (d / "status.json").write_text(json.dumps(status))
            self.assertTrue(wsl_lab.refused_upgrade(d))
            for change in (dict(failure="TimeoutError"), dict(receipts={"live": {}}),
                           dict(partial_ms=20), dict(location=[])):
                (d / "status.json").write_text(json.dumps({**status, **change}))
                self.assertFalse(wsl_lab.refused_upgrade(d))
            (d / "status.json").write_text(json.dumps(status))
            (d / "live.started").touch()
            self.assertFalse(wsl_lab.refused_upgrade(d))

    def test_paired(self):
        import observer_replay as o
        events = [dict(leg="live", event=s.IN, text="word " * 22 + ".", ms=n*4000)
                  for n in range(7)]
        jobs = list(o.pairs(None, events))
        self.assertEqual(len(jobs), 28)
        for n in range(1, 5):
            fixed = [body for arm, i, body in jobs if i == n and arm != "original"]
            self.assertEqual(len({b["input"] for b in fixed}), 1)
            self.assertEqual(len({b["model"] for b in fixed}), 3)
            self.assertTrue(all(not b["store"] for b in fixed))
            self.assertEqual(len({b["instructions"] for b in fixed}), 2)


if __name__ == "__main__":
    unittest.main()
