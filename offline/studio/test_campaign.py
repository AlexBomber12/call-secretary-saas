import asyncio
import contextlib
import io
import tempfile
import time
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import patch

import campaign as c
import pilot
import profiles as p
import studio
import workshops as w
from test_review import REV, VOICE, result
from test_studio import Fake


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ledger = self.root / p.FILE
        self.archive = self.root / "synthetic.sqlite"
        self.jobs = p.JOBS + (p.SPARE,)
        w.admit(self.root, p.FILE, c.PREVIOUS, 58000000, [k for k, _ in self.jobs])
        with studio.archive(self.archive, 0):
            pass
        self.peers = []

        @asynccontextmanager
        async def socket(key):
            peer = Fake("Goodbye." if len(self.peers) % 2 == 0 else "Bye.", VOICE)
            self.peers.append(peer)
            yield peer

        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(p.catalogue())
        sleep = asyncio.sleep
        self.stack.enter_context(patch.object(asyncio, "sleep", lambda delay: sleep(0)))
        self.stack.enter_context(patch.object(w.transport, "socket", socket))
        self.credential = self.stack.enter_context(
            patch.object(pilot, "credential", return_value="fake")
        )
        self.exchange = self.stack.enter_context(
            patch.object(w.transport, "exchange", side_effect=lambda *a: result("ok"))
        )
        self.log = io.StringIO()
        self.stack.enter_context(contextlib.redirect_stdout(self.log))

    def test_existing_and_repeated_interruptions(self):
        for case, _ in self.jobs[:2]:
            w.change(self.root, case, "reserved", "started", file=p.FILE)
        asyncio.run(w.run_series(self.root, c.PREVIOUS, p.FILE, self.jobs[2:5]))
        self.credential.reset_mock()
        before = [x.read_bytes() for x in (self.ledger, self.archive)]
        plan = c.plan(self.root, REV)
        self.assertEqual(len(plan.pending), 32)
        self.assertEqual(plan.held, 2)
        self.assertEqual([x.read_bytes() for x in (self.ledger, self.archive)], before)
        self.credential.assert_not_called()
        self.exchange.side_effect = [result("ok"), TimeoutError("secret details")]
        with self.assertRaises(TimeoutError):
            asyncio.run(c.resume(self.root, REV, plan))
        self.assertIn("review_owner", self.log.getvalue())
        self.assertNotIn("secret details", self.log.getvalue())
        self.assertEqual(c.plan(self.root, REV).held, 3)
        with self.assertRaises(ValueError):
            asyncio.run(c.resume(self.root, REV, plan))
        self.exchange.side_effect = lambda *a: result("ok")
        asyncio.run(c.resume(self.root, REV, c.plan(self.root, REV)))
        self.assertEqual(len(self.peers), 70)
        self.credential.reset_mock()
        after = c.plan(self.root, REV)
        self.assertEqual((len(after.pending), after.completed, after.held), (0, 34, 3))
        asyncio.run(c.resume(self.root, REV, after))
        self.credential.assert_not_called()
        self.assertEqual(self.exchange.call_count, 70)
        self.assertEqual(
            [r["state"] for r in w.status(self.root, p.FILE)][:6],
            ["started"] * 2 + ["received"] * 3 + ["captured"],
        )

    def test_no_replay_after_disconnect(self):
        with (
            patch.object(w.transport, "socket", side_effect=ConnectionError("private")),
            self.assertRaises(ConnectionError),
        ):
            asyncio.run(c.resume(self.root, REV, c.plan(self.root, REV)))
        self.assertNotIn("private", self.log.getvalue())
        self.assertIn("socket_peer", self.log.getvalue())
        self.assertEqual(c.plan(self.root, REV).pending, self.jobs[1:])
        self.assertEqual(w.status(self.root, p.FILE)[0]["state"], "started")

    def test_corruption_and_orphans(self):
        rows = self.ledger.read_bytes()
        for sql in [
            "update series set state='other'",
            "update series set prior=64000000",
            "update series set reserved=0",
            "update series set revision='bad'",
            "delete from series where rowid=9",
            "update series set recording='abcd' where rowid=3",
        ]:
            with pilot.ledger(self.ledger) as db:
                db.execute(sql)
            with self.assertRaises(ValueError):
                c.plan(self.root, REV)
            self.ledger.write_bytes(rows)
        asyncio.run(w.run_series(self.root, c.PREVIOUS, p.FILE, self.jobs[:1]))
        self.ledger.write_bytes(rows)
        with self.assertRaises(ValueError):
            c.plan(self.root, REV)

    def test_legacy_three_revisions(self):
        for lo, hi, rev in ((0, 6, p.ORIGINAL), (7, 18, p.REST), (19, 33, c.PREVIOUS)):
            asyncio.run(w.run_series(self.root, rev, p.FILE, self.jobs[lo:hi]))
        for i, rev in ((6, p.ORIGINAL), (18, p.REST), (33, c.PREVIOUS)):
            w.change(
                self.root,
                self.jobs[i][0],
                "reserved",
                "started",
                file=p.FILE,
                revision=rev,
            )
        case, lang = self.jobs[6]
        silent = studio.Trace(p.ORIGINAL, case, lang, w.MODELS)
        silent.termination = "silence"
        silent.receipts = {0: 7, 1: 7}
        for _ in range(200):
            silent.frame(studio.FRAME, studio.FRAME)
        key = studio.save(self.archive, silent, int(time.time()))
        w.change(self.root, case, "started", "captured", key, file=p.FILE)
        snapshot = c.plan(self.root, REV)
        self.assertEqual(
            (snapshot.completed, snapshot.held, snapshot.pending),
            (31, 3, self.jobs[34:]),
        )
        self.exchange.reset_mock()
        after = asyncio.run(c.resume(self.root, REV, snapshot))
        self.assertEqual((after.completed, after.held, after.pending), (34, 3, ()))
        self.assertEqual(self.exchange.call_count, 6)
        with pilot.ledger(self.archive) as db:
            db.execute("update runs set audio=x'00' where id=?", (key,))
        with self.assertRaises(ValueError):
            c.plan(self.root, REV)

    def test_queue_diagnostic(self):
        peers = [Fake("first", bytes(240002)), Fake("other", VOICE)]
        trace = studio.Trace(REV, *self.jobs[0], w.MODELS)
        with self.assertRaises(ValueError) as err:
            asyncio.run(studio.bridge(peers, trace, frames=4))
        self.assertEqual(c.failure(err.exception), "audio_backlog")
        self.assertEqual(c.failure(ValueError("secret")), "validation")

    def test_owner_scope(self):
        scope = ",".join(case for case, _ in self.jobs[-3:])
        c.authorize(self.jobs[-3:], scope)
        c.authorize(self.jobs[-1:], scope)
        c.authorize((), scope)
        for pending, raw in [
            (self.jobs[-4:], scope),
            ((), ""),
            ((), scope + ",other"),
            ((), scope + "," + scope),
        ]:
            with self.assertRaises(ValueError):
                c.authorize(pending, raw)

    def test_lock(self):
        with c.exclusive(self.root), self.assertRaises(BlockingIOError):
            asyncio.run(c.resume(self.root, REV, c.plan(self.root, REV)))
        self.credential.assert_not_called()


if __name__ == "__main__":
    unittest.main()
