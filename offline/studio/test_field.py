import asyncio
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from unittest.mock import patch

import pilot
import studio
import test_workshops
import workshops as w
from test_review import REV, VOICE, result
from test_studio import Fake


class Field(unittest.TestCase):
    def setUp(self):
        old = test_workshops.Workshops("test_cut")
        old.setUp()
        self.addCleanup(old.doCleanups)
        old.simulate("cut")
        self.root = old.root
        self.old = self.root / w.FILE
        self.archive = self.root / "synthetic.sqlite"

    def test_denial(self):
        with patch.object(pilot, "credential") as key:
            for sql in [
                "update series set prior=93000001",
                "update series set estimate=null where scenario='brakes'",
                "update series set state='started' where scenario='brakes_full'",
                "update series set reserved=0",
            ]:
                before = self.old.read_bytes()
                with pilot.ledger(self.old) as db:
                    db.execute(sql)
                with self.assertRaises(ValueError):
                    asyncio.run(w.launch_field(self.root, REV))
                self.old.write_bytes(before)
            with pilot.ledger(self.archive) as db:
                db.execute(
                    "insert into runs select 'second',created,json_set(metadata,'$.case','brakes_full'),audio from runs"
                )
            with self.assertRaises(ValueError):
                asyncio.run(w.launch_field(self.root, REV))
            key.assert_not_called()
            self.assertFalse((self.root / w.FIELD_FILE).exists())

    def test_budget_message(self):
        with pilot.ledger(self.old) as db:
            db.execute("update series set prior=93000001")
        with self.assertRaises(w.BudgetDenied):
            w.reserve_field(self.root, REV)

    def test_once(self):
        before = self.old.read_bytes()

        def attempt(_):
            try:
                w.reserve_field(self.root, REV)
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(8))), 1)
        self.assertEqual(before, self.old.read_bytes())
        rows = w.status(self.root, w.FIELD_FILE)
        self.assertEqual(len(rows), 5)
        self.assertTrue(
            all(x["prior"] == 42000000 and x["reserved"] == 1000000 for x in rows)
        )

    def simulate(self, cut):
        peers = []

        @asynccontextmanager
        async def socket(key):
            peer = Fake(
                "Arrivederci." if len(peers) % 2 == 0 else "Buona giornata!", VOICE
            )
            peers.append(peer)
            yield peer

        run = w.transport.run

        async def short(*a, **kw):
            return await run(*a, frames=4 if cut else 60, **kw)

        with (
            patch.object(w.transport, "run", short),
            patch.object(w.transport, "socket", socket),
            patch.object(pilot, "credential", return_value="fake"),
            patch.object(
                w.transport, "exchange", side_effect=lambda *a: result("ok")
            ) as judge,
        ):
            rows = asyncio.run(w.launch_field(self.root, REV))
            with self.assertRaises(ValueError):
                asyncio.run(w.launch_field(self.root, REV))
        self.assertEqual(len(peers), 2 if cut else 10)
        self.assertEqual(judge.call_count, len(peers))
        if cut:
            self.assertEqual([x["state"] for x in rows], ["cutoff"] + ["reserved"] * 4)
        else:
            records = [studio.get(self.archive, x["recording"], 0) for x in rows]
            self.assertEqual(
                [(r["case"], r["language"]) for r in records],
                [
                    ("brakes_full", "it"),
                    ("washer", "ru"),
                    ("tailor", "it"),
                    ("split_order", "ru"),
                    ("garage_callback", "it"),
                ],
            )
            self.assertEqual(records[-1]["direction"], "inbound")
            self.assertTrue(all(x["state"] == "received" for x in rows))

    def test_batch(self):
        self.simulate(False)

    def test_cutoff(self):
        self.simulate(True)


if __name__ == "__main__":
    unittest.main()
