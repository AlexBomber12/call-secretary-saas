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
