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
    assert "train/validation separation verified: no shared signers, no shared sample IDs" in text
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


# ----------------------------------------------------------------------------- incomplete evidence (PR #73)
def all_ids(root):
    source = json.loads((root / "sb64" / "model.json").read_text())
    val = [p.stem[:-len("_color")] for p in (root / "val").glob("*.npz")]
    return source["train_sample_ids"] + val


def verify(root, capsys, val_dir=None, predictions=None, source_model=None):
    """Run verify-baseline; return (exit code, stdout + stderr). Asserts that no sample ID is printed."""
    sb64 = root / "sb64"
    args = ["verify-baseline", "--model", str(sb64 / "model.json"), "--val-dir", str(val_dir or root / "val")]
    if predictions is not False:
        args += ["--predictions", str(predictions or sb64 / "predictions.csv")]
    if source_model is not False:
        args += ["--source-model", str(source_model or sb64 / "model.json")]
    rc = ho.main(args)
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert not ID_TOKEN.search(text)
    assert not any(i in text for i in all_ids(root))
    return rc, text


def val_copy(root, tmp_path, drop=()):
    import shutil
    dst = tmp_path / "val"
    shutil.copytree(root / "val", dst)
    for sid in drop:
        (dst / f"{sid}_color.npz").unlink()
    return dst


def csv_copy(root, tmp_path, drop=(), duplicate=None, nan_row=None):
    lines = (root / "sb64" / "predictions.csv").read_text().splitlines()
    out = [lines[0]]
    for line in lines[1:]:
        sid = line.split(",")[0]
        if sid in drop:
            continue
        if sid == nan_row:
            line = ",".join(line.split(",")[:-1] + ["nan"])
        out.append(line)
        if sid == duplicate:
            out.append(line)
    path = tmp_path / "predictions.csv"
    path.write_text("\n".join(out) + "\n")
    return path


def source_copy(root, tmp_path, train_ids):
    source = json.loads((root / "sb64" / "model.json").read_text())
    source["train_sample_ids"] = train_ids
    path = tmp_path / "source.json"
    path.write_text(json.dumps(source))
    return path


def test_full_match_exits_zero(trained, capsys):
    rc, text = verify(trained, capsys)
    assert rc == 0
    assert "ID sets equal: 9 clips, 9 CSV rows" in text
    assert "train/validation separation verified" in text


def test_missing_clip_with_intact_csv_fails(trained, tmp_path, capsys):
    rc, text = verify(trained, capsys, val_dir=val_copy(trained, tmp_path, drop=["signer80_sample520"]))
    assert rc == 1
    assert "FAILED: ID sets differ: 0 clips without a CSV row, 1 CSV rows without a local clip" in text


def test_missing_csv_row_with_all_clips_fails(trained, tmp_path, capsys):
    rc, text = verify(trained, capsys, predictions=csv_copy(trained, tmp_path, drop=["signer81_sample831"]))
    assert rc == 1
    assert "FAILED: ID sets differ: 1 clips without a CSV row, 0 CSV rows without a local clip" in text


def test_same_size_but_different_id_sets_fail(trained, tmp_path, capsys):
    rc, text = verify(trained, capsys, val_dir=val_copy(trained, tmp_path, drop=["signer80_sample520"]),
                      predictions=csv_copy(trained, tmp_path, drop=["signer81_sample831"]))
    assert rc == 1
    assert "FAILED: ID sets differ: 1 clips without a CSV row, 1 CSV rows without a local clip" in text


def test_duplicate_csv_row_fails(trained, tmp_path, capsys):
    rc, text = verify(trained, capsys, predictions=csv_copy(trained, tmp_path, duplicate="signer82_sample2112"))
    assert rc == 1
    assert "FAILED: 1 duplicate sample_id rows in predictions.csv" in text


def test_nan_probability_in_csv_fails(trained, tmp_path, capsys):
    rc, text = verify(trained, capsys, predictions=csv_copy(trained, tmp_path, nan_row="signer80_sample520"))
    assert rc == 1
    assert "FAILED: 1 non-finite probabilities" in text
    assert "within rounding" not in text


def test_empty_training_ids_are_not_verified(trained, tmp_path, capsys):
    rc, text = verify(trained, capsys, predictions=False, source_model=source_copy(trained, tmp_path, []))
    assert rc == 1
    assert "NOT VERIFIED: train/validation separation (0 training IDs" in text
    assert "no shared signers" not in text


