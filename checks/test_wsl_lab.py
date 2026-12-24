import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))
import wsl_lab as lab


class Local(unittest.TestCase):
    def test_context_pairs(self):
        from unittest.mock import patch
        from product_provider import schedule
        for timing in ("medium", "low"):
            with patch.dict("os.environ", {"CS_LIVE_AB": "context-" + timing}):
                rows = schedule()
                self.assertEqual(len({r["id"] for r in rows}), 12)
                for a, b in zip(rows[::2], rows[1::2]):
                    self.assertEqual(a["experiment"], "context-" + timing + "-v1")
                    self.assertEqual({lab.variant(a), lab.variant(b)},
                                     {"instruction-" + timing, "quiet-" + timing})
                    for key in ("scenario", "caller", "product", "profile"):
                        self.assertEqual(a[key], b[key])

    def test_unqualified_rehearsal_uses_selected_config_only_offline(self):
        self.assertEqual(lab.default_mode("rehearse"), "context-low-ab-rehearse")
        for mode in ("approved-new-30-0", "check", "timing-ab-rehearse"):
            self.assertEqual(lab.default_mode(mode), mode)

    def test_timing_pairs(self):
        from unittest.mock import patch
        from product_provider import schedule
        with patch.dict("os.environ", {"CS_LIVE_AB": "timing"}):
            rows = schedule()
            self.assertEqual(len({r["id"] for r in rows}), 12)
            self.assertEqual([lab.variant(r) for r in rows], list("MQQM" * 3))
            for a, b in zip(rows[::2], rows[1::2]):
                self.assertEqual(a["experiment"], "timing-v1")
                for key in ("scenario", "caller", "product", "profile"):
                    self.assertEqual(a[key], b[key])

    def test_floor_campaigns_are_archive_only(self):
        for campaign in ("turns", "native", "sufficiency"):
            with self.assertRaises(ValueError):
                lab.validate_launch(campaign, paid=True)
        for campaign in ("timing", "context-low", "context-medium"):
            lab.validate_launch(campaign, paid=True)
        lab.validate_launch("turns", paid=False)

    def test_turn_triples(self):
        from unittest.mock import patch
        from product_provider import schedule
        with patch.dict("os.environ", {"CS_LIVE_AB": "turns"}):
            rows = schedule()
            self.assertEqual(len({r["id"] for r in rows}), 12)
            self.assertEqual({r["lang"] for r in rows}, {"ru","es","en","fr"})
            for i in range(0,12,3):
                group = rows[i:i+3]
                self.assertEqual({r["arm"]:lab.variant(r) for r in group},
                                 {"A":"A","B":"Q","C":"S"})
                for r in group:
                    self.assertEqual(r["caller"], group[0]["caller"])
                    self.assertEqual(r["product"], group[0]["product"])
                    self.assertEqual(r["profile"], "gpt-live-1.2")
                    self.assertEqual(r["experiment"], "turns-v1")

    def test_replay_provenance(self):
        import report_replay as rr
        with TemporaryDirectory() as d:
            root = Path(d)
            name = "goals-v1-1"
            body = {"input": "test"}
            (root / "revision").write_text("a" * 40)
            (root / (name + ".json")).write_text('{"status":"completed","model":"gpt-6-luna"}')
            with self.assertRaises(ValueError):
                rr.result(root, name, body)
            (root / (name + ".started")).write_bytes(rr.digest(body))
            self.assertTrue(rr.result(root, name, body))
            with self.assertRaises(ValueError):
                rr.result(root, name, {"input": "different"})
            (root / (name + ".error")).touch()
            with self.assertRaises(ValueError):
                rr.result(root, name, body)

    def test_balanced_live_only(self):
        from product_provider import schedule
        from unittest.mock import patch

        base = schedule()
        with patch.dict("os.environ", {"CS_LIVE_AB": "1"}):
            rows = schedule()
        self.assertEqual(len(rows), 12)
        self.assertFalse({x["id"] for x in rows} & {x["id"] for x in base})
        self.assertEqual([x["arm"] for x in rows[::2]], list("ABABAB"))
        for a, b in zip(rows[::2], rows[1::2]):
            self.assertEqual({a["arm"], b["arm"]}, {"A", "B"})
            self.assertEqual(a["profile"], "gpt-live-1.2")
            self.assertEqual(
                {k: v for k, v in a.items() if k not in ("id", "arm")},
                {k: v for k, v in b.items() if k not in ("id", "arm")},
            )

    def test_goal_comparison(self):
        from product_provider import schedule
        from unittest.mock import patch

        with patch.dict("os.environ", {"CS_LIVE_AB": "1"}):
            old = schedule()
        with patch.dict("os.environ", {"CS_LIVE_AB": "goals"}):
            rows = schedule()
            self.assertIn(
                "CS_LIVE_AB=goals",
                lab.worker_command(
                    "csp0123456789abcdef-acceptance",
                    Path("/tmp/lab"),
                    0,
                    "none",
                    "cs-test",
                ),
            )
        self.assertFalse({x["id"] for x in old} & {x["id"] for x in rows})
        self.assertEqual(len(set(x["lang"] for x in rows)), 6)
        self.assertEqual(sum(x["direction"] == "inbound" for x in rows), 6)
        self.assertEqual([lab.variant(x) for x in rows], list("AGGAAGGAAGGA"))
        for a, b in zip(rows[::2], rows[1::2]):
            self.assertEqual(a["profile"], "gpt-live-1.2")
            self.assertEqual(
                {k: v for k, v in a.items() if k not in ("id", "arm")},
                {k: v for k, v in b.items() if k not in ("id", "arm")},
            )

    def test_isolation(self):
        cmd = lab.worker_command(
            "csp0123456789abcdef-acceptance", Path("/tmp/lab"), 0, "none", "cs-test"
        )
        self.assertIn("none", cmd)
        self.assertIn("--read-only", cmd)
        self.assertIn("65534:65534", cmd)
        self.assertFalse(any("docker.sock" in v or "host" == v for v in cmd))
        with self.assertRaises(ValueError):
            lab.worker_command("other", Path("/tmp/lab"), 0, "host", "cs-test")

    def test_review_cannot_dial_or_start_without_quarantine(self):
        with TemporaryDirectory() as d:
            root = Path(d) / "paid"
            lab.prepare(root, "a" * 40, 0)
            row = lab.claim(root, 0)

            def command():
                return lab.worker_command(
                    "csp0123456789abcdef-acceptance",
                    root,
                    0,
                    "bridge",
                    "cs-test",
                    review=True,
                )

            with self.assertRaises(FileNotFoundError):
                command()
            (root / "0.uncertain").write_text(row["id"])
            cmd = command()
            self.assertTrue(cmd[-1].endswith("0 audio-review"))
            self.assertTrue(any("0.uncertain:ro" in arg for arg in cmd))
            (root / "0.complete").write_text(row["id"])
            with self.assertRaises(ValueError):
                command()

    def test_review_checks_unchanged_budget(self):
        with TemporaryDirectory() as d:
            root = Path(d) / "paid"
            lab.prepare(root, "a" * 40, 0)
            row = lab.claim(root, 0)
            (root / "0.uncertain").write_text(row["id"])
            (root / "reserved.json").write_text("{}")
            with self.assertRaises(ValueError):
                lab.worker_command(
                    "csp0123456789abcdef-acceptance",
                    root,
                    0,
                    "bridge",
                    "cs-test",
                    review=True,
                )

    def test_no_replay_or_second_reserve(self):
        with TemporaryDirectory() as d:
            root = Path(d) / "paid"
            sha = "a" * 40
            lab.prepare(root, sha, 0)
            with self.assertRaises(FileExistsError):
                lab.prepare(root, sha, 0)
            with self.assertRaises(ValueError):
                lab.prepare(root, sha, 1)
            lab.claim(root, 0)
            before = (root / "reserved.json").read_bytes()
            lab.prepare(root, sha, 1)
            self.assertTrue((root / "0.uncertain").exists())
            self.assertEqual(before, (root / "reserved.json").read_bytes())
            with self.assertRaises(ValueError):
                lab.prepare(root, "b" * 40, 1)

    def test_no_secret_in_arguments(self):
        for value in (
            b"",
            b"sk-short",
            b"sk-" + b"a" * 600,
            b"sk-" + b"b" * 20 + b" x",
        ):
            with self.assertRaises(ValueError):
                lab.key_line(value)


if __name__ == "__main__":
    unittest.main()
