import tempfile
import unittest
from pathlib import Path

import control as c

A = "a" * 40
B = "b" * 40


class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        c.STATE = Path(tmp.name)
        c.CODE = c.STATE / "code"
        c.CODE.mkdir()
        for rev in (A, B):
            (c.CODE / rev).mkdir()
        c.activate(A, lambda rev: True)

    def test_reject_and_restore(self):
        with self.assertRaises(ValueError):
            c.activate(B, lambda rev: False)
        self.assertEqual(c.active(), (A, None))
        c.activate(B, lambda rev: True)
        with self.assertRaises(ValueError):
            c.rollback(A, B, lambda rev: True)
        c.rollback(B, A, lambda rev: True)
        self.assertEqual(c.active(), (A, B))

    def test_arguments(self):
        for command in [
            "show ../key",
            "update main",
            "update " + "X" * 40,
            "show " + "a" * 33,
            "demo prod",
            "status extra",
            "shell",
            "rollback " + A,
            "run paid",
            "update " + A + ";ls",
            "demo ru\nstatus",
        ]:
            with self.assertRaises(ValueError):
                c.parse(command)

    def test_fetch_rejects_stale(self):
        def fake(url):
            return b'{"object":{"sha":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}}'

        with self.assertRaises(ValueError):
            c.download(A, fake)

    def test_worker_boundary(self):
        from unittest.mock import patch

        with patch.object(c, "call", return_value=True) as request:
            self.assertTrue(c.test(A))
            request.assert_called_once_with("worker", "test " + A)
        with self.assertRaises(ValueError):
            c.parse("activate " + A + " " + "0" * 64)
        with patch.object(c, "call", return_value=B) as fetch:
            self.assertEqual(c.cli("update " + B), B)
            fetch.assert_called_once_with("fetch", B)

    def test_exam_has_no_upload_option(self):
        from unittest.mock import patch

        self.assertEqual(c.parse("exam"), ["exam"])
        for bad in ["exam paid", "exam /tmp/foo", "exam api"]:
            with self.assertRaises(ValueError):
                c.parse(bad)
        with patch.object(c, "call", return_value={"requests_sent": 0}) as call:
            c.engine(["exam"])
            call.assert_called_once_with("worker", "exam " + A)

    def test_digest(self):
        self.assertNotEqual(c.fingerprint([b"a", b"bc"]), c.fingerprint([b"ab", b"c"]))


if __name__ == "__main__":
    unittest.main()
