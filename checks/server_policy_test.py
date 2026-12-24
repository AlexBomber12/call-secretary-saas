"""Mutations of the resolved server rehearsal contract must fail before up."""

import copy
import unittest
import re
from unittest.mock import patch
from server_prep import check_ipv6, probe
from server_prep import ROOT, validate, resolved


class BuildInputs(unittest.TestCase):
    def test_all_embedded_text_is_explicitly_packaged(self):
        rules = (ROOT / "deploy/server/Dockerfile.dockerignore").read_text().splitlines()
        embedded = {
            "!" + (source.parent / path).resolve().relative_to(ROOT).as_posix()
            for source in (ROOT / "src").rglob("*.rs")
            for path in re.findall(r'include_str!\(\s*"([^"]+)"', source.read_text(encoding="utf8"))
        }
        self.assertIn("!openapi.json", embedded)
        self.assertTrue(embedded.issubset(rules), sorted(embedded.difference(rules)))
        self.assertEqual(embedded, {line for line in rules if line.startswith("!src/") and line.endswith((".txt",".json"))} | {"!openapi.json"})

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


class Routes(unittest.TestCase):
    def test_running_services(self):
        zero = "0" * 32
        prefix = f"{zero} 00 {zero} 00 {zero} ffffffff 00000001 00000000 "
        reject = prefix + "00200200 lo"
        check_ipv6("web", reject + "\n" + reject.replace(" 00 ", " 80 ", 1).replace("00200200", "00000001"))
        check_ipv6("web", "")
        for target in ("postgres", "witness", "web", "asterisk"):
            for entry in ("00000003 eth0", "00000001 eth1", "broken"):
                with self.subTest(target=target, entry=entry):
                    def read(name, *args):
                        if args[-1] == "/proc/net/route":
                            return "Iface Destination"
                        return reject + ("\n" + prefix + entry if name == target else "")

                    with patch("server_prep.inside", read), patch(
                        "server_prep.verify_db", side_effect=AssertionError("route missed")
                    ), self.assertRaisesRegex(ValueError, "IPv6"):
                        probe()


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
        bad = copy.deepcopy(self.spec)
        bad["networks"]["media"]["enable_ipv6"] = True
        with self.assertRaises(ValueError):
            validate(bad)
        for section, key in (("networks", "media"), ("volumes", "records")):
            bad = copy.deepcopy(self.spec)
            bad[section][key]["external"] = True
            with self.assertRaises(ValueError):
                validate(bad)


if __name__ == "__main__":
    unittest.main()
