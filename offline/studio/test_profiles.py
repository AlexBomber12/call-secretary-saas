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

    def test_late_opening(self):
        class Delayed(Fake):
            async def recv(self):
                if self.events.qsize() == 2:
                    while len(self.out) < 220:
                        await asyncio.sleep(0)
                return await super().recv()

        sleep = asyncio.sleep
        with p.catalogue(), patch.object(asyncio, "sleep", lambda delay: sleep(0)):
            trace = studio.Trace(REV, *p.JOBS[6], w.MODELS)
            asyncio.run(
                studio.bridge(
                    [Delayed("Goodbye.", VOICE), Delayed("Bye.", VOICE)], trace, 300
                )
            )
            self.assertEqual(trace.termination, "farewell")
            self.assertGreater(len(trace.pcm), 220 * 3840)

    def test_no_voice_stays_bounded(self):
        sleep = asyncio.sleep
        with p.catalogue(), patch.object(asyncio, "sleep", lambda delay: sleep(0)):
            trace = studio.Trace(REV, *p.JOBS[6], w.MODELS)
            asyncio.run(
                studio.bridge(
                    [Fake("a", studio.FRAME), Fake("b", studio.FRAME)], trace, 450
                )
            )
            self.assertEqual(trace.termination, "silence")
            self.assertEqual(len(trace.pcm), 400 * 3840)
            trace = studio.Trace(REV, *p.JOBS[6], w.MODELS)
            asyncio.run(studio.bridge([Fake("a", VOICE), Fake("b", VOICE)], trace, 450))
            self.assertEqual(trace.termination, "silence")
            self.assertEqual(len(trace.pcm), 201 * 3840)

    def test_continue(self):
        self.continuation(True)

    def test_no_extra_hold(self):
        self.continuation(False)

    def continuation(self, extra):
        p.reserve(self.root, p.ORIGINAL)
        with p.catalogue():
            for i, (case, lang) in enumerate(p.JOBS[:7]):
                trace = studio.Trace(p.ORIGINAL, case, lang, w.MODELS)
                for _ in range(200 if i == 6 else 1):
                    trace.frame(*([studio.FRAME if i == 6 else VOICE] * 2))
                trace.termination = "silence" if i == 6 else "farewell"
                trace.receipts = {0: 7, 1: 7}
                now = int(time.time())
                key = studio.save(self.db, trace, now)
                w.change(self.root, case, "reserved", "captured", key, file=p.FILE)
                if i < 6:
                    review.assess(self.db, key, now, lambda _: result("ok"))
                    w.change(
                        self.root,
                        case,
                        "captured",
                        "received",
                        key,
                        w.estimate(studio.get(self.db, key, now)),
                        file=p.FILE,
                    )
        path = self.root / p.FILE
        original = path.read_bytes()
        with patch.object(pilot, "credential") as credential:
            for sql in [
                "update series set state='started' where rowid=9",
                "update series set estimate=1 where rowid=1",
                "update series set prior=65000000",
                "update series set reserved=0 where rowid=7",
            ] + (["update series set prior=64000000"] if extra else []):
                with pilot.ledger(path) as db:
                    db.execute(sql)
                with self.assertRaises(ValueError):
                    asyncio.run(p.finish(self.root, REV, extra=extra))
                path.write_bytes(original)
            credential.assert_not_called()
        before = w.status(self.root, p.FILE)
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
                w.transport, "exchange", side_effect=lambda *a: result("ok")
            ) as judge,
        ):
            rows = asyncio.run(p.finish(self.root, REV, extra=extra))
            with self.assertRaises(ValueError):
                asyncio.run(p.finish(self.root, REV, extra=not extra))
        self.assertEqual(len(peers), 60 if extra else 58)
        self.assertEqual(judge.call_count, len(peers))
        self.assertEqual(rows[:7], before[:7])
        self.assertEqual(len(rows), 36 + int(extra))
        self.assertTrue(all(x["state"] == "received" for x in rows[7:]))
        self.assertEqual(
            sum(r["reserved"] for r in rows), (36 + int(extra)) * pilot.HOLD
        )
        if extra:
            self.assertEqual(
                studio.get(self.db, rows[-1]["recording"], 0)["scenario"],
                studio.get(self.db, before[6]["recording"], 0)["scenario"],
            )

    def test_unused_after_unknown_call(self):
        self.unused(True)

    def test_unused_after_clean_stop(self):
        self.unused(False)

    def unused(self, unknown):
        p.reserve(self.root, p.ORIGINAL)
        with p.catalogue():
            for i, (case, lang) in enumerate(p.JOBS[:18]):
                rev = p.ORIGINAL if i < 7 else p.REST
                trace = studio.Trace(rev, case, lang, w.MODELS)
                for _ in range(200 if i == 6 else 1):
                    trace.frame(*([studio.FRAME if i == 6 else VOICE] * 2))
                trace.termination = "silence" if i == 6 else "farewell"
                trace.receipts = {0: 7, 1: 7}
                now = int(time.time())
                key = studio.save(self.db, trace, now)
                w.change(self.root, case, "reserved", "captured", key, file=p.FILE)
                if i != 6:
                    review.assess(self.db, key, now, lambda _: result("ok"))
                    w.change(
                        self.root,
                        case,
                        "captured",
                        "received",
                        key,
                        w.estimate(studio.get(self.db, key, now)),
                        file=p.FILE,
                    )
        path = self.root / p.FILE
        with pilot.ledger(path) as db:
            db.execute("update series set revision=? where rowid>7", (p.REST,))
            db.execute(
                "insert into series select ?,revision,prior,reserved,state,null,null from series where rowid=36",
                (p.SPARE[0],),
            )
        if unknown:
            w.change(self.root, p.JOBS[18][0], "reserved", "started", file=p.FILE)
        before = w.status(self.root, p.FILE)
        original = path.read_bytes()
        with patch.object(pilot, "credential") as key:
            for sql in [
                "update series set prior=64000000",
                "update series set estimate=123 where rowid=13",
                "update series set state='reserved', recording=null,estimate=null where rowid=18",
                "update series set state='started' where rowid=35",
                "update series set state='reserved' where rowid=7",
            ]:
                with pilot.ledger(path) as db:
                    db.execute(sql)
                with self.assertRaises(ValueError):
                    asyncio.run(p.unused(self.root, REV))
                path.write_bytes(original)
            key.assert_not_called()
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
                w.transport, "exchange", side_effect=lambda *a: result("ok")
            ) as judge,
        ):
            rows = asyncio.run(p.unused(self.root, REV))
            with self.assertRaises(ValueError):
                asyncio.run(p.unused(self.root, REV))
        offset = 18 + int(unknown)
        self.assertEqual(len(peers), 2 * (37 - offset))
        self.assertEqual(judge.call_count, len(peers))
        self.assertEqual(rows[:offset], before[:offset])
        self.assertTrue(all(x["state"] == "received" for x in rows[offset:]))
        self.assertEqual(len(rows), 37)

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
