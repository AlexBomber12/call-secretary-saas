import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/server/runtime"))
import gateway


class Route(unittest.TestCase):
    def test_numeric_exact(self):
        did = "+390600001"
        uri = "sip:" + did + "@peer:5060;line=ab34"
        to = "<sip:" + did + "@peer>"
        self.assertTrue(gateway.matches(did, uri, to))
        for bad in (
            uri.replace("01@", "02@"),
            uri.split(";")[0],
            uri + ";line=x",
            uri + "\n",
        ):
            self.assertFalse(gateway.matches(did, bad, to))
        self.assertFalse(gateway.matches(did, uri, to.replace("01@", "02@")))

    def test_active_drain(self):
        for bad in (
            "10 active channels\n0 active calls",
            "0 active channels\n1 active call",
            "",
        ):
            self.assertFalse(gateway.idle(bad))
        self.assertTrue(gateway.idle("0 active channels\n0 active calls"))


if __name__ == "__main__":
    unittest.main()
