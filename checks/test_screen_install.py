import io
import tempfile
import unittest
import wave
from pathlib import Path

import screen_prepare as p


class Prepare(unittest.TestCase):
    def test_fixed(self):
        def fake(name, data):
            self.assertEqual(name, b"seeded")
            self.assertLess(len(data), 2048)
            b = io.BytesIO()
            with wave.open(b, "wb") as w:
                w.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                w.writeframes(b"ab" * 8000)
            return b.getvalue()

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p.prepare(root, fake)
            self.assertEqual(len(list(root.glob("*.wav"))), 20)
            with self.assertRaises(FileExistsError):
                p.prepare(root, fake)

    def test_bad_audio(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(wave.Error):
            p.prepare(Path(d), lambda *args: b"not audio")


if __name__ == "__main__":
    unittest.main()
