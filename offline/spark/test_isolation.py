"""Run from this directory. The config tests need only Docker Compose."""

import copy
import subprocess
import unittest
from unittest.mock import patch

import gpu_idle
from run import config, validate


class Isolation(unittest.TestCase):
    @patch("gpu_idle.time.sleep")
    @patch("gpu_idle.subprocess.check_output")
    def test_consecutive_samples(self, query, sleep):
        query.side_effect = ["80", "10", "0", "11", " 0\n", "10", "2"]
        gpu_idle.wait()
        self.assertEqual(query.call_count, 7)
        self.assertEqual(sleep.call_count, 6)

    @patch("gpu_idle.time.sleep")
    @patch("gpu_idle.subprocess.check_output")
    def test_gpu_denials(self, query, _sleep):
        for error in [
            "N/A",
            "0\n0",
            "101",
            "",
            FileNotFoundError(),
            subprocess.TimeoutExpired("probe", 2),
            subprocess.CalledProcessError(1, "probe"),
        ]:
            query.side_effect = [error]
            with self.assertRaisesRegex(SystemExit, "unavailable"):
                gpu_idle.wait()
        query.side_effect = None
        query.reset_mock()
        query.return_value = "11"
        with self.assertRaisesRegex(SystemExit, "busy.*11%"):
            gpu_idle.wait()
        self.assertEqual(query.call_count, 30)

    def test_isolation(self):
        rendered = config()
        validate(rendered)
        omitted = copy.deepcopy(rendered)
        bind = omitted["services"]["tts"]["volumes"][0]["bind"]
        bind.pop("create_host_path", None)
        validate(omitted)
        for enabled in (True, "false", None, 0):
            bind["create_host_path"] = enabled
            with self.assertRaises(ValueError):
                validate(omitted)
        bind.pop("create_host_path")
        with patch("run.Path.read_bytes", return_value=b"unreviewed"):
            with self.assertRaises(ValueError):
                validate(omitted)
        for key, value in (
            ("network_mode", "host"),
            ("ports", [8080]),
            ("privileged", True),
            ("gpus", "all"),
            ("mem_limit", "9999999999"),
            ("cpus", 18),
            ("pids_limit", 512),
            ("cap_add", ["NET_ADMIN"]),
            ("user", "0"),
            ("env_file", [".env"]),
            ("devices", ["/dev/nvidia0"]),
            ("read_only", False),
            ("environment", {"TOKEN": "fake"}),
            ("volumes", []),
            ("pid", "host"),
        ):
            bad = copy.deepcopy(rendered)
            bad["services"]["tts"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(bad)
        bad = copy.deepcopy(rendered)
        bad["services"]["asr"]["volumes"][0]["source"] = "/var/lib/docker/volumes/other"
        with self.assertRaises(ValueError):
            validate(bad)


if __name__ == "__main__":
    unittest.main()
