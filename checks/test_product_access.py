"""Linux-only tests of the temporary Spark capability, without Docker or credentials."""

import json, os, socket, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))


@unittest.skipUnless(sys.platform == "linux", "Linux peer credentials")
class Access(unittest.TestCase):
    def setUp(self):
        import product_access as a

        self.a = a
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.view = self.root / "view"
        self.view.mkdir()
        (self.root / "0").mkdir()
        (self.root / "revision").write_text(a.BASE)
        (self.root / "0.started").write_text(a.schedule()[0]["id"])
        from product_broker import reserve, CONFIRM

        reserve(self.root, CONFIRM)

    def test_quarantine(self):
        a = self.a
        a.check_campaign(self.root)
        for key in ["0.complete", "1", "8.started", "11.complete", "0.uncertain"]:
            p = self.root / key
            p.touch()
            with self.assertRaises(ValueError):
                a.check_campaign(self.root)
            p.unlink()
        (self.root / "0.started").write_text("different")
        with self.assertRaises(ValueError):
            a.check_campaign(self.root)

    def test_separate_uncertain_from_completed(self):
        a = self.a
        from product_provider import admit

        a.quarantine(self.root, "c" * 40)
        self.assertFalse((self.root / "0.complete").exists())
        with self.assertRaises(ValueError):
            admit(self.root, 1)
        admit(self.root, 1, after_uncertain=True)
        for i in [0, 1, 2]:
            with self.assertRaises((ValueError, FileExistsError)):
                admit(self.root, i, after_uncertain=True)
        with self.assertRaises(ValueError):
            a.quarantine(self.root, "c" * 40)

    def test_two_uncertain(self):
        a = self.a
        from product_provider import admit

        a.quarantine(self.root, "13ac61544bc9604fb09ad4d1cef212f981c8e5fa")
        (self.root / "1").mkdir()
        admit(self.root, 1, after_uncertain=True)
        a.quarantine(self.root, "d" * 40, first=2)
        self.assertFalse((self.root / "1.complete").exists())
        admit(self.root, 2, after_uncertain=True)
        with self.assertRaises(ValueError):
            a.check_campaign(self.root, first=2)

    def test_export_is_bounded(self):
        a = self.a
        folder = self.root / "0"
        (folder / "status.json").write_text('{"failure":"ValueError"}')
        (folder / "private").write_text("NEVER")
        (folder / "phone.wav").write_bytes(b"NEVER")
        a.publish(self.root, self.view, 0)
        self.assertEqual([x.name for x in self.view.iterdir()], ["0-status.json"])
        for name in ("owner.json", "peer.json"):
            (folder / name).symlink_to(folder / "private")
            with self.assertRaises((OSError, ValueError)):
                a.publish(self.root, self.view, 0)
            (folder / name).unlink()
        (folder / "result.json").write_bytes(b"x" * 300000)
        with self.assertRaises(ValueError):
            a.publish(self.root, self.view, 0)

    def test_local_socket_closes_after_one_valid_packet(self):
        from unittest.mock import patch
        from concurrent.futures import ThreadPoolExecutor
        import pwd, time

        a = self.a
        sock = self.view / "continue.sock"
        with patch.object(a, "VIEW", self.view), ThreadPoolExecutor(1) as pool:
            future = pool.submit(a.await_request, pwd.getpwuid(os.getuid()))
            for _ in range(100):
                if sock.exists() or future.done():
                    break
                time.sleep(0.01)
            for request in (b"continue 0", a.REQUEST):
                with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as c:
                    c.connect(str(sock))
                    c.sendall(request)
            future.result(timeout=3)
            self.assertFalse(sock.exists())

    def test_no_arguments_or_other_user(self):
        a = self.a
        for uid, msg, expected in [
            (os.getuid(), a.REQUEST, True),
            (os.getuid() + 1, a.REQUEST, False),
            (os.getuid(), a.REQUEST + b" 0", False),
            (os.getuid(), b"shell", False),
        ]:
            x, y = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            with x, y:
                y.send(msg)
                self.assertEqual(a.accepted(x, uid), expected)


if __name__ == "__main__":
    unittest.main()
