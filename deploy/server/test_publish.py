import tempfile
import unittest
from unittest.mock import patch
import publish as p


class Checks(unittest.TestCase):
    def test_standalone(self):
        with tempfile.TemporaryDirectory() as td, patch.object(p,"DIR",p.Path(td)):
            token = p.DIR/"connector"
            token.write_text("fixture")
            good = ["a"*64,p.IMAGE,True,[{"Source":str(token),"Destination":"/run/secrets/connector","RW":False}],
                    "unless-stopped",["cs-site-tunnel-egress"],p.bridge()["services"]["site-tunnel"]["command"]]
            self.assertEqual(p.check_connector(good),good[0])
            for i, bad in enumerate(["", "other", False, [], "always", ["edge"], ["other"]]):
                with self.assertRaises(RuntimeError):
                    p.check_connector(good[:i]+[bad]+good[i+1:])

    def test_access_redirect(self):
        for status,domain in [(302,"owner.cloudflareaccess.com"),(302,"other.invalid"),(503,"")]:
            with patch.object(p.urllib.request,"build_opener") as client, patch.object(p.time,"sleep"):
                client.return_value.open.side_effect=p.urllib.error.HTTPError("url",status,"error",
                    {"location":"https://"+domain+"/cdn-cgi/access/login"},None)
                if domain.startswith("owner"):
                    p.verify_public(private_only=True)
                else:
                    with self.assertRaises(RuntimeError):
                        p.verify_public(private_only=True)

    def test_manual(self):
        for stop in ["access", "public", "none"]:
            history = []
            def verify(private_only=False):
                if stop == ("access" if private_only else "public"):
                    raise RuntimeError("no challenge")
            with tempfile.TemporaryDirectory() as td, patch.multiple(p, DIR=p.Path(td),
                    preflight=lambda: "0|f|off", prepare=lambda _:None,
                    standalone=lambda:"a"*64, run=lambda args,**kw: history.append(args),
                    local_check=lambda:None, verify_public=verify,
                    ticket=lambda:history.append("ticket")), patch("builtins.input",return_value=""):
                if stop == "none":
                    p.manual(None)
                    self.assertIn("ticket",history)
                    self.assertNotIn(p.OLD+p.UPDATE,history)
                else:
                    with self.assertRaises(RuntimeError):
                        p.manual(None)
                    self.assertNotIn("ticket",history)
                if stop == "access":
                    self.assertEqual(history,[])
                else:
                    self.assertIn(p.DOCKER+["stop","a"*64],history)
                    self.assertLess(history.index(p.DOCKER+["stop","a"*64]),history.index(p.NEW+p.UPDATE))
                if stop == "public":
                    self.assertIn(p.OLD+p.UPDATE,history)
                    self.assertIn(p.DOCKER+["start","a"*64],history)

    def test_new_domain_preview(self):
        target = p.preview()
        self.assertEqual(target["zone"],"hellofor.me")
        self.assertEqual(target["callback"],"https://hellofor.me/api/v1/auth/callback")
        route=target["tunnel"]["ingress"][0]
        self.assertEqual(route["hostname"],target["zone"])
        self.assertEqual(route["originRequest"]["originServerName"],target["zone"])
        self.assertEqual(route["originRequest"]["httpHostHeader"],target["zone"])
        app=target["access"]
        self.assertEqual({d["uri"] for d in app["destinations"]},
                         {"hellofor.me/"+path for path in ("admin","pilot","api/v1/admin","api/v1/operator")})
        self.assertEqual(app["policies"][0]["include"],[{"email":{"email":"owner@example.invalid"}}])
        self.assertNotIn(p.HOST,str(target))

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
