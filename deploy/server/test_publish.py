import tempfile
import unittest
from unittest.mock import patch
import publish as p


class Checks(unittest.TestCase):
    def test_owner_only(self):
        owner = "owner@example.invalid"
        a = p.application(owner)
        p.verify_access(a, a["policies"], owner)
        for key in ["destinations", "policies"]:
            bad = p.application(owner)
            bad[key].pop()
            with self.assertRaises(RuntimeError):
                p.verify_access(bad, bad["policies"], owner)
        for extra in [{"everyone": {}}, {"email": {"email": "other@example.invalid"}}]:
            bad = p.application(owner)
            bad["policies"][0]["include"].append(extra)
            with self.assertRaises(RuntimeError):
                p.verify_access(bad, bad["policies"], owner)

    def test_no_carrier_change(self):
        self.assertEqual(p.UPDATE[-2:], ["api", "web"])
        self.assertIn("--no-deps", p.UPDATE)
        conf = p.tunnel_config()["ingress"]
        self.assertEqual(conf[-1], {"service": "http_status:404"})
        self.assertEqual(conf[0]["hostname"], p.HOST)
        self.assertTrue(conf[0]["service"].startswith("https://"))
        self.assertNotIn("noTLSVerify", conf[0]["originRequest"])

    def test_order_and_rollback(self):
        for failure in ("none", "occupied", "public", "policy"):
            events = []
            email = "owner@example.invalid"
            state = {}
            def fake(path, method="GET", body=None):
                if path.startswith("/zones?"):
                    return [{"id": "z", "account": {"id": "a"}, "name":"alexbomber.com", "status":"active"}]
                if "/dns_records?" in path:
                    return [{"id":"other"}] if failure == "occupied" else []
                if path.endswith("/dns_records"):
                    self.assertIn("ready", events)
                    self.assertTrue(body["proxied"])
                    events.append("dns")
                    return {"id":"d"}
                if "/access/apps?" in path:
                    return []
                if path.endswith("/access/apps"):
                    state.update(body)
                    return {"id":"ap"}
                if path.endswith("/apps/ap"):
                    return state
                if path.endswith("/policies"):
                    return [] if failure == "policy" else state["policies"]
                if "/cfd_tunnel?" in path:
                    return []
                if path.endswith("/cfd_tunnel"):
                    return {"id":"t"}
                if path.endswith("/configurations"):
                    return {"config":p.tunnel_config()}
                if path.endswith("/token"):
                    return "eyJfixture"
                if path.endswith("/t"):
                    events.append("ready")
                    return {"name":p.NAME, "status":"healthy"}
                raise AssertionError(path)

            def public():
                if failure == "public":
                    raise RuntimeError("deliberate public failure")

            def command(args, **kw):
                events.append(args)
            with tempfile.TemporaryDirectory() as td, patch.multiple(p, DIR=p.Path(td),
                    preflight=lambda: "0|f|off", prepare=lambda _:None, private_input=lambda _:email,
                    api_client=lambda _:fake, run=command, local_check=lambda:None,
                    verify_public=public, ticket=lambda:events.append("ticket")), patch("builtins.input",return_value=""):
                if failure == "none":
                    p.publish(None)
                    self.assertIn("ticket", events)
                else:
                    with self.assertRaises(RuntimeError):
                        p.publish(None)
                    self.assertNotIn("ticket", events)
                if failure == "public":
                    self.assertEqual(events[-1], p.OLD + p.UPDATE)
                elif failure != "none":
                    self.assertEqual(events, [])

    def test_fail_closed(self):
        for state in ["1|t|off", "1|f|failed", "1|t|registered", ""]:
            with self.assertRaises(RuntimeError):
                p.offline(state)
        p.offline("2|f|off")


if __name__ == "__main__":
    unittest.main()
