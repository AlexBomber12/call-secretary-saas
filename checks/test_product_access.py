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

    def test_recovery_requires_exhausted_campaign_and_new_ledger(self):
        from product_recovery import prepare
        from product_broker import CONFIRM, reservation
        from product_provider import ROOT, RECOVERY

        self.assertNotEqual(ROOT, RECOVERY)
        dest = self.root / "second"
        rev = "b" * 40
        for i, row in enumerate(self.a.schedule()):
            with self.assertRaises(ValueError):
                prepare(self.root, dest, rev)
            self.assertFalse(dest.exists())
            (self.root / f"{i}.started").write_text(row["id"])
        prepare(self.root, dest, rev)
        self.assertEqual((dest / "revision").read_text(), rev)
        self.assertEqual(
            json.loads((dest / "reserved.json").read_bytes()), reservation(CONFIRM)
        )
        self.assertEqual((self.root / "revision").read_text(), self.a.BASE)
        with self.assertRaises(ValueError):
            prepare(self.root, dest, rev)

    def test_recovery_stops_without_retry_and_publishes_only_allowed_files(self):
        from product_recovery import series

        calls = []

        def run(i):
            calls.append(i)
            folder = self.root / str(i)
            folder.mkdir(exist_ok=True)
            (folder / "partial.wav").write_bytes(b"private")
            (folder / "status.json").write_text("{}")
            if i == 2:
                raise TimeoutError()

        with self.assertRaises(TimeoutError):
            series(self.root, self.view, run)
        self.assertEqual(calls, [0, 1, 2])
        self.assertTrue((self.view / "2-status.json").is_file())
        self.assertFalse(any(self.view.glob("*wav")))
        self.assertEqual((self.view / "state").read_text().strip(), "stopped 2")

    def test_recovery_worker_uses_new_marker_and_fixed_mode(self):
        import product_owner as owner
        from product_broker import reserve, CONFIRM
        from unittest.mock import patch, Mock

        new = self.root / "second"
        new.mkdir()
        reserve(new, CONFIRM)
        original = (self.root / "0.started").stat()
        stack = Mock()
        with (
            patch.object(owner, "RECOVERY", new),
            patch.object(owner, "ROOT", self.root),
            patch.object(owner.os, "chown"),
            patch.object(owner.subprocess, "Popen") as launch,
            patch.object(Path, "is_socket", return_value=True),
        ):
            proc = launch.return_value.__enter__.return_value
            proc.poll.side_effect = [None, 0]
            proc.wait.return_value = 0
            owner.once(stack, 0, Path("/run/worker.py"), 123, 123, recovery=True)
            with self.assertRaises(FileExistsError):
                owner.once(stack, 0, Path("/run/worker.py"), 123, 123, recovery=True)
        args = launch.call_args.args[0]
        self.assertEqual(args[-2:], ["0", "recovery-12"])
        self.assertIn("InaccessiblePaths=-/var/lib/cs-studio -" + str(self.root), args)
        self.assertTrue((new / "0.complete").is_file())
        self.assertEqual((self.root / "0.started").stat(), original)
        self.assertFalse((self.root / "0.complete").exists())
        stack.call.assert_called_once_with(rehearsal=False)

    def test_continue_recovery_excludes_started_and_keeps_reservation(self):
        from product_recovery import resume, FIRST

        root = self.root
        held = (root / "reserved.json").read_bytes()
        with self.assertRaises(ValueError):
            resume(root, 1)
        (root / "revision").write_text(FIRST)
        for wrong in (0, 2, 12):
            with self.assertRaises(ValueError):
                resume(root, wrong)
        self.assertFalse((root / "0.uncertain").exists())
        (root / "3").mkdir()
        with self.assertRaises(ValueError):
            resume(root, 1)
        (root / "3").rmdir()
        resume(root, 1)
        self.assertEqual(
            (root / "0.uncertain").read_bytes(), (root / "0.started").read_bytes()
        )
        self.assertFalse((root / "0.complete").exists())
        self.assertEqual(held, (root / "reserved.json").read_bytes())
        from product_provider import admit

        (root / "1").mkdir()
        admit(root, 1, after_uncertain=True)
        with self.assertRaises(ValueError):
            resume(root, 1)
        self.assertFalse((root / "1.uncertain").exists())
        visited = []
        from product_recovery import series

        series(root, self.view, visited.append, first=1)
        self.assertEqual(visited, list(range(1, 12)))

    def test_diagnostics_scoped_bounded_and_no_secrets(self):
        import product_diagnostics as diag

        folder = self.root / "0"
        (folder / "partial.wav").write_bytes(b"RIFFfake")
        (folder / "partial.jsonl").write_text('{"text":"ciao"}\n')
        (folder / "key").write_bytes(b"NEVER")
        (folder / "owner.response.json").symlink_to(folder / "key")
        (folder / "peer.response.json").write_bytes(b"a" * (diag.MAX_TEXT + 1))
        (folder / "events.jsonl").write_text('{"type":"session.closed"}\n')
        diag.export(self.root, self.view, 0)
        self.assertEqual((self.view / "0-partial.wav").read_bytes(), b"RIFFfake")
        self.assertIn("ciao", (self.view / "0-partial.jsonl").read_text())
        self.assertTrue((self.view / "0-events.jsonl").exists())
        self.assertFalse((self.view / "0-owner.response.json").exists())
        self.assertFalse((self.view / "0-peer.response.json").exists())
        self.assertFalse((self.view / "0-key").exists())
        self.assertFalse((self.view / "0-partial.wav").stat().st_mode & 7)
        log = diag.scrub(
            b"ValueError: missing BYE ACK\nAuthorization: Bearer NEVER\nAPI_PASSWORD=NEVER\nsk-proj-NEVER\n"
        )
        self.assertIn(b"missing BYE ACK", log)
        self.assertNotIn(b"NEVER", diag.scrub(b'{"token":"NEVER"}'))
        self.assertIn(b"secretary", diag.scrub(b"assistant secretary"))
        self.assertIn(b"secretary", diag.scrub(b"secretary-voice | ready"))
        self.assertNotIn(b"NEVER", log)

    def test_capture_before_down_on_acceptance_failure(self):
        from product_stack import Stack
        from unittest.mock import patch

        stack = Stack.__new__(Stack)
        stack.diagnostics = (self.view, 1)
        stack.config, stack.cmd, stack.root, stack.env = {}, ["docker"], self.root, {}
        seen = []

        def run(*args, **kwargs):
            seen.append(args[0])
            if args[0] == "run":
                raise TimeoutError()

        stack.run = run
        with patch(
            "product_diagnostics.capture",
            side_effect=lambda *a, **k: seen.append("logs"),
        ):
            with self.assertRaises(TimeoutError):
                stack.call(rehearsal=False)
        self.assertEqual(seen, ["up", "run", "logs", "down"])

    def test_diagnostics_archive_excludes_unrelated_files(self):
        import product_diagnostics as diag
        import tarfile

        for name in (
            "state",
            "1-compose.log",
            "0-partial.jsonl",
            "0-partial.wav",
            "secret",
            "0-key",
        ):
            (self.view / name).write_bytes(b"fixture")
        diag.bundle(self.view)
        with tarfile.open(self.view / "diagnostics.tar.gz") as t:
            self.assertEqual(
                set(t.getnames()), {"state", "1-compose.log", "0-partial.jsonl"}
            )

    def test_acceptance_preserves_original_failure_before_container_removal(self):
        import subprocess
        from product_stack import Stack
        from unittest.mock import patch

        stack = Stack.__new__(Stack)
        stack.diagnostics = (self.view, 1)
        stack.config, stack.cmd, stack.root, stack.env = {}, ["docker"], self.root, {}

        def failure(cmd, **opts):
            opts["stdout"].write(
                b"ValueError: missing BYE ACK\nAuthorization: Bearer NEVER\n"
            )
            raise subprocess.CalledProcessError(1, cmd)

        with patch("product_stack.subprocess.run", side_effect=failure):
            with self.assertRaises(subprocess.CalledProcessError):
                stack.run("run", "--rm")
        log = (self.view / "1-acceptance.log").read_bytes()
        self.assertIn(b"missing BYE ACK", log)
        self.assertNotIn(b"NEVER", log)

    def test_only_confirmed_language_rejection_can_advance(self):
        import subprocess
        from product_recovery import series
        from product_provider import schedule

        row = schedule()[10]
        arm = "realtime"
        (self.root / "10.started").write_text(row["id"])
        status = dict(
            failure="report_language",
            phase="rejected",
            routes=["caller", arm, "summary", "plan", "rejected"],
            receipts={
                "caller": {"seconds": 9},
                arm: {"responses": {"a": {"input_tokens": 2, "output_tokens": 4}}},
                "summary": {"input_tokens": 1, "output_tokens": 2},
            },
        )
        seen = []

        def run(i):
            seen.append(i)
            if i == 10:
                folder = self.root / str(i)
                folder.mkdir(exist_ok=True)
                (folder / "status.json").write_text(json.dumps(status))
                raise subprocess.CalledProcessError(
                    42,
                    [
                        "docker",
                        "run",
                        "acceptance",
                        "python3",
                        "-u",
                        "/checks/product_call.py",
                    ],
                )

        summary = status["receipts"].pop("summary")
        with self.assertRaises(subprocess.CalledProcessError):
            series(self.root, self.view, run, first=10)
        self.assertEqual(seen, [10])
        self.assertFalse((self.root / "10.uncertain").exists())
        status["receipts"]["summary"] = summary
        for missing in ([], [None], [{"seconds": 0}]):
            status["receipts"][arm]["transcriptions"] = missing
            with self.assertRaises(subprocess.CalledProcessError):
                series(self.root, self.view, run, first=10)
        status["receipts"][arm]["transcriptions"] = [{"type": "duration", "seconds": 2}]
        seen.clear()
        series(self.root, self.view, run, first=10)
        self.assertEqual(seen, [10, 11])
        self.assertTrue((self.root / "10.uncertain").is_file())
        self.assertFalse((self.root / "10.complete").exists())
        self.assertIn("rejected 10", (self.view / "state").read_text())

    def _interruptions(
        self,
        failures,
        *,
        enabled=True,
        deadline=False,
        first=7,
        review=None,
        **overrides,
    ):
        import subprocess
        from product_recovery import series
        from product_provider import schedule

        self.visited = []

        def run(i):
            self.visited.append(i)
            row = schedule()[i]
            (self.root / f"{i}.started").write_text(row["id"])
            folder = self.root / str(i)
            folder.mkdir()
            if i not in failures:
                (self.root / f"{i}.complete").write_text(row["id"])
                return
            arm = "live" if row["profile"].startswith("gpt-live") else "realtime"
            status = dict(
                failure="LiveCloseTimeout",
                phase="summary",
                routes=["plan", "caller", arm, "summary"],
                partial_ms=88000,
                receipts={"caller": {"seconds": 87}},
            )
            code = 44
            if arm == "realtime":
                code = 43
                status.update(
                    failure="MediaInterrupted",
                    phase="caller",
                    routes=["plan", "caller", arm],
                    receipts={},
                )
            if deadline:
                code = 45
                status.update(
                    failure="PhoneTimeLimit",
                    phase="summary",
                    partial_ms=119000,
                    routes=["plan", "caller", arm, "summary"],
                    receipts={"caller": {"seconds": 120}},
                )
            if overrides.get("failure") == "MissingFinalTranscript":
                code = 44
                status.update(
                    phase="summary", routes=["plan", "caller", arm, "summary"]
                )
            status.update(overrides)
            (folder / "status.json").write_text(json.dumps(status))
            raise subprocess.CalledProcessError(
                code,
                [
                    "docker",
                    "run",
                    "acceptance",
                    "python3",
                    "-u",
                    "/checks/product_call.py",
                ],
            )

        series(
            self.root,
            self.view,
            run,
            first=first,
            skip_isolated=enabled,
            review_failed=review,
        )

    def test_isolated_interruptions_keep_reservations(self):
        before = (self.root / "reserved.json").read_bytes()
        self._interruptions({7, 9, 11})
        self.assertEqual(self.visited, list(range(7, 12)))
        self.assertEqual(before, (self.root / "reserved.json").read_bytes())
        for i in (7, 9, 11):
            self.assertEqual(
                (self.root / f"{i}.started").read_bytes(),
                (self.root / f"{i}.uncertain").read_bytes(),
            )
            self.assertFalse((self.root / f"{i}.complete").exists())
        self.assertIn("interrupted 7,9,11", (self.view / "state").read_text())

    def test_second_interruption_stops_before_next_attempt(self):
        import subprocess

        with self.assertRaises(subprocess.CalledProcessError):
            self._interruptions({7, 8})
        self.assertEqual(self.visited, [7, 8])
        self.assertEqual((self.view / "state").read_text().strip(), "stopped 8")
        self.assertTrue((self.root / "8.uncertain").exists())

    def test_provider_error_is_not_an_interruption(self):
        import subprocess

        with self.assertRaises(subprocess.CalledProcessError):
            self._interruptions({7}, failure="InvalidStatus")
        self.assertEqual(self.visited, [7])

    def test_generic_partial_cannot_advance(self):
        import subprocess

        with self.assertRaises(subprocess.CalledProcessError):
            self._interruptions({7}, failure="MediaInterrupted")
        self.assertEqual(self.visited, [7])

    def test_default_still_stops_on_first_break(self):
        import subprocess

        with self.assertRaises(subprocess.CalledProcessError):
            self._interruptions({7}, enabled=False)
        self.assertEqual(self.visited, [7])

    def test_missing_caller_receipt_blocks_close_timeout(self):
        import subprocess

        with self.assertRaises(subprocess.CalledProcessError):
            self._interruptions({7}, receipts={})
        self.assertEqual(self.visited, [7])

    def test_explicit_local_mode_also_handles_first_row(self):
        (self.root / "0").rmdir()
        (self.root / "0.started").unlink()
        self._interruptions({0}, first=0, deadline=True)
        self.assertEqual(self.visited, list(range(12)))
        self.assertTrue((self.root / "0.uncertain").is_file())

    def test_phone_cutoff_on_either_arm(self):
        self._interruptions({7, 9}, deadline=True)
        self.assertEqual(self.visited, list(range(7, 12)))
        self.assertIn("interrupted 7,9", (self.view / "state").read_text())

    def test_short_capture_is_not_a_cutoff(self):
        import subprocess

        with self.assertRaises(subprocess.CalledProcessError):
            self._interruptions({7}, deadline=True, partial_ms=118980)
        self.assertEqual(self.visited, [7])

    def test_blank_final_requires_both_receipts(self):
        receipts = {
            "caller": {"seconds": 99},
            "realtime": {
                "responses": {"a": {"input_tokens": 10, "output_tokens": 5}},
                "transcriptions": [{"type": "duration", "seconds": 2}],
            },
        }
        self._interruptions(
            {9}, first=9, failure="MissingFinalTranscript", receipts=receipts
        )
        self.assertEqual(self.visited, [9, 10, 11])
        self.assertTrue((self.root / "9.uncertain").exists())

    def test_blank_without_receipts_stops(self):
        import subprocess

        with self.assertRaises(subprocess.CalledProcessError):
            self._interruptions(
                {9},
                first=9,
                failure="MissingFinalTranscript",
                receipts={"caller": {"seconds": 90}},
            )
        self.assertEqual(self.visited, [9])

    def test_audio_review_requires_quarantine_and_does_not_resume_twice(self):
        import subprocess

        seen = []

        def review(i):
            self.assertTrue((self.root / f"{i}.uncertain").is_file())
            self.assertFalse((self.root / f"{i}.complete").exists())
            seen.append(i)

        with self.assertRaises(subprocess.CalledProcessError):
            self._interruptions({7, 8}, review=review)
        self.assertEqual(seen, [7])
        self.assertEqual(self.visited, [7, 8])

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
        import pwd, threading

        a = self.a
        sock = self.view / "continue.sock"
        ready = threading.Event()
        listen = socket.socket.listen

        def signal_listening(listener, backlog):
            listen(listener, backlog)
            ready.set()

        with (
            patch.object(a, "VIEW", self.view),
            patch.object(socket.socket, "listen", signal_listening),
            ThreadPoolExecutor(1) as pool,
        ):
            future = pool.submit(a.await_request, pwd.getpwuid(os.getuid()))
            self.assertTrue(ready.wait(3))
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
