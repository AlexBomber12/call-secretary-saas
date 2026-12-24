import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"deploy/server/runtime"))
from gateway import render

class Carrier(unittest.TestCase):
    def test_strict_template(self):
        config = render("sip.example.org",5060,"testuser","A2"*18)
        self.assertIn("line=yes",config)
        self.assertIn("context=refuse",config)
        self.assertNotIn("identify_by=ip",config)
        for k,bad in enumerate(["foo.invalid\n[auth]",0,"abc;comment","secret\n[context]"]):
            args=["sip.example.org",5060,"testuser","A2"*18]
            args[k]=bad
            with self.assertRaises(ValueError):
                render(*args)

if __name__=="__main__":
    unittest.main()
