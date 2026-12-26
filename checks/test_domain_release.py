"""No network or real credentials. Check generated overlays and cutover errors."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"deploy/server"))
import domain_release as d
import publish


class Release(unittest.TestCase):
    def test_tunnel_identity(self):
        import base64
        ident="00000000-0000-4000-8000-000000000001"
        def token(key):
            return base64.b64encode(json.dumps({"t":ident,"s":key}).encode()).decode()
        self.assertEqual(d.tunnel_id(token("a")),d.tunnel_id(token("b")))
        with self.assertRaises(RuntimeError): d.tunnel_id("not-a-token")
        with self.assertRaises(RuntimeError): d.tunnel_id(base64.b64encode(b"{}").decode())

    def test_existing_tunnel(self):
        with tempfile.TemporaryDirectory() as td:
            state = Path(td)
            old = state / "site-v1"
            old.mkdir()
            current = Mock(DIR=old, HOST="calls.alexbomber.com")
            with patch.object(publish,"DIR",state),patch.object(publish,"HOST",d.HOST):
                with self.assertRaises(RuntimeError):
                    d.existing_connector(current,publish)
                (old/"connector").write_text("invalid")
                with self.assertRaises(RuntimeError):
                    d.existing_connector(current,publish)
                import base64
                data = {"t":"00000000-0000-4000-8000-000000000001","s":"synthetic"}
                token = base64.b64encode(json.dumps(data).encode()).decode()
                (old/"connector").write_text(token)
                (old/"connector").chmod(0o600)
                (state/"cert").touch()
                (state/"tls").touch()
                with patch.object(d.login,"configure"),patch("builtins.input",side_effect=AssertionError):
                    d.secrets(current,publish,reuse=True)
                self.assertEqual((old/"connector").read_text(),token)
                self.assertFalse((state/"connector").exists())
                if sys.platform=="linux":
                    (old/"connector").chmod(0o666)
                    with self.assertRaises(RuntimeError):
                        d.existing_connector(current,publish)
                    (old/"connector").chmod(0o600)
                (state/"connector").write_text("unrelated")
                with self.assertRaises(RuntimeError):
                    d.existing_connector(current,publish)

    def test_retired_origin(self):
        old,new=Mock(),Mock()
        old.need.side_effect=publish.need
        old.HOST="previous.invalid"
        with patch.object(d.socket,"getaddrinfo",return_value=[object()]):
            with self.assertRaises(RuntimeError): d.retired_origin(old)
        with patch.object(d.socket,"getaddrinfo",side_effect=d.socket.gaierror(d.socket.EAI_AGAIN,"retry")):
            with self.assertRaises(d.socket.gaierror): d.retired_origin(old)
        with patch.object(d.socket,"getaddrinfo",side_effect=d.socket.gaierror(d.socket.EAI_NONAME,"missing")):
            d.retired_origin(old)
        with tempfile.TemporaryDirectory() as td,patch.object(d,"STATE",Path(td)),patch.object(d,"retired_origin"):
            old.NEW=["old"]
            new.NEW=["new"]
            old.UPDATE=new.UPDATE=["update"]
            old.preflight.return_value="off"
            new.verify_public.side_effect=RuntimeError("Access missing")
            with self.assertRaises(RuntimeError): d.switch(old,new,"off","owner","sender",retired=True)
            old.run.assert_not_called()
            new.verify_public.side_effect=None
            with patch.object(d.login,"migrate"),patch.object(d.login,"verify",side_effect=RuntimeError("TLS")):
                with self.assertRaisesRegex(RuntimeError,"TLS"):
                    d.switch(old,new,"off","owner","sender",retired=True)
            old.local_check.assert_called_once()
            old.verify_public.assert_not_called()
            self.assertNotIn(old.NEW+d.CONNECT,[i.args[0] for i in old.run.call_args_list])
            self.assertFalse((d.STATE/"switching").exists())

    def test_invalid_marker_no_reconnect(self):
        with tempfile.TemporaryDirectory() as td,patch.object(d,"STATE",Path(td)):
            old,new=Mock(),Mock()
            old.NEW=new.NEW=["compose"]
            old.UPDATE=["update"]
            (d.STATE/"switching").write_bytes(b"partial")
            with self.assertRaises(RuntimeError): d.restore(old,new)
            old.verify_public.assert_not_called()
            self.assertTrue((d.STATE/"switching").exists())

    def test_disconnect_before_state_check(self):
        old,new=Mock(),Mock()
        new.NEW=["new"]
        old.identity.side_effect=RuntimeError("DB offline")
        with self.assertRaises(RuntimeError):d.restore(old,new)
        new.run.assert_called_once_with(["new","stop","site-tunnel"])
        old.run.assert_not_called()

    def test_domain(self):
        with tempfile.TemporaryDirectory() as td:
            state = Path(td)
            old = state / "site-v1"
            old.mkdir()
            old.joinpath("site.cfg").write_text(
                "server_name calls.alexbomber.com; if ($http_host != calls.alexbomber.com) { return 421; }\n"
                "limit_except GET proxy_read_timeout 6s;")
            current = Mock(DIR=old, HOST="calls.alexbomber.com")
            with patch.object(publish,"DIR",state),patch.object(publish,"HOST",d.HOST):
                cmd=d.manifest(current,publish)
                bridge=json.loads((state/"bridge.json").read_text())
                self.assertEqual(bridge["secrets"]["connector"]["file"],str(state/"connector"))
                self.assertIn("hellofor.me",(state/"site.cfg").read_text())
                self.assertNotIn("calls.alexbomber.com",(state/"site.cfg").read_text())
                self.assertIn("limit_except GET",(state/"site.cfg").read_text())
                self.assertIn("calls.alexbomber.com",(old/"site.cfg").read_text())
                self.assertIn("login.yaml",str(cmd))
                (state/"site.cfg").chmod(0o600)  # Simulate root rewriting the read-only overlay on Windows.
                d.manifest(current,publish,reuse=True)
                reused=json.loads((state/"bridge.json").read_text())
                self.assertEqual(reused["secrets"]["connector"]["file"],str(old/"connector"))
                self.assertEqual(reused["secrets"]["cert"]["file"],str(state/"cert"))
                old.joinpath("site.cfg").write_text("different")
                with self.assertRaises(RuntimeError): d.manifest(current,publish)

    def test_change_during_build(self):
        old, new = Mock(),Mock()
        old.need.side_effect=publish.need
        old.preflight.return_value="different"
        with tempfile.TemporaryDirectory() as td,patch.object(d,"STATE",Path(td)):
            with self.assertRaises(RuntimeError): d.switch(old,new,"off","owner","sender")
            new.run.assert_not_called()

    def test_switch_rollback(self):
        for cause in (RuntimeError("TLS"),SystemExit("SSH closed")):
            with tempfile.TemporaryDirectory() as td,patch.object(d,"STATE",Path(td)):
                old,new=Mock(),Mock()
                old.preflight.return_value="off"
                new.NEW=["new"]
                old.NEW=["old"]
                old.UPDATE=new.UPDATE=["up","--no-deps","api","web"]
                with patch.object(d.login,"migrate"),patch.object(d.login,"verify",side_effect=cause):
                    with self.assertRaises(type(cause)):d.switch(old,new,"off","owner","sender")
                calls=[i.args[0] for i in old.run.call_args_list]
                self.assertIn(old.NEW+old.UPDATE,calls)
                self.assertIn(old.NEW+d.CONNECT,calls)
                old.local_check.assert_called_once()
                self.assertFalse((d.STATE/"switching").exists())
                for cmd in calls+[i.args[0] for i in new.run.call_args_list]:
                    self.assertTrue(set(cmd).isdisjoint({"asterisk","voice","down","postgres"}))


if __name__=="__main__":
    unittest.main()
