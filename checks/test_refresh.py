import io, json, sys, tarfile, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))


@unittest.skipUnless(sys.platform == "linux", "Spark")
class Refresh(unittest.TestCase):
    def setUp(self):
        import product_refresh as r

        self.r = r
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sha = "a" * 40

    def test_voice_policy_assets(self):
        for name in ("src/report.json","src/turn.txt","src/native.json","src/sufficiency.json","src/context.json","offline/sufficiency.py"):
            self.assertTrue(self.r.ALLOWED.fullmatch(name),name)
        self.assertFalse(self.r.ALLOWED.fullmatch("src/other.json"))

    def test_postgres_can_read_staged_migrations_under_service_umask(self):
        import os

        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            for name in (
                "migrations/001.sql",
                "offline/checkpoint.sh",
                "offline/seed.sql",
            ):
                f = tarfile.TarInfo("call-secretary-saas-" + self.sha + "/" + name)
                f.mode = 0o777
                t.addfile(f)
        old = os.umask(0o077)
        try:
            self.r.unpack(buf.getvalue(), self.sha, self.root)
        finally:
            os.umask(old)
        for file in self.root.rglob("*"):
            if file.is_file():
                self.assertEqual(file.stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.root.stat().st_mode & 0o777, 0o700)

    def test_isolated_payload(self):
        r = self.r

        def archive(name, kind=tarfile.REGTYPE):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as t:
                f = tarfile.TarInfo("call-secretary-saas-" + self.sha + "/" + name)
                f.type = kind
                f.size = 4
                t.addfile(f, io.BytesIO(b"data"))
            return buf.getvalue()

        for path in [
            "offline/product_provider.py",
            "offline/product_owner.py",
            "compose.yaml",
            "Dockerfile",
            ".env",
        ]:
            r.unpack(archive(path), self.sha, self.root)
            self.assertFalse((self.root / path).exists())
        for path, kind in [
            ("checks/../../escape", tarfile.REGTYPE),
            ("checks/foo.py", tarfile.SYMTYPE),
        ]:
            with self.assertRaises(ValueError):
                r.unpack(archive(path, kind), self.sha, self.root)
        r.unpack(archive("checks/foo.py"), self.sha, self.root)
        self.assertEqual((self.root / "checks/foo.py").read_bytes(), b"data")

    def test_later_interruption_cannot_replay_completed_or_uncertain(self):
        r = self.r
        from product_provider import admit

        r.save(self.root / "revision", r.BASE.encode())
        r.save(
            self.root / "reserved.json", json.dumps(r.reservation(r.CONFIRM)).encode()
        )
        for i in range(5):
            (self.root / str(i)).mkdir()
            key = r.schedule()[i]["id"].encode()
            r.save(self.root / f"{i}.started", key)
            r.save(self.root / f"{i}.{'complete' if i in (2, 3) else 'uncertain'}", key)
        pos = r.cursor(self.root)
        self.assertEqual(pos, 5)
        admit(self.root, pos, after_uncertain=True)
        with self.assertRaises(FileExistsError):
            admit(self.root, pos, after_uncertain=True)
        with self.assertRaises(ValueError):
            admit(self.root, pos + 1, after_uncertain=True)

    def test_wrong_ci(self):
        r = self.r
        run = dict(
            head_sha=self.sha,
            head_branch="main",
            event="push",
            status="completed",
            conclusion="success",
            path=".github/workflows/check.yml",
        )
        r.verify(self.sha, run)
        for k in run:
            with self.assertRaises(ValueError):
                r.verify(self.sha, {**run, k: "other"})

    def test_no_replay_or_gap(self):
        r = self.r
        r.save(self.root / "revision", r.BASE.encode())
        r.save(
            self.root / "reserved.json", json.dumps(r.reservation(r.CONFIRM)).encode()
        )
        for i in range(3):
            (self.root / str(i)).mkdir()
            r.save(self.root / f"{i}.started", r.schedule()[i]["id"].encode())
        r.save(self.root / "2.complete", r.schedule()[2]["id"].encode())
        self.assertEqual(r.cursor(self.root), 3)
        (self.root / "4.started").touch()
        with self.assertRaises(ValueError):
            r.cursor(self.root)
        (self.root / "4.started").unlink()
        (self.root / "2.started").write_text("wrong")
        with self.assertRaises(ValueError):
            r.cursor(self.root)


if __name__ == "__main__":
    unittest.main()
