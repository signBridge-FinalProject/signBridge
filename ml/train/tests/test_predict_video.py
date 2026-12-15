"""Tests for ml/train/predict_video.py (SB-83). The extractor is mocked: no mediapipe."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import predict_video as pv  # noqa: E402
import train_baseline as tb  # noqa: E402
from test_train_baseline import CLASSES, fake_clip, write_npz  # noqa: E402

VERSIONS = {"python": "3.11", "mediapipe": "mock", "opencv": "mock", "numpy": np.__version__}


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    root = tmp_path_factory.mktemp("pv")
    seed = 0
    for cid in CLASSES:
        for i in range(4):
            seed += 1
            write_npz(root / "train", f"signer9{i}_sample{cid}{i}", cid, "train", seed)
        seed += 1
        write_npz(root / "val", f"signer80_sample{cid}", cid, "val", seed)
    assert tb.main(["train", "--train-dir", str(root / "train"), "--val-dir", str(root / "val"),
                    "--out", str(root / "m")]) == 0
    return root / "m" / "model.json"


def fake_process_video(video_path, out_dir, sample_id, class_id, split, versions):
    """Mock of extract_landmarks.process_video: 'bad*' fails, 'empty*' detects nothing."""
    name = Path(video_path).name
    if name.startswith("bad"):
        return {"video": name, "status": "failed", "error": "could not open video"}
    kp, mask = fake_clip(211, 7, frames=30)
    if name.startswith("empty"):
        kp[:] = 0
        mask[:] = 0
    pv.el.write_npz(Path(out_dir) / f"{Path(video_path).stem}.npz", kp, mask, {"video": name})
    return {"video": name, "status": "ok", "frames": len(kp)}


@pytest.fixture
def mocked(monkeypatch):
    monkeypatch.setattr(pv.el, "library_versions", lambda: dict(VERSIONS))
    monkeypatch.setattr(pv.el, "process_video", fake_process_video)


def test_failed_video_does_not_stop_batch(model, tmp_path, mocked, capsys):
    out = tmp_path / "out"
    rc = pv.main(["--videos", "a.mp4", "bad.mp4", "c.mp4", "--model", str(model),
                  "--out", str(out), "--results-json"])
    text = capsys.readouterr().out
    assert rc == 1
    assert "[2/3] bad.mp4: failed" in text and "[3/3] c.mp4: ok" in text and "2 ok, 1 failed" in text
    assert "scores: DOKTOR=" in text and "confidence" not in text.split("note:")[0]
    doc = json.loads((out / "results.json").read_text())
    assert [v["status"] for v in doc["videos"]] == ["ok", "failed", "ok"]
    assert doc["videos"][0]["predicted_label"] in ("DOKTOR", "HASTANE", "YARDIM")
    assert abs(sum(doc["videos"][0]["scores"]) - 1) < 1e-9


def test_all_ok_exit_zero_and_anonymised_names(model, tmp_path, mocked, capsys):
    rc = pv.main(["--videos", "signer1_sample2_color.mp4", "--model", str(model),
                  "--out", str(tmp_path / "o"), "--anonymise", "--results-json"])
    text = capsys.readouterr().out
    assert rc == 0 and "video_01: ok" in text and "signer1" not in text
    assert "signer1" not in (tmp_path / "o" / "results.json").read_text()


def test_warns_when_nothing_detected(model, tmp_path, mocked, capsys):
    assert pv.main(["--videos", "empty.mp4", "--model", str(model), "--out", str(tmp_path / "o")]) == 0
    text = capsys.readouterr().out
    assert "WARNING: pose was never detected" in text and "WARNING: no hand was detected" in text


def test_missing_mediapipe_is_reported(model, tmp_path, monkeypatch, capsys):
    def boom():
        raise ModuleNotFoundError("No module named 'mediapipe'")
    monkeypatch.setattr(pv.el, "library_versions", boom)
    assert pv.main(["--videos", "a.mp4", "--model", str(model), "--out", str(tmp_path / "o")]) == 2
    assert "cannot load mediapipe" in capsys.readouterr().err
