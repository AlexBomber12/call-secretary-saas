import asyncio
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import patch

import pilot
import profiles as p
import review
import studio
import workshops as w
from test_review import REV, VOICE, result
from test_studio import Fake


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "synthetic.sqlite"
        self.path = self.root / w.SAMPLE_FILE
        w.admit(self.root, w.SAMPLE_FILE, p.BASELINE, 42000000, tuple(studio.EVERYDAY))
        for case, lang in w.SAMPLE:
            trace = studio.Trace(p.BASELINE, case, lang, w.MODELS)
            trace.frame(VOICE, VOICE)
            trace.termination = "farewell"
            trace.receipts = {0: 1, 1: 1}
            now = int(time.time())
            key = studio.save(self.db, trace, now)
            review.assess(self.db, key, now, lambda _: result("ok"))
            cost = w.estimate(studio.get(self.db, key, now))
            with pilot.ledger(self.path) as db:
                db.execute(
                    "update series set state='received',recording=?,estimate=? where scenario=?",
                    (key, cost, case),
                )

    def test_equivalent_tasks(self):
        self.assertEqual(len(p.JOBS), 36)
        self.assertEqual(len(dict(p.JOBS)), 36)
        before = dict(studio.ROLES)
        with p.catalogue():
            for language in ("it", "ru", "es", "en", "fr", "de"):
                for direction in ("inbound", "outbound"):
                    group = [
                        case
                        for case, lang in p.JOBS
                        if lang == language and studio.direction(case) == direction
                    ]
                    self.assertEqual(len(group), 3)
                    traces = [studio.Trace(REV, c, language, w.MODELS) for c in group]
                    self.assertEqual(len({studio.start(t, 1) for t in traces}), 1)
                    self.assertEqual(len({studio.start(t, 0) for t in traces}), 3)
                    self.assertEqual(
                        len(
                            {
                                studio.ROLES[c][0].split("Speaking style:")[0]
                                for c in group
                            }
                        ),
                        1,
                    )
                    for t in traces:
                        self.assertNotIn("Speaking style:", studio.start(t, 1))
                        self.assertIn(studio.LANGUAGES[language], studio.start(t, 1))
                        self.assertEqual(studio.frame_limit(t.case), 4500)
        self.assertEqual(before, studio.ROLES)
        self.assertEqual(studio.CAP, 512 * 1024 * 1024)
        for word in (
            "До свидания.",
            "Arrivederci!",
            "Goodbye.",
            "Hasta luego.",
            "Au revoir !",
            "Auf Wiedersehen.",
        ):
            self.assertEqual(studio.ending([word, word], 40, False), "farewell")
            self.assertIsNone(studio.ending([word, "wait"], 40, False))

    def test_no_spend(self):
        original = self.path.read_bytes()
        with patch.object(pilot, "credential") as key:
            for sql in [
                "update series set prior=48000001",
                "update series set estimate=999",
                "update series set state='started'",
                "delete from series where scenario='water_notice'",
                "update series set reserved=0",
            ]:
                with pilot.ledger(self.path) as db:
                    db.execute(sql)
                with self.assertRaises(ValueError):
                    asyncio.run(p.launch(self.root, REV))
                self.path.write_bytes(original)
            with (
                patch.object(p, "ARCHIVE_LIMIT", 512 * 1024 * 1024),
                self.assertRaises(ValueError),
            ):
                asyncio.run(p.launch(self.root, REV))
            with pilot.ledger(self.db) as db:
                db.execute(
                    "insert into runs select 'copy',created,json_set(metadata,'$.case',?),audio from runs limit 1",
                    (p.JOBS[0][0],),
                )
            with self.assertRaises(ValueError):
                asyncio.run(p.launch(self.root, REV))
            key.assert_not_called()
            self.assertFalse((self.root / p.FILE).exists())

    def test_race(self):
        before = self.path.read_bytes()

        def attempt(_):
            try:
                p.reserve(self.root, REV)
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(attempt, range(2))), 1)
        self.assertEqual(before, self.path.read_bytes())
        rows = w.status(self.root, p.FILE)
        self.assertEqual(len(rows), 36)
        self.assertTrue(
            all(x["prior"] == 58000000 and x["reserved"] == 1000000 for x in rows)
        )

    def test_series(self):
        self.simulate(False)

    def test_lost(self):
        self.simulate(True)

    def simulate(self, lost):
        peers = []

        @asynccontextmanager
        async def socket(key):
            peer = Fake("Goodbye." if len(peers) % 2 == 0 else "Hasta luego!", VOICE)
            peers.append(peer)
            yield peer

        sleep = asyncio.sleep
        with (
            patch.object(w.transport, "socket", socket),
            patch.object(asyncio, "sleep", lambda delay: sleep(0)),
            patch.object(pilot, "credential", return_value="fake"),
            patch.object(
                w.transport,
                "exchange",
                side_effect=[result("ok"), TimeoutError]
                if lost
                else lambda *a: result("ok"),
            ) as judge,
        ):
            if lost:
                with self.assertRaises(TimeoutError):
                    asyncio.run(p.launch(self.root, REV))
            else:
                asyncio.run(p.launch(self.root, REV))
            with self.assertRaises(ValueError):
                asyncio.run(p.launch(self.root, REV))
        self.assertEqual(len(peers), 2 if lost else 72)
        self.assertEqual(judge.call_count, len(peers))
        rows = w.status(self.root, p.FILE)
        if lost:
            self.assertEqual(
                [x["state"] for x in rows], ["captured"] + ["reserved"] * 35
            )
        else:
            self.assertEqual(
                [
                    (x["scenario"], studio.get(self.db, x["recording"], 0)["language"])
                    for x in rows
                ],
                list(p.JOBS),
            )
            self.assertTrue(all(x["state"] == "received" for x in rows))


if __name__ == "__main__":
    unittest.main()
