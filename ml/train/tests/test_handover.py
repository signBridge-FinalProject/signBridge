"""Tests for ml/train/handover.py and the predict change in train_baseline.py (SB-83).

Fabricated data only; mediapipe is not needed.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import handover as ho  # noqa: E402
import train_baseline as tb  # noqa: E402
from test_train_baseline import CLASSES, write_npz  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
ID_TOKEN = re.compile(r"signer\d|sample\d")


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    """A fabricated dataset with a model whose feature count matches the real model."""
    root = tmp_path_factory.mktemp("ho")
    seed = 0
    for cid in CLASSES:
        for i in range(6):
            seed += 1
            write_npz(root / "train", f"signer9{i}_sample{cid}{i}", cid, "train", seed)
        for i in range(3):
            seed += 1
            write_npz(root / "val", f"signer8{i}_sample{cid}{i}", cid, "val", seed)
    assert tb.main(["train", "--train-dir", str(root / "train"), "--val-dir", str(root / "val"),
                    "--out", str(root / "sb64")]) == 0
    source = json.loads((root / "sb64" / "model.json").read_text())
    # unknown extra keys that must never reach the runtime model
    source["debug_ids"] = source["train_sample_ids"][:3]
    source["host"] = "secret-host-name"
    source["input_paths"] = ["C:\\Users\\someone\\data", "/Users/someone/data"]
    (root / "sb64" / "model.json").write_text(json.dumps(source))
    return root


def export(root, out_name="handover", version="test-v1"):
    out = root / out_name
    assert ho.main(["export-model", "--model", str(root / "sb64" / "model.json"),
                    "--version", version, "--out", str(out)]) == 0
    return out / f"runtime-model-{version}.json"


def test_runtime_model_has_no_ids_paths_or_unknown_keys(trained):
    path = export(trained)
    text = path.read_text()
    source = json.loads((trained / "sb64" / "model.json").read_text())
    assert not ID_TOKEN.search(text)
    assert not any(i in text for i in source["train_sample_ids"])
    for word in ("secret-host-name", "Users", "debug_ids", "input_paths", "platform", "created_at"):
        assert word not in text
    runtime = json.loads(text)
    assert runtime["schema"] == ho.RUNTIME_SCHEMA and runtime["classes"] == list(CLASSES)
    assert runtime["labels"] == ["DOKTOR", "HASTANE", "YARDIM"]
    assert runtime["training_clips"] == len(source["train_sample_ids"])
    assert set(runtime["trained_with"]) <= {"python", "numpy", "scikit-learn"}


def test_exact_round_trip_checksum_and_determinism(trained):
    a = export(trained, "a")
    b = export(trained, "b")
    source = json.loads((trained / "sb64" / "model.json").read_text())
    runtime = json.loads(a.read_text())
    for key in ("scaler_mean", "scaler_scale", "coef", "intercept", "classes"):
        assert runtime[key] == source[key]
    assert a.read_bytes() == b.read_bytes()
    digest, name = Path(str(a) + ".sha256").read_text().split()
    assert digest == hashlib.sha256(a.read_bytes()).hexdigest() and name == a.name
    assert runtime["source_model_sha256"] == hashlib.sha256((trained / "sb64" / "model.json").read_bytes()).hexdigest()


@pytest.mark.parametrize("breakage", ["shape", "nan", "zero_scale", "class_order", "extra_class"])
def test_invalid_models_are_rejected(trained, tmp_path, breakage):
    source = json.loads((trained / "sb64" / "model.json").read_text())
    if breakage == "shape":
        source["coef"] = [row[:-1] for row in source["coef"]]
    elif breakage == "nan":
        source["intercept"][1] = float("nan")
    elif breakage == "zero_scale":
        source["scaler_scale"][5] = 0.0
    elif breakage == "class_order":
        source["classes"] = [83, 52, 211]
    else:
        source["classes"] = [52, 83, 211, 7]
    with pytest.raises(ValueError):
        ho.validate_params(source)
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(source))
    assert ho.main(["export-model", "--model", str(bad), "--version", "x", "--out", str(tmp_path / "o")]) == 1
    assert not (tmp_path / "o").exists()


def test_source_and_runtime_predictions_identical(trained):
    runtime = json.loads(export(trained).read_text())
    source = json.loads((trained / "sb64" / "model.json").read_text())
    val = tb.load_split(trained / "val", tb.VAL_SPLITS, CLASSES)
    X = np.stack([tb.clip_features(c["keypoints"], c["mask"]) for c in val])
    assert np.array_equal(tb.predict_proba(source, X), tb.predict_proba(runtime, X))


def test_predict_without_ids_and_unchanged_with_ids(trained, capsys):
    runtime = export(trained)
    full = trained / "sb64" / "model.json"
    train_clip = str(trained / "train" / "signer90_sample520_color.npz")
    val_clip = str(trained / "val" / "signer80_sample520_color.npz")

    assert tb.main(["predict", "--model", str(runtime), "--npz", train_clip]) == 0
    assert "excluded from training: unknown (runtime model has no training IDs)" in capsys.readouterr().out
    assert tb.main(["predict", "--model", str(full), "--npz", train_clip]) == 3
    assert "excluded from training: no" in capsys.readouterr().out
    assert tb.main(["predict", "--model", str(full), "--npz", val_clip]) == 0
    assert "excluded from training: yes" in capsys.readouterr().out


def test_vectors_reproduce_their_scores_and_hold_no_ids(trained):
    runtime_path = export(trained)
    out = trained / "handover"
    assert ho.main(["export-vectors", "--model", str(runtime_path), "--val-dir", str(trained / "val"),
                    "--out", str(out), "--per-class", "2"]) == 0
    path = out / "parity-vectors-test-v1.json"
    text = path.read_text()
    assert not ID_TOKEN.search(text) and "_color" not in text
    doc = json.loads(text)
    runtime = json.loads(runtime_path.read_text())
    assert ho.check_vectors(doc, runtime)
    assert doc["runtime_model_sha256"] == hashlib.sha256(runtime_path.read_bytes()).hexdigest()
    assert [c["case"] for c in doc["cases"]] == [f"case_{i:02d}" for i in range(1, 10)]
    assert [c["source"] for c in doc["cases"]].count("validation-derived") == 6
    assert all(len(c["features"]) == 1568 and len(c["scores"]) == 3 for c in doc["cases"])
    assert Path(str(path) + ".sha256").read_text().split()[0] == hashlib.sha256(path.read_bytes()).hexdigest()

    # a changed score is detected
    doc["cases"][0]["scores"][0] += 1e-12
    assert not ho.check_vectors(doc, runtime)

    # vectors need the runtime model, not the source model
    assert ho.main(["export-vectors", "--model", str(trained / "sb64" / "model.json"),
                    "--val-dir", str(trained / "val"), "--out", str(out)]) == 2


def test_verify_baseline_prints_aggregates_only(trained, capsys):
    sb64 = trained / "sb64"
    rc = ho.main(["verify-baseline", "--model", str(sb64 / "model.json"), "--val-dir", str(trained / "val"),
                  "--predictions", str(sb64 / "predictions.csv"), "--source-model", str(sb64 / "model.json")])
    text = capsys.readouterr().out
    assert rc == 0
    assert "correct: 9/9" in text and "same predicted class 9/9" in text and "within rounding" in text
    assert "distinct training signers 6, distinct validation signers 3, shared signers 0, shared sample IDs 0" in text
    assert "train/validation separation: no shared signers, no shared sample IDs" in text
    assert not ID_TOKEN.search(text)


@pytest.mark.parametrize("extra_ids, shared", [
    (["signer81_sample99999"], "1 shared signers, 0 shared sample IDs"),        # signer overlap only
    (["signer80_sample520", "signer82_sample77777"], "2 shared signers, 1 shared sample IDs"),  # + a sample
])
def test_verify_baseline_fails_on_overlap(trained, tmp_path, capsys, extra_ids, shared):
    source = json.loads((trained / "sb64" / "model.json").read_text())
    source["train_sample_ids"] = sorted(source["train_sample_ids"] + extra_ids)
    overlapping = tmp_path / "overlap.json"
    overlapping.write_text(json.dumps(source))
    rc = ho.main(["verify-baseline", "--model", str(trained / "sb64" / "model.json"),
                  "--val-dir", str(trained / "val"), "--source-model", str(overlapping)])
    text = capsys.readouterr().out
    assert rc == 1
    assert f"FAILED: training and validation overlap ({shared})" in text


def test_signer_counts_with_overlap():
    s = ho.signer_counts(["signer1_sample1", "signer1_sample2", "signer2_sample3", "odd"],
                         ["signer2_sample4", "signer3_sample5", "signer1_sample2"])
    assert s == {"train_samples": 4, "val_samples": 3, "train_signers": 2, "val_signers": 3,
                 "shared_signers": 2, "shared_sample_ids": 1, "unparsed_ids": 1}


def test_repo_guard_refuses_unignored_path(trained):
    target = REPO / "ml" / "train" / "sb83_guard_probe"
    assert not target.exists()
    rc = ho.main(["export-model", "--model", str(trained / "sb64" / "model.json"),
                  "--version", "x", "--out", str(target)])
    assert rc == 2 and not target.exists()
    assert not tb.inside_repo_unignored(REPO / "handover_out" / "probe")  # gitignored by SB-83
