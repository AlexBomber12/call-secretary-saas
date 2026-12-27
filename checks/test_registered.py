"""Offline T04/T16. Check routing before AGI can send any admission."""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gateway"))
import registered as r

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))
import inbound


class Registered(unittest.TestCase):
    def test_only_exact_extension_is_provisioned(self):
        config = Path(r.__file__).with_name("registered.inc").read_text()
        extensions = [
            s.split(",")[0] for s in config.splitlines() if s.startswith("exten")
        ]
        self.assertEqual(extensions, ["exten => " + r.DID, "exten => s"])

    def test_verification_hangup_correlated(self):
        from caller import verification_ack

        packet = (
            "BYE sip:anonymous@127.0.0.1:5061 SIP/2.0\r\n"
            "Via: SIP/2.0/UDP 127.0.0.1:5060;branch=z9hG4bKprobe\r\n"
            "From: <sip:fixture@localhost>;tag=pbx\r\n"
            "To: <sip:anonymous@localhost>;tag=phone\r\n"
            "Call-ID: pending\r\nCSeq: 91 BYE\r\nContent-Length: 0\r\n\r\n"
        )
        reply = verification_ack(packet, "pending", "phone")
        self.assertEqual(
            reply, packet.replace(packet.split("\r\n")[0], "SIP/2.0 200 OK")
        )
        for invalid in (
            packet.replace("pending", "previous"),
            packet.replace("phone", "phone2"),
            packet.replace("91 BYE", "91 INVITE"),
            packet.replace("BYE sip", "OPTIONS sip"),
        ):
            self.assertIsNone(verification_ack(invalid, "pending", "phone"))

    def test_isolation_before_build(self):
        project = "familytest"
        services = {
            k: {}
            for k in [
                "web",
                "browser",
                "asterisk",
                "peer",
                "acceptance",
                "postgres",
                "witness",
                "api",
                "voice",
            ]
        }
        services["acceptance"]["network_mode"] = "service:asterisk"
        services["browser"]["networks"] = {"default": {}}
        for key, target in (
            ("browser", "pilotbrowser"),
            ("asterisk", "registered-lab"),
            ("peer", "dialogue-lab"),
        ):
            services[key]["build"] = {"target": target}
        nets = {
            k: {"internal": True, "name": project + "_" + k}
            for k in ["default", "checkpoints"]
        }
        spec = {"services": services, "networks": nets, "volumes": {}}
        inbound.validate_lab(spec, project)
        for target, key, value in [
            (services["browser"], "ports", [443]),
            (services["asterisk"], "privileged", True),
            (nets["default"], "internal", False),
            (nets["default"], "name", "shared"),
            (services["voice"], "volumes", [{"type": "bind"}]),
        ]:
            before = target.copy()
            target[key] = value
            with self.assertRaises(ValueError):
                inbound.validate_lab(spec, project)
            target.clear()
            target.update(before)

    def test_idle_requires_exact_counts(self):
        self.assertTrue(inbound.idle("0 active channels\n0 active calls"))
        for rows in (
            "10 active channels\n0 active calls",
            "0 active channels\n10 active calls",
            "",
        ):
            self.assertFalse(inbound.idle(rows))

    def test_unregister_needs_both_observers(self):
        before = "pilot001 line1 A 120"
        after = before + "\npilot001 line1 A 0"
        status = " pilot/sip:127.0.0.1:5070 credential Unregistered"
        self.assertTrue(inbound.withdrawn(before, after, status))
        for a, b, c in (
            (after, after, status),
            (before, after.replace("A 0", "B 0"), status),
            (before, after, status.replace("Unregistered", "Registered")),
            (before, after, status.replace("5070", "5071")),
        ):
            self.assertFalse(inbound.withdrawn(a, b, c))

    def test_presentation_is_not_a_route(self):
        did = "+390600001"
        contact = "sip:" + did + "@127.0.0.1:5060;line=ab31"
        to = "sip:" + did + "@fixture.invalid"
        self.assertTrue(r.matches(did, contact, to))
        self.assertTrue(r.matches(did, contact, "<" + to + ">"))
        self.assertFalse(r.matches(did, contact, "<" + to))
        for dest, other in [
            (contact.replace("001", "002"), to),
            (contact, to.replace("001", "002")),
            (contact.split(";")[0], to),
            ("", to),
            (contact, ""),
            (contact + ";line=ab31", to),
            (contact, to + "\r\nTo: evil"),
            (contact.replace("001", "0010"), to),
        ]:
            self.assertFalse(r.matches(did, dest, other))

    def test_stale_actions_cannot_reopen(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            self.assertFalse(r.opened(root))
            r.transition(root, "arm")
            self.assertTrue(r.opened(root))
            with self.assertRaises(RuntimeError):
                r.transition(root, "arm")
            r.transition(root, "drain")
            self.assertFalse(r.opened(root))
            with self.assertRaises(RuntimeError):
                r.transition(root, "arm")
            self.assertFalse(r.opened(root))


if __name__ == "__main__":
    unittest.main()
