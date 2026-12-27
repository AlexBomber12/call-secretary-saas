"""Offline T04/T16. Check routing before AGI can send any admission."""
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"gateway"))
import registered as r


class Registered(unittest.TestCase):
    def test_presentation_is_not_a_route(self):
        did="+390600001"
        contact="sip:"+did+"@127.0.0.1:5060;line=ab31"
        to="sip:"+did+"@fixture.invalid"
        self.assertTrue(r.matches(did,contact,to))
        self.assertTrue(r.matches(did,contact,"<"+to+">"))
        self.assertFalse(r.matches(did,contact,"<"+to))
        for dest,other in [(contact.replace("001","002"),to),(contact,to.replace("001","002")),
            (contact.split(";")[0],to),("",to),(contact,""),(contact+";line=ab31",to),
            (contact,to+"\r\nTo: evil"),(contact.replace("001","0010"),to)]:
            self.assertFalse(r.matches(did,dest,other))

    def test_stale_actions_cannot_reopen(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            self.assertFalse(r.opened(root))
            r.transition(root,"arm")
            self.assertTrue(r.opened(root))
            with self.assertRaises(RuntimeError):r.transition(root,"arm")
            r.transition(root,"drain")
            self.assertFalse(r.opened(root))
            with self.assertRaises(RuntimeError):r.transition(root,"arm")
            self.assertFalse(r.opened(root))


if __name__=="__main__":
    unittest.main()
