import base64
import unittest

import screen_wire as w
import spark_screen as s


class Peer:
    def __init__(self, r):
        self.r = r
        self.queue = []
        self.gens = 0
        self.session = {"model": r["model"], "id": "session"}
        self.closed = False

    async def send(self, data):
        event = w.json.loads(data)
        k = event["type"]
        if k == "session.update":
            self.queue.append(
                {
                    "type": "session.updated",
                    "session": {**event["session"], **self.session},
                }
            )
        if k == "response.create":
            self.gens += 1
            id_ = str(self.gens)
            self.queue.extend(
                [
                    {"type": "response.created", "response": {"id": id_}},
                    {
                        "type": "response.output_audio.delta",
                        "response_id": id_,
                        "delta": base64.b64encode(b"ab" * 4800).decode(),
                    },
                    {
                        "type": "response.output_audio_transcript.delta",
                        "response_id": id_,
                        "delta": "Buongiorno",
                    },
                    {
                        "type": "response.done",
                        "response": {
                            "id": id_,
                            "status": "completed",
                            "usage": {"input_tokens": 10, "output_tokens": 20},
                        },
                    },
                ]
            )
        if k == "session.start":
            self.queue.append(
                {
                    "type": "session.started",
                    "session": {**self.session, "delegation": {"type": "client"}},
                }
            )
        if k == "session.close":
            self.closed = True
            self.queue.append(
                {
                    "type": "session.closed",
                    "session": self.session,
                    "reason": "close_requested",
                    "usage": {"seconds": 4},
                }
            )

    async def recv(self):
        return w.json.dumps(self.queue.pop(0))


class Wire(unittest.IsolatedAsyncioTestCase):
    async def test_turns(self):
        r = s.plan()[2]
        p = Peer(r)
        result = await w.exercise(p, r, {"I1": b"xx" * 4800})
        self.assertEqual(p.gens, 2)
        self.assertEqual(result["cost"], 3200)
        self.assertEqual(len(result["heard"]), 2)

    async def test_identity(self):
        for r in s.plan()[:4]:
            p = Peer(r)
            p.session["model"] = "wrong"
            with self.assertRaises(s.Stop):
                await w.exercise(p, r, {})
            self.assertEqual(p.gens, 0)

    async def test_live(self):
        r = s.plan()[0]
        p = Peer(r)

        async def fake(*args):
            return "Salve", 250

        result = await w.exercise(p, r, {"I1": b"xx" * 4800}, live_turn=fake)
        self.assertTrue(p.closed)
        self.assertEqual(result["cost"], 3334)
        self.assertEqual(result["delay"], 250)

    async def test_terminal_usage(self):
        class Partial(Peer):
            async def recv(self):
                e = self.queue.pop(0)
                if self.gens == 2 and e["type"] == "response.done":
                    e["response"].update(
                        status="incomplete",
                        status_details={
                            "reason": "max_output_tokens",
                            "error": "private",
                        },
                    )
                return w.json.dumps(e)

        row = s.plan()[2]
        result = await w.exercise(Partial(row), row, {"I1": b"xx" * 4800})
        self.assertEqual(result["cost"], 3200)
        self.assertEqual(result["failure"], "incomplete_max_output_tokens")
        self.assertNotIn("private", str(result))
        self.assertFalse(result["heard"])

    async def test_mismatch_and_absent_usage(self):
        for fault in ({"id": "other"}, {"usage": None}):

            class Unconfirmed(Peer):
                async def recv(self, fault=fault):
                    e = self.queue.pop(0)
                    if e["type"] == "response.done":
                        e["response"].update(status="failed", **fault)
                    return w.json.dumps(e)

            r = s.plan()[3]
            with self.assertRaises(s.Stop):
                await w.exercise(Unconfirmed(r), r, {})

    async def test_delegation_denied_and_closed(self):
        class Request(Peer):
            target = "client"

            async def send(self, data):
                await super().send(data)
                if w.json.loads(data)["type"] == "session.start":
                    self.queue.append(
                        {
                            "type": "session.delegation.created",
                            "delegation": {"id": "job", "target": self.target},
                        }
                    )

        row = s.plan()[0]
        peer = Request(row)
        result = await w.exercise(peer, row, {})
        self.assertTrue(peer.closed)
        self.assertEqual(peer.gens, 0)
        self.assertEqual(result["failure"], "client_delegation_denied")
        self.assertEqual(result["cost"], 3334)
        for t in ("responses", "decisions", None):
            peer = Request(row)
            peer.target = t
            with self.assertRaises(s.Stop):
                await w.exercise(peer, row, {})

    async def test_overlap(self):
        from unittest.mock import patch

        class Dialogue:
            t = 0

            async def send(self, data):
                pass

            async def recv(self):
                self.t += 1
                if self.t in (1, 58):
                    return w.json.dumps(
                        {
                            "type": "session.output_audio.delta",
                            "delta": base64.b64encode(b"ab" * 200).decode(),
                        }
                    )
                if self.t == 57:
                    return w.json.dumps(
                        {"type": "session.output_transcript.delta", "delta": "Reply"}
                    )
                raise TimeoutError

        peer = Dialogue()
        with patch.object(w, "clock", lambda: peer.t / 25):
            text, delay = await w.live_turn(peer, b"xx" * 48000)
        self.assertEqual(text, "Reply")
        self.assertIsNone(delay)

    def test_control(self):
        self.assertTrue(w.follow("O1", "Il prezzo include la manodopera?"))
        self.assertFalse(w.follow("O1", "Grazie!"))
        self.assertTrue(w.follow("O2", "Я не могу сообщить фамилию."))
        self.assertFalse(w.follow("O3", "Prenoto ora."))


if __name__ == "__main__":
    unittest.main()
