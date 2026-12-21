import asyncio
import json
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import studio
import transport as t
from test_review import REV, VOICE, result
from test_studio import Fake


class Transport(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "archive"
            peers = []

            @asynccontextmanager
            async def dial(key):
                peer = Fake(str(len(peers)), VOICE)
                peers.append(peer)
                yield peer

            http = MagicMock()
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps(result()).encode()
            with (
                patch.object(t, "socket", dial),
                patch.object(t, "HTTPSConnection", http),
            ):
                key = asyncio.run(
                    t.run(
                        db, REV, "garage", "it", ["gpt-live-1.2"] * 2, "fake", frames=5
                    )
                )
                self.assertEqual(len(peers), 2)
                self.assertEqual(http.call_count, 2)
                self.assertNotIn("fake", db.read_bytes().decode("latin1"))
                for call in http.return_value.request.call_args_list:
                    self.assertEqual(call.args[:2], ("POST", "/v1/responses"))
                self.assertEqual(len(studio.get(db, key, 0)["reviews"]), 1)

    def test_reject_redirect(self):
        with patch.object(t, "HTTPSConnection") as http:
            http.return_value.getresponse.return_value.status = 307
            with self.assertRaises(ValueError):
                t.exchange("fake", {"model": "gpt-6.3-astra", "store": False})
            self.assertEqual(http.call_count, 1)
            http.return_value.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