def test_unparsed_training_id_is_not_verified(trained, tmp_path, capsys):
    source = json.loads((trained / "sb64" / "model.json").read_text())
    ids = source["train_sample_ids"] + ["clip-without-signer"]
    rc, text = verify(trained, capsys, predictions=False, source_model=source_copy(trained, tmp_path, ids))
    assert rc == 1
    assert "NOT VERIFIED: train/validation separation (" in text
    assert "1 IDs without a signer number" in text
    assert "no shared signers" not in text


def test_unparsed_validation_id_is_not_verified(trained, tmp_path, capsys):
    val = val_copy(trained, tmp_path)
    write_npz(val, "clip-without-signer", 52, "val", 4242)
    rc, text = verify(trained, capsys, val_dir=val, predictions=False)
    assert rc == 1
    assert "1 IDs without a signer number" in text
    assert "no shared signers" not in text


def test_overlap_and_unparsed_are_both_reported(trained, tmp_path, capsys):
    source = json.loads((trained / "sb64" / "model.json").read_text())
    ids = source["train_sample_ids"] + ["signer80_sample520", "clip-without-signer"]
    rc, text = verify(trained, capsys, predictions=False, source_model=source_copy(trained, tmp_path, ids))
    assert rc == 1
    assert "FAILED: training and validation overlap (1 shared signers, 1 shared sample IDs)" in text
    assert "NOT VERIFIED" in text


def test_one_failed_check_does_not_hide_others(trained, tmp_path, capsys):
    rc, text = verify(trained, capsys, val_dir=val_copy(trained, tmp_path, drop=["signer80_sample520"]),
                      source_model=source_copy(trained, tmp_path, []))
    assert rc == 1
    assert "FAILED: ID sets differ" in text
    assert "NOT VERIFIED" in text


def test_signer_ids_need_a_full_match():
    assert ho.signer_of("signer12_sample345") == 12
    for bad in ("xsigner12_sample345", "signer12_sample345_extra", "signer12", "signer_sample1"):
        assert ho.signer_of(bad) is None


# ----------------------------------------------------------------------------- shared private writer (P3)
def test_private_writer_refuses_id_like_tokens_for_both_exports(trained, tmp_path, capsys):
    source = json.loads((trained / "sb64" / "model.json").read_text())
    source["feature_config"]["normalisation"] = "see signer7_sample1"
    bad_source = tmp_path / "bad-source.json"
    bad_source.write_text(json.dumps(source))
    out_model = tmp_path / "model-out"
    assert ho.main(["export-model", "--model", str(bad_source), "--version", "v", "--out", str(out_model)]) == 1
    assert not out_model.exists() or not any(out_model.iterdir())

    runtime = json.loads(export(trained).read_text())
    runtime["model_version"] = "signer7_sample1"
    bad_runtime = tmp_path / "bad-runtime.json"
    bad_runtime.write_text(json.dumps(runtime))
    out_vec = tmp_path / "vec-out"
    assert ho.main(["export-vectors", "--model", str(bad_runtime), "--val-dir", str(trained / "val"),
                    "--out", str(out_vec)]) == 1
    assert not out_vec.exists() or not any(out_vec.iterdir())
    assert "refusing to write" in capsys.readouterr().err


def test_signer_counts_with_overlap():
    s = ho.signer_counts(["signer1_sample1", "signer1_sample2", "signer2_sample3", "odd"],
                         ["signer2_sample4", "signer3_sample5", "signer1_sample2"])
    assert s == {"train_samples": 4, "val_samples": 3, "train_signers": 2, "val_signers": 3,
                 "shared_signers": 2, "shared_sample_ids": 1, "unparsed_ids": 1}


def test_repo_guard_refuses_unignored_path(trained):
    target = REPO / "ml" / "train" / "repo_guard_probe"
    assert not target.exists()
    rc = ho.main(["export-model", "--model", str(trained / "sb64" / "model.json"),
                  "--version", "x", "--out", str(target)])
    assert rc == 2 and not target.exists()
    assert not tb.inside_repo_unignored(REPO / "handover_out" / "probe")  # gitignored by SB-83
