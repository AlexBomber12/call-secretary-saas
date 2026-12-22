import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))
from product_broker import Attempt, reserve


class Admission(unittest.TestCase):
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
