"""Only config rendering and synthetic owner input. Never touch live services."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server"))
import continuous as stage
import publish
import telegram_model
import telegram_release as tg


class Continuous(unittest.TestCase):
    def test_unprivileged_compose_environment(self):
        with patch.dict(
            "os.environ",
            {
                "HOME": "/tmp/synthetic-runner",
                "PATH": "/usr/local/bin:/usr/bin",
                "DOCKER_HOST": "never-forward",
            },
        ):
            env = telegram_model.compose_env({"PILOT_KEYS": "/tmp/fixture"})
        self.assertEqual(env["HOME"], "/tmp/synthetic-runner")
        self.assertEqual(env["PATH"], "/usr/local/bin:/usr/bin")
        self.assertNotIn("DOCKER_HOST", env)
        self.assertEqual(publish.ENV["HOME"], "/root")

    def test_standalone_bot(self):
        files = ("compose", "site", "inbound", "services", "telegram", "standalone-bot")
        cmd = ["docker", "compose", "--env-file", "/dev/null", "--profile", "telegram"]
        for name in files:
            cmd.extend(["-f", stage.HERE / "runtime" / (name + ".yaml")])
        with tempfile.TemporaryDirectory() as td:
            services = json.loads(
                subprocess.check_output(
                    cmd + ["config", "--format", "json"],
                    env=telegram_model.compose_env({"PILOT_KEYS": td}),
                )
            )["services"]
        for name in ("bot", "models"):
            self.assertEqual(services[name]["security_opt"], ["no-new-privileges:true"])
        self.assertEqual(services["bot"]["build"]["target"], "telegramrelay")
        self.assertEqual(services["bot"]["volumes"][0]["source"], "telegram_ipc")
        self.assertFalse(services["bot"].get("secrets"))

    def test_isolation(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(tg, "ROOT", Path(td)),
            patch.object(tg, "FOLDER", Path(td)),
            patch.object(publish, "DIR", Path(td) / "hello-v1"),
            patch.object(stage, "FOLDER", Path(td)),
        ):
            root = Path(td)
            telegram_model.render(root)
            p = SimpleNamespace(
                BASE=["docker", "compose", "--env-file", "/dev/null", "-p", "tgmodel"],
                ENV={"PILOT_KEYS": str(root)},
            )
            cmd = stage.compose(p)
            base = json.loads(
                subprocess.check_output(
                    cmd + ["config", "--format", "json"],
                    env=telegram_model.compose_env(p.ENV),
                )
            )
            stage.validate(base)
            current = json.loads(
                subprocess.check_output(
                    tg.compose(p)["new"] + ["config", "--format", "json"],
                    env=telegram_model.compose_env(p.ENV),
                )
            )
            self.assertEqual(base["services"]["bot"], current["services"]["bot"])
            for role, change in [
                ("bot", {"security_opt": ["no-new-privileges:true"] * 2}),
                ("bot", {"cap_drop": []}),
                ("bot", {"volumes": []}),
                ("bot", {"secrets": [{"source": "model-key"}]}),
                ("api", {"ports": [{"target": 80}]}),
                ("asterisk", {"network_mode": "host"}),
                ("models", {"command": ["other"]}),
                ("voice", {"secrets": [{"source": "model-key"}]}),
            ]:
                with (
                    patch.dict(base["services"][role], change),
                    self.assertRaises(RuntimeError),
                ):
                    stage.validate(base)

    def test_managed_candidate_scopes(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(tg, "ROOT", Path(td)),
            patch.object(tg, "FOLDER", Path(td)),
            patch.object(publish, "DIR", Path(td) / "hello-v1"),
            patch.object(stage, "FOLDER", Path(td)),
        ):
            root = Path(td)
            telegram_model.render(root)
            p = SimpleNamespace(
                BASE=["docker", "compose", "--env-file", "/dev/null", "-p", "tgmodel"],
                ENV={"PILOT_KEYS": str(root)},
            )
            pin = stage.route("operator-lab", "+390600001", "123456") | {
                "carrier": "ehiweb"
            }
            (root / "inbound").write_text(json.dumps(pin))
            stage.managed.prepare(root)
            cmd = stage.compose(p)
            base = json.loads(
                subprocess.check_output(
                    cmd + ["config", "--format", "json"],
                    env=telegram_model.compose_env(p.ENV),
                )
            )
            stage.validate(base)
            expected = {
                "verification": {"voice", "api"},
                "catalog": {"api"},
                "openai": {"models"},
                "ehiweb.sip": {"asterisk"},
            }
            for source, roles in expected.items():
                self.assertEqual(
                    {
                        name
                        for name, service in base["services"].items()
                        if source in {v["source"] for v in service.get("secrets", [])}
                    },
                    roles,
                )
            self.assertNotIn(
                "cs_gateway",
                [v["source"] for v in base["services"]["asterisk"]["secrets"]],
            )
            with (
                patch.dict(
                    base["services"]["api"],
                    {
                        "secrets": base["services"]["api"]["secrets"]
                        + [{"source": "openai", "target": "/run/secrets/openai"}]
                    },
                ),
                self.assertRaises(RuntimeError),
            ):
                stage.validate(base)
            with (
                patch.dict(base["secrets"]["openai"], {"file": "/tmp/key"}),
                self.assertRaises(RuntimeError),
            ):
                stage.validate(base)

            for forbidden in (
                root,
                root / "ehiweb.sip",
                root / "readers/openai/current",
            ):
                with (
                    patch.dict(
                        base["services"]["api"],
                        {
                            "volumes": base["services"]["api"]["volumes"]
                            + [
                                {
                                    "type": "bind",
                                    "source": str(forbidden),
                                    "target": "/another",
                                    "read_only": True,
                                }
                            ]
                        },
                    ),
                    self.assertRaises(RuntimeError),
                ):
                    stage.validate(base)
            with (
                patch.dict(
                    base["secrets"]["site-proof"], {"file": str(root / "ehiweb.sip")}
                ),
                self.assertRaises(RuntimeError),
            ):
                stage.validate(base)
            active = root / "readers/openai/current"
            active.chmod(0o444)
            with self.assertRaises(RuntimeError):
                stage.validate(base)

    def test_lost_unlock_with_concurrent_activation(self):
        events = []

        def action(step):
            if step == "assign":
                raise TimeoutError("unlock acknowledgement lost")
            if step == "restore":

                def won():
                    raise RuntimeError("enabled")

                stage.freeze(lambda command: events.append(command), won)
                events.append("stop voice")

        with self.assertRaisesRegex(RuntimeError, "enabled"):
            stage.transaction(action)
        self.assertEqual(events, [["stop", "web", "api"], ["start", "api", "web"]])

    def test_restore(self):
        for failure in ("stop", "migrate", "replace", "verify", "assign"):
            events = []

            def run(step, events=events, failure=failure):
                events.append(step)
                if step == failure:
                    raise RuntimeError()

            with self.assertRaises(RuntimeError):
                stage.transaction(run)
            self.assertEqual(events[-2:], ["restore", "verify-old"])
        events = []
        stage.transaction(events.append)
        self.assertEqual(
            events, ["guard", "stop", "migrate", "replace", "verify", "assign"]
        )

    def test_proxy(self):
        source = """server_name hellofor.me;
        if ($request_uri ~ "bad") { return 400; }
        location = /api/v1/admin/pilot {
            limit_except GET { deny all; }
        }
        location /else { limit_except GET { deny all; } }"""
        self.assertEqual(stage.proxy(source), source.replace("GET {", "GET POST {", 1))
        for bad in (
            source + source,
            source.replace("GET", "POST"),
            source.replace("hellofor.me", "localhost"),
        ):
            with self.assertRaises(RuntimeError):
                stage.proxy(bad)

    def test_prepared_key(self):
        with tempfile.TemporaryDirectory() as td:
            key = Path(td) / "model-key"
            key.write_text("sk-offline-fixture-only")
            key.chmod(0o644)
            with self.assertRaises(RuntimeError):
                stage.read_key(key)
            key.chmod(0o400)
            if __import__("os").getuid() == 0:
                self.assertEqual(stage.read_key(key), "sk-offline-fixture-only")
            alias = Path(td) / "alias"
            alias.symlink_to(key)
            with self.assertRaises(RuntimeError):
                stage.read_key(alias)

    def test_controller_cannot_replay_pending_or_failed_enable(self):
        import uuid

        sys.path.insert(0, str(stage.HERE / "runtime"))
        import gateway

        pin = {"assignment": str(uuid.uuid4())}
        for state in ["1|t|t|f|t", "1|t|t|t|f", "1|t|f|t|t", "2|f|t|f|t"]:
            sql = []

            def run(stmt, sql=sql, state=state):
                sql.append(stmt)
                return state

            with (
                patch.object(gateway, "query", side_effect=run),
                patch.object(gateway, "launch") as launch,
                patch.object(gateway, "Path"),
                patch.object(gateway.time, "sleep", side_effect=StopIteration),
                self.assertRaises(StopIteration),
            ):
                gateway.continuous("test", pin)
            launch.assert_not_called()
            self.assertNotIn("status='registered'", sql[-1])
            if state == "1|t|f|t|t":
                self.assertIn("confirmed_revision=confirmed_revision", sql[-1])
            else:
                self.assertIn("confirmed_revision=null", sql[-1])

    def test_cutover_interrupted_between_containers(self):
        # A failed recreate may leave no API container at all. Missing is
        # recoverable, a foreign image or unfinished delivery is not.
        import interest_release

        previous = {r: "old-" + r for r in stage.TARGETS if r != "models"}
        fixed = {
            r: "id-" + r
            for r in (
                "postgres",
                "witness",
                "bot",
                "site-tunnel",
                "identity-relay",
                "interest",
            )
        }
        receipt = {
            "old": previous,
            "new": {r: "new-" + r for r in stage.TARGETS},
            "unchanged": fixed,
            "restart": {"postgres": "no", "witness": "no"},
        }
        events = []
        images = {r: "new-" + r for r in previous if r != "api"}

        def run(args, capture=False):
            if args[0] in ("old", "new"):
                events.append(args)
                if args[0] == "old" and "up" in args:
                    self.assertIn("--no-build", args)
                    self.assertIn("--no-deps", args)
                    images.update(previous)
                return ""
            self.assertEqual(args[0], "docker")
            if args[1] == "inspect":
                role = (
                    args[-1].removeprefix("cs-operator-").removesuffix("-1")
                    if not args[-1].startswith("cs-interest-")
                    else "interest"
                )
                if args[3] == "{{.Id}}":
                    return fixed[role]
                self.assertIn(role, images)
                if args[3] == "{{.Image}}":
                    return images[role]
                self.assertEqual(args[3], "{{.State.Status}}")
                return "running"
            if args[1] == "ps":
                return (
                    "" if "operator-api-1" in args[-1] and "api" not in images else "id"
                )
            if args[1] == "image":
                return previous[
                    args[-1].removeprefix("cs-incoming-").removesuffix(":previous")
                ]
            if args[1] == "update":
                self.assertIn(args[-1], ("id-postgres", "id-witness"))
                self.assertEqual(args[-2], "no")
                return ""
            if args[1] == "top":
                return "PID COMMAND\n1 python3"
            self.fail(str(args))

        busy = True

        def query(sql):
            if sql == tg.READY:
                return "t"
            self.assertIn("from jobs where state in ('pending','running')", sql)
            return "f" if busy else "t"

        p = SimpleNamespace(
            run=run, DOCKER=["docker"], preflight=lambda: "0|f|off", sql=query
        )
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(stage, "FOLDER", Path(td)),
            patch.object(stage, "compose", return_value=["new"]),
            patch.object(tg, "compose", return_value={"new": ["old"]}),
            patch.object(stage.login, "verify"),
            patch.object(interest_release, "probe"),
            patch.object(stage, "admin_probe") as probe,
        ):
            (Path(td) / "recovery.json").write_text(json.dumps(receipt))
            with self.assertRaisesRegex(RuntimeError, "drain"):
                stage.deploy(p, True)
            busy = False
            images["api"] = "unexpected"
            with self.assertRaisesRegex(RuntimeError, "Unrecognized"):
                stage.deploy(p, True)
            self.assertEqual(events, [])
            del images["api"]
            stage.deploy(p, True)
            self.assertEqual(images, previous)
            self.assertTrue(any("rm" in e and e[-1] == "models" for e in events))
            probe.assert_called_once_with(p, 403)

    def test_build_only(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(stage, "FOLDER", Path(td)),
            patch.object(stage, "compose", return_value=["compose"]),
            patch.object(stage, "validate"),
            patch.object(stage, "baseline", return_value={"voice": "old"}) as before,
        ):

            def run(args, capture=False):
                if args == ["compose", "config", "--format", "json"]:
                    self.assertTrue(capture)
                    return "{}"
                if args[:3] == ["docker", "image", "inspect"]:
                    return "sha256:" + "a" * 64
                self.assertEqual(
                    args,
                    ["compose", "build", "api", "voice", "asterisk", "models", "web"],
                )

            p = SimpleNamespace(run=run, DOCKER=["docker"])
            stage.stage(p)
            result = Path(td) / "built.json"
            self.assertEqual(
                json.loads(result.read_text())["baseline"], {"voice": "old"}
            )
            result.unlink()
            before.side_effect = [{"voice": "old"}, {"voice": "changed"}]
            with self.assertRaises(RuntimeError):
                stage.stage(p)
            self.assertFalse(result.exists())

    def test_private_input(self):
        pin = stage.route("operator-lab", "+390600001", "123456")
        self.assertTrue(pin["continuous"])
        for bad in ["+4412345678", "anonymous", "+39012345\n"]:
            with self.assertRaises(RuntimeError):
                stage.route("operator-lab", bad, "123456")

    def test_policy(self):
        sys.path.insert(0, str(stage.HERE / "runtime"))
        import uuid

        import service_limits

        ledger = service_limits.Ledger.configured(":memory:", "provider")
        call = str(uuid.uuid4())
        ledger.claim("live", call)
        self.assertTrue(ledger.available())
        with self.assertRaises(ValueError):
            ledger.claim("live", call)
        for malformed in ["", "none", "provider 2", "0 0"]:
            with self.assertRaises(ValueError):
                service_limits.Ledger.configured(":memory:", malformed)


if __name__ == "__main__":
    unittest.main()
