"""Run from this directory. The config tests need only Docker Compose."""

import copy
import unittest

from run import config, validate


class Isolation(unittest.TestCase):
    def test_isolation(self):
        rendered = config()
        validate(rendered)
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
