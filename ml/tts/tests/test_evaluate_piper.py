import contextlib
import io
import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import evaluate_piper as evaluation


class FakeVoice:
    @classmethod
    def load(cls, model_path, config_path):
        return cls()

    def synthesize_wav(self, text, wav):
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(22050)
        wav.writeframes(b"\x00\x00" * 22050)


class EvaluationTests(unittest.TestCase):
    def test_phrase_coverage(self):
        self.assertEqual([text for kind, text in evaluation.PHRASES if kind == "word"],
                         ["HASTANE", "DOKTOR", "YARDIM"])
        self.assertEqual(sum(kind == "sentence" for kind, _ in evaluation.PHRASES), 3)

    def test_hash(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "test"
            path.write_bytes(b"abc")
            self.assertEqual(evaluation.sha256(path),
                             "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_evaluation_outputs(self):
        with tempfile.TemporaryDirectory() as root:
            model = Path(root) / "voice.onnx"
            model.write_bytes(b"model")
            Path(str(model) + ".json").write_text("{}", encoding="utf-8")
            out = Path(root) / "run"
            with patch.dict(sys.modules, {"piper_tts": SimpleNamespace(PiperVoice=FakeVoice)}), \
                 patch.object(sys, "argv", ["evaluate_piper", "--model", str(model), "--out", str(out)]), \
                 contextlib.redirect_stdout(io.StringIO()):
                evaluation.main()
            report = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
            self.assertEqual(len(report["samples"]), 6)
            self.assertTrue(all(row["audio_seconds"] == 1 for row in report["samples"]))
            self.assertEqual(len(list(out.glob("*.wav"))), 6)
            self.assertEqual(len((out / "listener-review.csv").read_text(encoding="utf-8-sig").splitlines()), 13)

    def test_existing_output_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            model = Path(root) / "voice.onnx"
            model.write_bytes(b"model")
            Path(str(model) + ".json").write_text("{}", encoding="utf-8")
            with patch.object(sys, "argv", ["evaluate_piper", "--model", str(model), "--out", root]), \
                 contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                evaluation.main()


if __name__ == "__main__":
    unittest.main()
