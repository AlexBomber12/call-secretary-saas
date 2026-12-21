import asyncio
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pilot
from test_review import REV


class Pilot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ledger = self.root / "one.sqlite"

    def test_denied_before_key_or_dial(self):
        with (
            patch.object(pilot.transport, "run") as call,
            patch.object(pilot, "credential") as key,
        ):
            for prior in (0, -1, True, 33_198_357, 99_000_001):
                with self.assertRaises(ValueError):
                    asyncio.run(pilot.launch(self.root, REV, prior))
            key.assert_not_called()
            call.assert_not_called()

    def test_race(self):
        def attempt(_):
            try:
                pilot.reserve(self.ledger, REV, 99_000_000)
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(8))), 1)

    def test_lost_ack(self):
        with (
            patch.object(pilot.transport, "run", side_effect=TimeoutError) as call,
            patch.object(pilot, "credential", return_value="synthetic-key"),
        ):
            with self.assertRaises(TimeoutError):
                asyncio.run(pilot.launch(self.root, REV, 34_000_000))
            with self.assertRaises(ValueError):
                asyncio.run(pilot.launch(self.root, REV, 34_000_000))
            self.assertEqual(call.call_count, 1)
            self.assertEqual(pilot.status(self.root / pilot.FILE)["state"], "held")

    def simulate(self, over):
        from contextlib import asynccontextmanager

        from test_review import VOICE, result
        from test_studio import Fake

        run = pilot.transport.run

        async def short(*args, **kw):
            return await run(*args, frames=4, **kw)

        peers = iter(["a", "b"])

        @asynccontextmanager
        async def dial(key):
            yield Fake(next(peers), VOICE)

        reply = result()
        if over:
            reply["usage"]["input_tokens"] = 16001
        with (
            patch.object(pilot.transport, "socket", dial),
            patch.object(pilot.transport, "run", short),
            patch.object(pilot, "credential", return_value="fake"),
            patch.object(pilot.transport, "exchange", return_value=reply) as send,
        ):
            if over:
                with self.assertRaises(ValueError):
                    asyncio.run(pilot.launch(self.root, REV, 34_000_000))
                self.assertEqual(send.call_count, 1)
            else:
                asyncio.run(pilot.launch(self.root, REV, 34_000_000))
                self.assertEqual(send.call_count, 2)
            receipt = pilot.status(self.root / pilot.FILE)
            self.assertTrue(receipt["recording"])
            self.assertEqual(receipt["state"], "held" if over else "receipts_received")

    def test_over_limit(self):
        self.simulate(True)

    def test_full_path(self):
        self.simulate(False)

    def test_receipt(self):
        d = {
            "seconds": {"0": 60, "1": 60},
            "reviews": [
                {
                    k: {
                        "state": "complete",
                        "usage": {"input_tokens": 1000, "output_tokens": 500},
                    }
                    for k in ("peer", "owner")
                }
            ],
        }
        self.assertEqual(pilot.estimate(d), 172000)
        d["reviews"][0]["peer"]["usage"]["input_tokens"] = 20000
        with self.assertRaises(ValueError):
            pilot.estimate(d)


if __name__ == "__main__":
    unittest.main()
