"""Offline permission boundary tests for the optional local controller."""

import fcntl
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import control as c


class Boundary(unittest.TestCase):
    def test_socket_protocol(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "revision").write_text("a" * 40)
            script = """import control as c,sys
c.STATE=c.ROOT=c.Path(sys.argv[1])
c.job=lambda args,log: 7
c.serve()"""

            def request(line):
                parent, child = socket.socketpair()
                with (
                    parent,
                    child,
                    subprocess.Popen(
                        [sys.executable, "-B", "-c", script, work],
                        cwd=Path(__file__).parent,
                        stdin=child,
                        stdout=child,
                    ) as runner,
                ):
                    child.close()
                    parent.settimeout(4)
                    parent.sendall(line + b"\n")
                    answer = parent.recv(1024)
                    parent.close()
                    self.assertEqual(runner.wait(timeout=4), 0)
                    self.assertTrue(answer.endswith(b"\0"))
                    return answer[:-1]

            self.assertEqual(request(b"trial ru --help"), b"denied")
            self.assertIn(b"idle revision=", request(b"status"))
            with (root / "lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                self.assertIn(b"busy", request(b"calibrate"))
            self.assertEqual(
                request(b"trial ru 356 clean"), b"started trial ru 356 clean"
            )
            self.assertIn(b"exit=7", request(b"result"))

    def test_health_is_read_only(self):
        with (
            patch.object(c.subprocess, "check_output", return_value="5"),
            patch.object(c, "HTTPConnection") as http,
        ):
            http.return_value.getresponse.return_value.status = 200
            http.return_value.getresponse.return_value.read.return_value = (
                b'{"models":[{"name":"secret"}]}'
            )
            self.assertEqual(c.health(), "gpu_percent=5 ollama=busy")
            http.return_value.request.assert_called_once_with("GET", "/api/ps")

    def test_allowed(self):
        for cmd in (
            "status",
            "result",
            "calibrate",
            "trial ru 356 clean",
            "trial en 0",
            "scene officina gap 3455",
        ):
            self.assertEqual(c.parse(cmd), cmd.split())

    def test_deny(self):
        for cmd in (
            "",
            "trial xx 0",
            "trial ru -1",
            "trial ru 3456",
            "trial ru 1 clean --help",
            "scene ../foo clean 1",
            "scene clinic clean 1;id",
            "calibrate\nstatus",
            "prepare",
            "docker ps",
            "trial ru 1 https://example.invalid",
            "update main",
            "status foo",
        ):
            with self.subTest(cmd=cmd), self.assertRaises(ValueError):
                c.parse(cmd)

    def test_no_docker_arguments_from_peer(self):
        with patch.object(c.subprocess, "run") as run:
            for name in (
                b"exec",
                b"tts -v /:/host",
                b"listen-xx",
                b"listen-ru\n--privileged",
            ):
                with self.assertRaises(ValueError):
                    c.media(name, b"")
            run.assert_not_called()

    def test_networkless_images(self):
        for name in (b"speak", b"listen-ru"):
            argv = c.docker(name, "sha256:" + "a" * 64)
            for option in (
                "--network=none",
                "--pull=never",
                "--read-only",
                "--cap-drop=ALL",
                "--log-driver=none",
                "--user=65532:65532",
            ):
                self.assertIn(option, argv)
            self.assertTrue(
                all("readonly" in opt for opt in argv if "type=bind" in opt)
            )
            self.assertNotIn("--privileged", argv)
            self.assertNotIn("/home/", " ".join(argv))


if __name__ == "__main__":
    unittest.main()
