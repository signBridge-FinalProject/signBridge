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


CLASS_BY_FOLDER = {"p1": 52, "p2": 83, "p3": 211}  # different data for same-named inputs


def fake_process_video(video_path, out_dir, sample_id, class_id, split, versions):
    """Mock of extract_landmarks.process_video.

    'bad*' fails with an error that contains its path, 'empty*' detects nothing.
    Other clips follow the class of their parent folder (p1/p2/p3), so two inputs
    with the same file name in different folders give different landmarks.
    """
    name = Path(video_path).name
    if name.startswith("bad"):
        return {"video": name, "status": "failed", "error": f"could not open video {video_path}"}
    cls = CLASS_BY_FOLDER.get(Path(video_path).parent.name, 211)
    kp, mask = fake_clip(cls, 7 + cls, frames=30)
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


def rescore(model, npz):
    return [float(s) for s in tb.predict_proba(json.loads(Path(model).read_text()),
                                                tb.clip_features(*tb.load_clip(npz)[:2])[None, :])[0]]


def test_same_stem_in_two_folders_keeps_both_outputs(model, tmp_path, mocked):
    """Regression (PR #73 review): p1/1.mp4 and p2/1.mp4 must not share one .npz."""
    out = tmp_path / "out"
    rc = pv.main(["--videos", str(tmp_path / "p1" / "1.mp4"), str(tmp_path / "p2" / "1.mp4"),
                  "--model", str(model), "--out", str(out), "--results-json"])
    assert rc == 0
    assert len(list(out.rglob("*.npz"))) == 2
    doc = json.loads((out / "results.json").read_text())
    assert [v["predicted_class"] for v in doc["videos"]] == [52, 83]
    for v in doc["videos"]:
        assert v["scores"] == rescore(model, out / v["npz"])


def test_stems_that_differ_only_in_case(model, tmp_path, mocked):
    out = tmp_path / "out"
    rc = pv.main(["--videos", str(tmp_path / "p1" / "A.mp4"), str(tmp_path / "p2" / "a.mp4"),
                  "--model", str(model), "--out", str(out), "--results-json"])
    assert rc == 0
    assert len(list(out.rglob("*.npz"))) == 2
    doc = json.loads((out / "results.json").read_text())
    assert [v["npz"] for v in doc["videos"]] == ["video_01/A.npz", "video_02/a.npz"]
    assert [v["predicted_class"] for v in doc["videos"]] == [52, 83]
    for v in doc["videos"]:
        assert v["scores"] == rescore(model, out / v["npz"])


def test_failed_video_between_same_names_keeps_mapping(model, tmp_path, mocked, capsys):
    out = tmp_path / "out"
    inputs = [str(tmp_path / "p1" / "1.mp4"), str(tmp_path / "x" / "bad.mp4"), str(tmp_path / "p2" / "1.mp4")]
    rc = pv.main(["--videos", *inputs, "--model", str(model), "--out", str(out), "--results-json"])
    assert rc == 1
    assert "(output folder video_02)" in capsys.readouterr().out
    v = json.loads((out / "results.json").read_text())["videos"]
    assert [e["index"] for e in v] == [1, 2, 3]
    assert [e["output_dir"] for e in v] == ["video_01", "video_02", "video_03"]
    assert [e["input"] for e in v] == inputs
    assert [e["status"] for e in v] == ["ok", "failed", "ok"]
    assert "npz" not in v[1]
    assert [v[0]["npz"], v[2]["npz"]] == ["video_01/1.npz", "video_03/1.npz"]
    assert [v[0]["predicted_class"], v[2]["predicted_class"]] == [52, 83]
    for e in (v[0], v[2]):
        assert e["scores"] == rescore(model, out / e["npz"])


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_second_run_with_same_out_changes_nothing(model, tmp_path, mocked, capsys):
    out = tmp_path / "out"
    args = ["--videos", str(tmp_path / "p1" / "1.mp4"), "--model", str(model), "--out", str(out), "--results-json"]
    assert pv.main(args) == 0
    before = snapshot(out)
    capsys.readouterr()
    assert pv.main(args[:2] + [str(tmp_path / "p2" / "1.mp4")] + args[2:]) == 2
    assert "earlier run" in capsys.readouterr().err
    assert snapshot(out) == before

    other = tmp_path / "other"  # unrelated files in --out are fine
    other.mkdir()
    (other / "notes.txt").write_text("kept")
    assert pv.main(args[:5] + [str(other)]) == 0
    assert (other / "notes.txt").read_text() == "kept"
    assert (other / "video_01" / "1.npz").is_file()


def test_anonymise_hides_names_and_paths(model, tmp_path, mocked, capsys):
    out = tmp_path / "out"
    inputs = [tmp_path / "p1" / "secretname.mp4", tmp_path / "bx" / "badsecret.mp4", tmp_path / "p2" / "secretname.mp4"]
    rc = pv.main(["--videos", *map(str, inputs), "--model", str(model), "--out", str(out),
                  "--anonymise", "--results-json"])
    captured = capsys.readouterr()
    text = captured.out + captured.err + (out / "results.json").read_text()
    assert rc == 1
    for token in ("secretname", "badsecret", str(inputs[0].parent), str(inputs[1].parent)):
        assert token not in text
    v = json.loads((out / "results.json").read_text())["videos"]
    assert [e["video"] for e in v] == ["video_01", "video_02", "video_03"]
    assert all("input" not in e and "npz" not in e for e in v)
    assert "hidden by --anonymise" in v[1]["error"]
    assert [v[0]["predicted_class"], v[2]["predicted_class"]] == [52, 83]
    assert len(list(out.rglob("*.npz"))) == 2  # files on disk keep their stem: --out stays private


def test_missing_mediapipe_is_reported(model, tmp_path, monkeypatch, capsys):
    def boom():
        raise ModuleNotFoundError("No module named 'mediapipe'")
    monkeypatch.setattr(pv.el, "library_versions", boom)
    assert pv.main(["--videos", "a.mp4", "--model", str(model), "--out", str(tmp_path / "o")]) == 2
    assert "cannot load mediapipe" in capsys.readouterr().err
