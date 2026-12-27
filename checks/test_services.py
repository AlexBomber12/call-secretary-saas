import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server/runtime"))
from bot_transport import validate
from service_limits import Ledger


class Services(unittest.TestCase):
    def test_budget(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "ledger"
            x, y, z = ["00000000-0000-4000-8000-00000000000" + str(i) for i in range(3)]
            a = Ledger(path, 2, 3)
            lost = a.claim("live", x, 100)
            one = a.claim("live", y, 101)
            a.finish(one, {"seconds": 2})
            b = Ledger(path, 2, 3)
            self.assertFalse(b.available(102))
            self.assertRaises(ValueError, b.claim, "live", z, 102)
            self.assertRaises(ValueError, b.claim, "report", y, 102 + 86400 * 32)
            r = b.claim("report", y, 102)
            self.assertRaises(ValueError, b.claim, "report", y, 103)
            b.finish(r, {"input_tokens": 100, "output_tokens": 5})
            self.assertRaises(ValueError, a.finish, one, {"seconds": 4})
            self.assertTrue(b.available(86400 + 103))
            self.assertRaises(ValueError, b.claim, "live", x, 86400 + 104)
            b.claim("live", z, 86400 + 104)
            self.assertFalse(b.available(86400 + 105))
            self.assertEqual(b.pending(), [lost, 4])

    def test_bot_contract(self):
        body = {
            "chat_id": 42,
            "text": "Notice",
            "link_preview_options": {"is_disabled": True},
        }
        validate("sendMessage", body)
        validate("getMe", {})
        validate(
            "getUpdates",
            {"offset": 1, "timeout": 5, "limit": 20, "allowed_updates": ["message"]},
        )
        for method, payload in [
            ("sendMessage", dict(body, chat_id=-1)),
            ("sendMessage", dict(body, parse_mode="HTML")),
            ("getUpdates", {}),
            ("../sendMessage", body),
            ("setWebhook", {}),
        ]:
            with self.assertRaises(ValueError):
                validate(method, payload)


if __name__ == "__main__":
    unittest.main()
