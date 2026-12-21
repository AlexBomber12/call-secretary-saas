import asyncio
import json
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import patch

import pilot
import review
import studio
import workshops as w
from test_review import REV, VOICE, result
from test_studio import Fake


class Sample(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive = self.root / "synthetic.sqlite"
        self.path = self.root / w.FIELD_FILE
        w.admit(
            self.root, w.FIELD_FILE, w.FIELD_REVISION, 42000000, [k for k, _ in w.FIELD]
        )
        for i, (case, lang) in enumerate(w.FIELD):
            rev = [w.FIELD_REVISION, w.TAIL_REVISION] + [w.REMAINING_REVISION] * 3
            trace = studio.Trace(rev[i], case, lang, w.MODELS)
            trace.frame(VOICE, VOICE)
            trace.termination = "farewell" if i != 2 else "silence"
            trace.receipts = {0: 1, 1: 1}
            now = int(time.time())
            key = studio.save(self.archive, trace, now)
            if i < 2:
                with self.assertRaises(TimeoutError):
                    review.assess(
                        self.archive,
                        key,
                        now,
                        iter_exchange([result("ok"), TimeoutError()]),
                    )
                cost = None
            else:
                review.assess(self.archive, key, now, lambda _: result("ok"))
                cost = w.estimate(studio.get(self.archive, key, now))
            with pilot.ledger(self.path) as db:
                db.execute(
                    "update series set state=?, revision=?, recording=?,estimate=? where scenario=?",
                    ("captured" if i < 2 else "received", rev[i], key, cost, case),
                )

    def test_matrix(self):
        self.assertEqual(len(w.SAMPLE), 16)
        self.assertFalse(set(dict(w.SAMPLE)) & set(dict(w.FIELD)))
        for language in ("it", "ru"):
            for side in ("inbound", "outbound"):
                self.assertEqual(
                    sum(
                        lang == language and studio.direction(case) == side
                        for case, lang in w.SAMPLE
                    ),
                    4,
                )
        for case, lang in w.SAMPLE:
            self.assertEqual(studio.frame_limit(case), 4500)
            trace = studio.Trace(REV, case, lang, w.MODELS)
            peer, secretary = [
                json.loads(studio.start(trace, i))["session"]["instructions"]
                for i in (0, 1)
            ]
            for hidden in ("SDH", "C-417", "T-903", "lockbox", "green gate"):
                if hidden in peer:
                    self.assertNotIn(hidden, secretary)

    def test_refuse(self):
        before = self.path.read_bytes()
        with patch.object(pilot, "credential") as key:
            for sql in [
                "update series set prior=79000001",
                "update series set estimate=1 where scenario='tailor'",
                "update series set state='started' where scenario='washer'",
                "delete from series where scenario='garage_callback'",
                "update series set reserved=0",
            ]:
                with pilot.ledger(self.path) as db:
                    db.execute(sql)
                with self.assertRaises(ValueError):
                    asyncio.run(w.launch_sample(self.root, REV))
                self.path.write_bytes(before)
            with pilot.ledger(self.archive) as db:
                db.execute(
                    "insert into runs select 'duplicate',created,json_set(metadata,'$.case',?),audio from runs limit 1",
                    (w.SAMPLE[0][0],),
                )
            with self.assertRaises(ValueError):
                asyncio.run(w.launch_sample(self.root, REV))
            key.assert_not_called()
            self.assertFalse((self.root / w.SAMPLE_FILE).exists())

    def test_race(self):
        before = self.path.read_bytes()

        def attempt(_):
            try:
                w.reserve_sample(self.root, REV)
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(8))), 1)
        self.assertEqual(before, self.path.read_bytes())
        rows = w.status(self.root, w.SAMPLE_FILE)
        self.assertEqual(len(rows), 16)
        self.assertTrue(
            all(x["prior"] == 47000000 and x["reserved"] == 1000000 for x in rows)
        )

    def test_batch(self):
        peers = []

        @asynccontextmanager
        async def socket(key):
            peer = Fake(
                "Arrivederci." if len(peers) % 2 == 0 else "Buona giornata!", VOICE
            )
            peers.append(peer)
            yield peer

        with (
            patch.object(w.transport, "socket", socket),
            patch.object(pilot, "credential", return_value="fake"),
            patch.object(
                w.transport, "exchange", side_effect=lambda *a: result("ok")
            ) as judge,
        ):
            rows = asyncio.run(w.launch_sample(self.root, REV))
            with self.assertRaises(ValueError):
                asyncio.run(w.launch_sample(self.root, REV))
        self.assertEqual(len(peers), 32)
        self.assertEqual(judge.call_count, 32)
        self.assertEqual(
            [
                (x["scenario"], studio.get(self.archive, x["recording"], 0)["language"])
                for x in rows
            ],
            list(w.SAMPLE),
        )
        self.assertTrue(all(x["state"] == "received" for x in rows))


def iter_exchange(items):
    iterator = iter(items)

    def exchange(_):
        item = next(iterator)
        if isinstance(item, Exception):
            raise item
        return item

    return exchange


if __name__ == "__main__":
    unittest.main()
