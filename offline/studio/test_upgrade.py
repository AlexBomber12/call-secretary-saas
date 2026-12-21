import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import upgrade as u


class Upgrade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.live = root / "active"
        self.backup = root / "previous"
        self.src = root / "new"
        self.src.mkdir()
        (self.live / "jail").mkdir(parents=True)
        (self.live / "jail" / "lib").symlink_to("usr/lib")
        (self.live / "jail" / "control.py").write_text("old")
        for file in u.BASE:
            (self.live / file).write_text("old")
            (self.src / file).write_text("new")
        mock = patch.dict(
            u.BASE, dict.fromkeys(u.BASE, hashlib.sha256(b"old").hexdigest())
        )
        mock.start()
        self.addCleanup(mock.stop)

    def test_roundtrip(self):
        u.apply(self.live, self.backup, self.src, lambda: True)
        self.assertEqual((self.live / "review.py").read_text(), "new")
        self.assertTrue((self.live / "jail" / "lib").is_symlink())
        self.assertEqual((self.live / "jail" / "control.py").read_text(), "new")
        with self.assertRaises(ValueError):
            u.apply(self.live, self.backup, self.src, lambda: True)
        u.rollback(self.live, self.backup)
        self.assertEqual((self.live / "review.py").read_text(), "old")
        with self.assertRaises(ValueError):
            u.rollback(self.live, self.backup)

    def test_bad_probe(self):
        with self.assertRaises(ValueError):
            u.apply(self.live, self.backup, self.src, lambda: False)
        self.assertEqual((self.live / "studio.py").read_text(), "old")

    def test_wrong_base(self):
        (self.live / "review.py").write_text("custom")
        with self.assertRaises(ValueError):
            u.apply(self.live, self.backup, self.src, lambda: True)
        self.assertFalse(self.backup.exists())


if __name__ == "__main__":
    unittest.main()
