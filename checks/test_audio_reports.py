import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "offline"))
import audio_reports as ar


class TestReports(unittest.TestCase):
    def test_audio_only(self):
        body = ar.request({"question": "when", "speech": ["SECRET"],
                           "report_language": "ru", "outcome": "complete",
                           "started_utc": "test"}, b"wav", "policy")
        self.assertNotIn("SECRET", str(body))
        self.assertEqual(body["instructions"], "policy")
        self.assertFalse(body["store"])
        self.assertEqual(body["input"][0]["content"][0]["type"], "input_audio")
        self.assertIn("when", str(body))

    def test_ambiguous_never_repeated(self):
        with TemporaryDirectory() as folder:
            p = Path(folder)
            calls = []
            def fail(body):
                calls.append(body)
                raise TimeoutError()
            self.assertEqual(ar.once(p, "x", {}, fail), ar.HOLD)
            with self.assertRaises(FileExistsError):
                ar.once(p, "x", {}, fail)
            self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
