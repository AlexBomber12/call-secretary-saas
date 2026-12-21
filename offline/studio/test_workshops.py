import asyncio
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import patch

import pilot
import studio
import workshops as w
from test_review import REV, VOICE, result
from test_studio import Fake


class Workshops(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.previous = self.root / pilot.FILE
        pilot.reserve(self.previous, REV, 99_000_000)
        with pilot.ledger(self.previous) as c:
            c.execute("update pilot set estimate=101256,recording=?", ("c" * 32,))

    def test_automatic_history(self):
        with pilot.ledger(self.previous) as c:
            c.execute(
                "update pilot set revision=?",
                ("5bc9765fb83845dafb4e999a30767858a90c0b30",),
            )
        before = self.previous.read_bytes()
        w.reserve(self.root, REV)
        rows = w.status(self.root)
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            rows[0]["prior"] + sum(x["reserved"] for x in rows), 36_198_358
        )
        self.assertEqual(before, self.previous.read_bytes())
        with self.assertRaises(ValueError):
            w.reserve(self.root, REV, 34_199_000)

    def test_never_discount_other_prior(self):
        with self.assertRaises(ValueError):
            w.reserve(self.root, REV)
        with pilot.ledger(self.previous) as c:
            c.execute(
                "update pilot set revision=?,prior=98000000",
                ("5bc9765fb83845dafb4e999a30767858a90c0b30",),
            )
        with self.assertRaises(ValueError):
            w.reserve(self.root, REV)
        with pilot.ledger(self.previous) as c:
            c.execute("update pilot set prior=99000000,estimate=null")
        with self.assertRaises(ValueError):
            w.reserve(self.root, REV)
        self.assertFalse((self.root / w.FILE).exists())

    def test_dollars(self):
        for value in (
            "99",
            "99.00",
            "98.01",
            "100.00",
            "1.1",
            "98000000",
            "0.00",
            "NaN",
            "-9.90",
        ):
            with self.assertRaises(ValueError):
                w.dollars(value)
        self.assertEqual(w.dollars("98.00"), 98_000_000)
        self.assertEqual(w.dollars("6,07"), 6_070_000)

    def test_empty(self):
        with patch.object(studio, "ending", return_value="silence"):
            self.simulate("empty")

    def test_denial(self):
        with patch.object(pilot, "credential") as key:
            for amount in (-1, True, 98_000_001, 100_000_000):
                with self.assertRaises(ValueError):
                    asyncio.run(w.launch(self.root, REV, amount))
            with pilot.ledger(self.previous) as c:
                c.execute("update pilot set estimate=null")
            with self.assertRaises(ValueError):
                asyncio.run(w.launch(self.root, REV, 40_000_000))
            key.assert_not_called()

    def test_race(self):
        before = self.previous.read_bytes()

        def attempt(_):
            try:
                w.reserve(self.root, REV, 98_000_000)
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(8))), 1)
        self.assertEqual(self.previous.read_bytes(), before)
        self.assertEqual(len(w.status(self.root)), 2)

    def test_floor(self):
        w.reserve(self.root, REV, 1)
        for row in w.status(self.root):
            self.assertGreaterEqual(row["prior"], pilot.FLOOR + pilot.HOLD)
            self.assertEqual(row["reserved"], 1_000_000)

    def test_ceiling(self):
        usage = {"input_tokens": 15000, "output_tokens": 2000}
        data = {
            "seconds": {"0": 200, "1": 200},
            "reviews": [
                {k: {"state": "complete", "usage": usage} for k in ("peer", "owner")}
            ],
        }
        self.assertLess(w.estimate(data), pilot.HOLD)
        with self.assertRaises(ValueError):
            pilot.estimate(data)

    def simulate(self, mode):
        peers = []

        @asynccontextmanager
        async def socket(key):
            peer = Fake(
                "Arrivederci." if len(peers) % 2 == 0 else "Buona giornata!",
                studio.FRAME if mode == "empty" else VOICE,
            )
            peers.append(peer)
            yield peer

        send_count = 0

        def judge(key, body):
            nonlocal send_count
            send_count += 1
            if mode == "lost" and send_count == 2:
                raise TimeoutError
            response = result("ok")
            if mode == "over":
                response["usage"]["input_tokens"] = 15001
            return response

        run = w.transport.run

        async def short(*a, **kw):
            return await run(*a, frames=4 if mode == "cut" else 60, **kw)

        with (
            patch.object(w.transport, "run", short),
            patch.object(w.transport, "socket", socket),
            patch.object(pilot, "credential", return_value="fake"),
            patch.object(w.transport, "exchange", judge),
        ):
            if mode in ("lost", "over", "empty"):
                with self.assertRaises(TimeoutError if mode == "lost" else ValueError):
                    asyncio.run(w.launch(self.root, REV, 40_000_000))
            else:
                asyncio.run(w.launch(self.root, REV, 40_000_000))
            with self.assertRaises(ValueError):
                asyncio.run(w.launch(self.root, REV, 40_000_000))
        rows = w.status(self.root)
        self.assertEqual(len(peers), 4 if mode == "ok" else 2)
        self.assertEqual(
            send_count, {"ok": 4, "cut": 2, "lost": 2, "over": 1, "empty": 0}[mode]
        )
        self.assertTrue(rows[0]["recording"])
        if mode == "ok":
            self.assertEqual([x["scenario"] for x in rows], ["brakes", "brakes_full"])
            self.assertNotEqual(rows[0]["recording"], rows[1]["recording"])
            self.assertEqual(peers[1].out[0], peers[3].out[0])
            self.assertNotEqual(peers[0].out[0], peers[2].out[0])
            self.assertTrue(all(x["estimate"] for x in rows))
        else:
            self.assertIsNone(rows[1]["recording"])
            self.assertEqual(rows[1]["state"], "reserved")
        if mode == "lost":
            data = studio.get(self.root / "synthetic.sqlite", rows[0]["recording"], 0)
            self.assertEqual(data["reviews"][0]["peer"]["state"], "complete")
            self.assertIsNone(rows[0]["estimate"])

    def test_two(self):
        self.simulate("ok")

    def test_lost(self):
        self.simulate("lost")

    def test_cut(self):
        self.simulate("cut")

    def test_over(self):
        self.simulate("over")


if __name__ == "__main__":
    unittest.main()
