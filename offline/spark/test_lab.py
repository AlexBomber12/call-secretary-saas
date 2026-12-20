import io
import json
import tempfile
import unittest
import wave
from pathlib import Path

import asr
import lab


class VoiceTests(unittest.TestCase):
    def test_report(self):
        for phrase in (
            "I can wait five minutes. My van is blue.",
            "I can wait 5 minutes, my van is blue.",
        ):
            asr.check(phrase)
        for phrase in (
            "I cannot wait 5 minutes. My van is blue.",
            "blue",
            "I can wait fifteen minutes. My van is blue.",
            "I can wait five minutes. My van is red.",
        ):
            with self.assertRaises(ValueError):
                asr.check(phrase)

    def test_no_truncated_smoke(self):
        import run

        good = b"en 12480\nit 45344\nru 44000\nde 64000\nfr 35244\nes 45000\n"
        run.check_smoke(good)
        for bad in (
            b"",
            good[:-10],
            good + good,
            good.replace(b"en", b"it"),
            good.replace(b"12480", b"44"),
        ):
            with self.assertRaises(ValueError):
                run.check_smoke(bad)

    def test_warm_sample_excludes_first_and_measures_each_duration(self):
        metrics = asr.metrics([(9000, 1), (20, 2), (50, 1), (40, 4), (30, 1), (10, 1)])
        self.assertEqual(metrics["first_ms"], 9000)
        self.assertEqual(metrics["warm_median_ms"], 30)
        self.assertEqual(metrics["warm_max_ms"], 50)
        self.assertEqual(metrics["warm_median_rtf"], 0.01)
        for bad in ([(2, 1)] * 5, [(2, 0)] * 6, [(-1, 1)] * 6):
            with self.assertRaises(ValueError):
                asr.metrics(bad)

    def test_asr_consumes_lazy_segments(self):
        from unittest.mock import Mock

        model = Mock()
        model.transcribe.return_value = (
            iter([Mock(text="I can wait five minutes."), Mock(text="My van is blue.")]),
            None,
        )
        self.assertTrue(asr.recognize(model, None))
        model.transcribe.return_value = (iter([Mock(text="Blue.")]), None)
        self.assertFalse(asr.recognize(model, None))

    def test_loader_diagnostics_do_not_echo_arbitrary_data(self):
        exc = ImportError(
            "/sensitive/place/libcublas.so.13: cannot open shared object file: secret"
        )
        self.assertEqual(asr.loader_hint(exc), "libcublas.so.13")
        self.assertEqual(
            asr.loader_hint(ModuleNotFoundError("untrusted", name="av")), "av"
        )
        self.assertEqual(asr.loader_hint(ImportError("private message")), "unknown")

    def test_native_runtime_import_order(self):
        from unittest.mock import patch

        with patch("asr.import_module") as loader:
            model = asr.backend()
            self.assertIs(model, loader.return_value.WhisperModel)
            self.assertEqual(
                [c.args[0] for c in loader.call_args_list],
                ["torch", "ctranslate2", "faster_whisper"],
            )

    def test_inventory(self):
        self.assertEqual(set(lab.VOICES), {"it", "en", "ru", "es", "fr", "de"})

    def test_requests(self):
        self.assertEqual(
            lab.request(b'{"lang":"en","text":"Five minutes."}'),
            ("en", "Five minutes."),
        )
        for change in (
            {"lang": "../en"},
            {"model": "x"},
            {"text": ""},
            {"text": "x" * 241},
            {"text": "[[phonemes]]"},
            {"text": "two\nlines"},
            {"text": "https://example.org"},
            {"text": "123456789"},
            {"text": 3},
            {"lang": []},
            {"text": "  "},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                lab.request(
                    json.dumps(
                        dict({"lang": "it", "text": "Buongiorno"}, **change)
                    ).encode()
                )

    def test_bad_cache(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaises(FileNotFoundError):
                lab.verify(root, "it")
            (root / "it.onnx").write_bytes(b"bad")
            with self.assertRaises(ValueError):
                lab.verify(root, "it")

    def test_pcm(self):
        import math
        import struct

        samples = b"".join(
            struct.pack("<h", int(9000 * math.sin(2 * math.pi * 400 * i / 22050)))
            for i in range(22050)
        )
        wav = lab.telephone(samples, 22050)
        self.assertEqual(len(asr.decode(wav)), 16000)
        with self.assertRaises(ValueError):
            asr.decode(wav[:-1])
        with wave.open(io.BytesIO(wav)) as w:
            self.assertEqual(w.getparams()[:4], (1, 2, 8000, 8000))
        for bad in (b"", bytes(32000), samples * 17):
            with self.assertRaises(ValueError):
                lab.telephone(bad, 22050)


if __name__ == "__main__":
    unittest.main()
