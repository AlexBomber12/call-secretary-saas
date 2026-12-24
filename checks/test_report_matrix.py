import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))
import report_matrix as m


class Reports(unittest.TestCase):
    def test_matched(self):
        rows = [m.variant(a, '{"speech":[]}') for a in "BCDE"]
        self.assertEqual(len({r["input"] for r in rows}), 1)
        self.assertEqual(len({r["instructions"] for r in rows}), 1)
        self.assertEqual([r["reasoning"]["effort"] for r in rows], ["none", "low", "low", "low"])
        self.assertEqual([r["model"] for r in rows], [m.LUNA]*2 + [m.ASTRA]*2)
        self.assertTrue(rows[3]["text"]["format"]["strict"])
        self.assertEqual(rows[2], {k:v for k,v in rows[3].items() if k != "text"})
        with self.assertRaises(ValueError):
            m.variant("A", "{}")

    def test_no_retry(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            body = m.variant("D", "{}")
            calls = []
            def fail(*args):
                calls.append(1)
                raise TimeoutError()
            self.assertEqual(m.once(root, "D0", body, fail), m.hold(body))
            with self.assertRaises(FileExistsError):
                m.once(root, "D0", body, fail)
            self.assertEqual(len(calls), 1)

    def test_render(self):
        v = {"output":[{"type":"message","content":[{"type":"output_text",
            "text":'{"summary":"result","unresolved":null,"next_action":"reply"}'}]}]}
        self.assertEqual(m.render(v, "E"), "result\nreply")
        v["output"][0]["content"][0]["text"] = '{"summary":"result"}'
        with self.assertRaises(ValueError):
            m.render(v, "E")

    def test_price(self):
        answer = dict(model=m.ASTRA, usage=dict(input_tokens=1000, output_tokens=200,
            input_tokens_details=dict(cached_tokens=100, cache_write_tokens=0)))
        self.assertEqual(m.cost(answer), 15240000)


if __name__ == "__main__":
    unittest.main()
