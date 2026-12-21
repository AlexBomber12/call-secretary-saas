"""Mutations of the resolved server rehearsal contract must fail before up."""

import copy
import unittest
import re
from server_prep import ROOT, validate, resolved


class BuildInputs(unittest.TestCase):
    def test_only_embedded_notices_are_allowed(self):
        source = (ROOT / "src/bin/voice.rs").read_text()
        names = set(re.findall(r'include_bytes!\("\.\./fallback/([^"]+)"\)', source))
        self.assertTrue(names)
        rules = (ROOT / "deploy/server/Dockerfile.dockerignore").read_text().splitlines()
        self.assertEqual(
            {rule for rule in rules if rule.startswith("!src/fallback")},
            {"!src/fallback/" + name for name in names},
        )
        for name in names:
            self.assertTrue((ROOT / "src/fallback" / name).is_file())


class Isolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = resolved()
        validate(cls.spec)

    def test_reject_unsafe_edits(self):
        for service, key, value in [
            ("web", "ports", [{"target": 8080, "published": "80"}]),
            ("api", "environment", {"MODE": "synthetic"}),
            ("voice", "stop_grace_period", "10s"),
            ("api", "stop_grace_period", "5m20s"),
            ("voice", "networks", {"edge": {}}),
            (
                "postgres",
                "volumes",
                [{"type": "bind", "source": "/var/lib", "target": "/data"}],
            ),
            ("web", "post_start", [{"command": "id", "privileged": True}]),
            ("api", "pre_stop", [{"command": "id"}]),
            ("postgres", "healthcheck", {"test": ["CMD", "true"]}),
            ("web", "profiles", ["probe"]),
            ("api", "profiles", []),
            ("voice", "devices", ["/dev/null"]),
            ("web", "logging", {"driver": "syslog"}),
            ("witness", "privileged", True),
            ("asterisk", "network_mode", "host"),
            ("api", "command", ["/bin/voice"]),
            ("voice", "cap_add", ["NET_ADMIN"]),
            ("api", "image", "example.invalid/unreviewed:latest"),
        ]:
            with self.subTest(service=service, key=key):
                bad = copy.deepcopy(self.spec)
                bad["services"][service][key] = value
                with self.assertRaises(ValueError):
                    validate(bad)

    def test_reject_shared_state(self):
        for section, key in (("networks", "media"), ("volumes", "records")):
            bad = copy.deepcopy(self.spec)
            bad[section][key]["external"] = True
            with self.assertRaises(ValueError):
                validate(bad)


if __name__ == "__main__":
    unittest.main()
