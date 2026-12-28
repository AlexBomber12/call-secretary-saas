"""Credential boundary checks, no sockets or real secrets."""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server/runtime"))
from inventory import prepare, select_sip, select_ai


class Inventory(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = {
            "sip": [
                {
                    "id": "alba-next",
                    "ingress": "alba",
                    "registrar": "sip.example.invalid",
                    "port": 5060,
                    "username": "sensitive-login",
                    "password": "sensitive-password",
                }
            ],
            "openai": [
                {
                    "id": "primary-v2",
                    "roles": ["live"],
                    "key": "sk-synthetic-only-placeholder",
                }
            ],
        }

    def test_account_is_exclusive_per_gateway_even_after_rotation(self):
        prepare(self.src, self.root, {"alba"})
        entry = dict(
            self.src["sip"][0],
            id="second",
            ingress="bravo",
            registrar="SIP.EXAMPLE.INVALID",
        )
        with self.assertRaises(ValueError):
            prepare({"sip": [entry], "openai": []}, self.root, {"bravo"})
        self.assertFalse((self.root / "bravo.sip").exists())
        entry.update(ingress="alba")
        prepare({"sip": [entry], "openai": []}, self.root, {"alba"})

    def test_publish_only_the_matching_generation_to_each_reader(self):
        for name in ("catalog", "openai", "alba.sip"):
            (self.root / "readers" / name).mkdir(parents=True)
        prepare(self.src, self.root, {"alba"})
        for name in ("catalog", "openai", "alba.sip"):
            folder = self.root / "readers" / name
            self.assertEqual(list(folder.iterdir()), [folder / "current"])
            self.assertEqual(
                json.loads((folder / "current").read_text()),
                json.loads((self.root / name).read_text()),
            )
            self.assertEqual(
                (folder / "current").stat().st_mode & 0o777,
                0o400 if name == "openai" else 0o444,
            )
        self.src["sip"][0]["id"] = "next"
        prepare(self.src, self.root, {"alba"})
        self.assertIn(
            "next",
            json.loads((self.root / "readers" / "alba.sip" / "current").read_text()),
        )
        self.assertNotIn(
            "sensitive", (self.root / "readers" / "catalog" / "current").read_text()
        )

    def test_isolation_and_rotation(self):
        prepare(self.src, self.root, {"alba"})
        api = (self.root / "catalog").read_text()
        self.assertNotIn("sensitive", api)
        self.assertNotIn("sk-", api)
        self.assertNotIn("sensitive", (self.root / "openai").read_text())
        self.assertNotIn("sk-", (self.root / "alba.sip").read_text())
        self.assertEqual(
            select_sip(self.root / "alba.sip", "alba-next", "alba")["username"],
            "sensitive-login",
        )
        self.assertEqual(
            select_ai(self.root / "openai", "primary-v2", "live"),
            self.src["openai"][0]["key"],
        )
        for function, args in [
            (select_sip, (self.root / "alba.sip", "alba-next", "other")),
            (select_ai, (self.root / "openai", "primary-v2", "report")),
            (select_ai, (self.root / "openai", "unknown", "live")),
        ]:
            with self.assertRaises(ValueError):
                function(*args)
        self.src["openai"][0]["key"] = "sk-changed-synthetic-placeholder"
        with self.assertRaises(ValueError):
            prepare(self.src, self.root, {"alba"})
        self.assertEqual(
            select_ai(self.root / "openai", "primary-v2", "live"),
            "sk-synthetic-only-placeholder",
        )
        self.src["openai"][0]["id"] = "primary-v3"
        prepare(self.src, self.root, {"alba"})
        self.assertEqual(
            select_ai(self.root / "openai", "primary-v2", "live"),
            "sk-synthetic-only-placeholder",
        )
        self.assertIn(
            "primary-v3", json.loads((self.root / "catalog").read_text())["live"]
        )

    def test_reject_ambiguous_or_unsafe_profiles_before_publish(self):
        for key, value in [
            ("registrar", "a\ntransport=tls"),
            ("username", "x;hi"),
            ("password", "bad"),
            ("id", "default"),
            ("id", "../escape"),
            ("port", False),
            ("ingress", "other"),
            ("unknown", "value"),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                prepare(
                    dict(self.src, sip=[dict(self.src["sip"][0], **{key: value})]),
                    self.root,
                    {"alba"},
                )
        with self.assertRaises(ValueError):
            prepare(dict(self.src, sip=self.src["sip"] * 2), self.root, {"alba"})
        self.assertFalse((self.root / "catalog").exists())


if __name__ == "__main__":
    unittest.main()
