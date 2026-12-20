import math
import unittest

from acoustic import classify, decode, energy
from caller import ulaw


class Match(unittest.TestCase):
    def test_alignment_and_rejection(self):
        def sample(n):
            return [
                int(12000 * math.sin(i / 6) * (0.5 + 0.45 * math.sin(i / n)))
                for i in range(12000)
            ]

        a, b = sample(500), sample(260)
        templates = {"a": energy(a), "b": energy(b)}
        received = [0] * 1367 + decode(bytes(ulaw(x) for x in b)) + [0] * 960
        self.assertEqual(classify(received, templates), "b")
        self.assertIsNone(classify(a, dict(templates, duplicate=energy(a))))
        self.assertIsNone(classify([0] * 16000, templates))
        self.assertIsNone(classify(sample(850), templates))
        self.assertIsNone(classify(a[:1500], templates))


if __name__ == "__main__":
    unittest.main()
