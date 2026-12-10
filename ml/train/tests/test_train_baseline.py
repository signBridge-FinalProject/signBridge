"""Tests for ml/train/train_baseline.py (SB-64). Fabricated data only."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import train_baseline as tb  # noqa: E402

CLASSES = (52, 83, 211)


def fake_clip(class_id, seed, frames=40, drop_right=()):
    """Fabricated clip: the right wrist path depends on the class."""
    rng = np.random.default_rng(seed)
    kp = np.zeros((frames, tb.VECTOR_SIZE), dtype=np.float32)
    mask = np.ones((frames, 4), dtype=np.uint8)
    pose = kp[:, tb.POSE_SLICE].reshape(frames, 33, 4)
    pose[:, :, :2] = 0.5 + rng.normal(0, 0.005, (frames, 33, 2))
    pose[:, tb.L_SHOULDER, :2] = (0.6, 0.4)
    pose[:, tb.R_SHOULDER, :2] = (0.4, 0.4)
    t = np.linspace(0, 1, frames)
    path = {52: (0.4 + 0.2 * t, 0.3 + 0 * t), 83: (0.5 + 0 * t, 0.6 - 0.3 * t),
            211: (0.5 + 0.1 * np.sin(6 * t), 0.5 + 0.1 * np.cos(6 * t))}.get(class_id, (0.5 + 0 * t, 0.5 + 0 * t))
    for sl in (tb.LEFT_HAND_SLICE, tb.RIGHT_HAND_SLICE):
        hand = kp[:, sl].reshape(frames, 21, 3)
        hand[:, :, 0] = path[0][:, None] + rng.normal(0, 0.01, (frames, 21))
        hand[:, :, 1] = path[1][:, None] + rng.normal(0, 0.01, (frames, 21))
        kp[:, sl] = hand.reshape(frames, 63)
    kp[:, tb.POSE_SLICE] = pose.reshape(frames, 132)
    for f in drop_right:
        kp[f, tb.RIGHT_HAND_SLICE] = 0
        mask[f, 3] = 0
    return kp, mask


def write_npz(folder, sid, class_id, split, seed, reported=None, **kw):
    kp, mask = fake_clip(class_id, seed, **kw)
    meta = {"sample_id": sid, "class_id": class_id, "split": split,
            "frame_count": len(kp), "frame_count_reported": reported or len(kp)}
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(folder / f"{sid}_color.npz", keypoints=kp, mask=mask, meta=np.array(json.dumps(meta)))


@pytest.fixture
def dataset(tmp_path):
    seed = 0
    for cid in CLASSES:
        for i in range(8):
            seed += 1
            write_npz(tmp_path / "train", f"signer9{i}_sample{cid}{i}", cid, "train", seed,
                      reported=99 if (cid == 52 and i == 0) else None)
        for i in range(3):
            seed += 1
            write_npz(tmp_path / "val", f"signer80_sample{cid}{i}", cid, "val", seed)
    write_npz(tmp_path / "train", "signer91_sample999", 7, "train", 999)  # outside pilot classes
    return tmp_path


def test_fill_gaps_rule():
    v = np.arange(10, dtype=np.float64)[:, None].repeat(2, axis=1)
    present = np.ones(10, dtype=bool)
    present[[0, 3, 4]] = False      # edge gap + short interior gap
    present[6:] = True
    v[~present] = 0
    filled, pres = tb.fill_gaps(v, present)
    assert pres.tolist() == [0, 1, 1, 1, 1, 1, 1, 1, 1, 1]
    assert filled[0, 0] == 0 and filled[3, 0] == pytest.approx(3) and filled[4, 0] == pytest.approx(4)

    long_gap = np.ones(10, dtype=bool)
    long_gap[2:8] = False           # 6 frames > 5: stays zero
    filled, pres = tb.fill_gaps(np.ones((10, 1)), long_gap)
    assert pres[2:8].sum() == 0 and filled[2:8].sum() == 0


def test_clip_features_fixed_length_and_missing_hand():
    kp, mask = fake_clip(83, 1, frames=23, drop_right=range(23))
    feats = tb.clip_features(kp, mask)
    assert feats.shape == (tb.TIME_STEPS * tb.FRAME_FEATURES,)
    frames = feats.reshape(tb.TIME_STEPS, tb.FRAME_FEATURES)
    assert np.all(frames[:, -1] == 0)            # right hand presence
    assert np.all(frames[:, 12 + 42:12 + 84] == 0)  # right hand zero-filled
    assert np.isfinite(feats).all()


def test_resample_endpoints():
    frames = np.arange(5, dtype=np.float64)[:, None]
    r = tb.resample(frames, 9)
    assert r[0, 0] == 0 and r[-1, 0] == 4 and r[4, 0] == pytest.approx(2)


def test_load_clip_rejects_bad_shape(tmp_path):
    np.savez_compressed(tmp_path / "x.npz", keypoints=np.zeros((3, 10), np.float32),
                        mask=np.zeros((3, 4), np.uint8), meta=np.array("{}"))
    with pytest.raises(ValueError):
        tb.load_clip(tmp_path / "x.npz")


def test_test_split_is_refused(tmp_path):
    write_npz(tmp_path / "v", "signer1_sample1", 52, "test", 1)
    with pytest.raises(SystemExit, match="test"):
        tb.load_split(tmp_path / "v", tb.VAL_SPLITS, CLASSES)


def test_train_and_predict_end_to_end(dataset, tmp_path, capsys):
    out = tmp_path / "out"
    assert tb.main(["train", "--train-dir", str(dataset / "train"), "--val-dir", str(dataset / "val"),
                    "--out", str(out)]) == 0
    metrics = json.loads((out / "metrics.json").read_text())
    assert metrics["train_samples"] == {"52": 8, "83": 8, "211": 8}   # class 7 ignored
    assert metrics["val_samples"] == {"52": 3, "83": 3, "211": 3}
    assert metrics["frame_mismatch_in_training_selection"] == 1
    v = metrics["validation"]
    assert v["total"] == 9 and len(v["confusion_matrix"]) == 3
    assert sum(r["correct"] + r["incorrect"] for r in v["per_class"]) == 9
    assert v["accuracy"] == 1.0          # trivially separable fabricated paths
    with open(out / "confusion.csv") as f:
        assert len(list(csv.reader(f))) == 4

    model = out / "model.json"
    rc = tb.main(["predict", "--model", str(model), "--npz", str(dataset / "val" / "signer80_sample2110_color.npz")])
    text = capsys.readouterr().out
    assert rc == 0 and "excluded from training: yes" in text and "predicted class: 211" in text
    rc = tb.main(["predict", "--model", str(model), "--npz", str(dataset / "train" / "signer91_sample521_color.npz")])
    assert rc == 3


def test_manifest_and_drop_policy(dataset, tmp_path):
    manifest = tmp_path / "manifest.csv"
    with open(manifest, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["split", "sample_id", "class_id", "signer", "included", "selection_rank", "quality_score", "reason"])
        for cid in CLASSES:
            for i in range(8):
                w.writerow(["train", f"signer9{i}_sample{cid}{i}", cid, i, "yes" if i < 4 else "no", "", "", ""])
    out = tmp_path / "out2"
    tb.main(["train", "--train-dir", str(dataset / "train"), "--val-dir", str(dataset / "val"),
             "--out", str(out), "--train-manifest", str(manifest), "--frame-mismatch", "drop"])
    metrics = json.loads((out / "metrics.json").read_text())
    assert metrics["train_manifest"] == {"selected_ids_in_manifest": 12, "matched": 12}
    assert metrics["train_samples"] == {"52": 3, "83": 4, "211": 4}


def test_train_val_overlap_rejected(dataset, tmp_path):
    write_npz(dataset / "val", "signer90_sample520", 52, "val", 5)
    with pytest.raises(SystemExit, match="both"):
        tb.main(["train", "--train-dir", str(dataset / "train"), "--val-dir", str(dataset / "val"),
                 "--out", str(tmp_path / "o")])


def test_metrics_command_has_no_private_paths(dataset, tmp_path):
    out = tmp_path / "out3"
    assert tb.main(["train", "--train-dir", str(dataset / "train"), f"--val-dir={dataset / 'val'}",
                    "--out", str(out)]) == 0
    text = (out / "metrics.json").read_text(encoding="utf-8")
    command = json.loads(text)["command"]
    assert str(tmp_path) not in text and str(tmp_path).replace("\\", "\\\\") not in text
    assert "--train-dir <path>" in command and "--val-dir=<path>" in command and "--out <path>" in command
