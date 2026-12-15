"""Three-class AUTSL sign recognition baseline (Jira SB-64).

Trains a small, fixed classifier on SB-62 landmark files (SB-50 ``.npz``
format) and evaluates it on the original signer-separated validation split.
A second command predicts the class of one labelled clip with a saved model.

    python ml/train/train_baseline.py train --train-dir TRAIN_NPZ_DIR \
        --val-dir VAL_NPZ_DIR --out OUT_DIR [--classes 52 83 211] \
        [--train-manifest SB49_manifest.csv] [--frame-mismatch keep|drop]

    python ml/train/train_baseline.py predict --model OUT_DIR/model.json \
        --npz VAL_NPZ_DIR/<clip>.npz

Pipeline (all choices are fixed in code and written to ``model.json``):

1. Read every ``.npz`` in the two folders with ``allow_pickle=False``. Check
   shapes ``(T, 1662)`` / ``(T, 4)``, the stored split and the class. Any clip
   stored as ``test`` stops the run: the test split stays untouched.
2. Per frame keep the arms (pose landmarks 11-16, x/y) and both hands (21
   landmarks each, x/y). Coordinates are centred on the mid-shoulder point and
   divided by the shoulder width of the clip (median over frames with pose).
3. Missing hands follow MEDIAPIPE_EVAL.md Section 6: gaps of up to 5 frames
   between two detections are linearly interpolated; longer gaps and gaps at
   the start/end stay zero with presence 0. The two hand presence flags are
   kept as features.
4. Each sequence is resampled to 16 time steps by linear interpolation over the
   frame index: 16 x (12 + 42 + 42 + 2) = 1,568 values per clip.
5. ``StandardScaler`` + multinomial ``LogisticRegression`` (L2, C=1.0, lbfgs),
   fitted on the training clips only. The validation clips are used only for
   the reported numbers.

The model, the scaler and the training sample IDs are stored as JSON (no
pickle). Outputs contain sample IDs and must stay outside the repository; only
``metrics.json`` and the two aggregate CSVs may be copied into documents.
"""

import argparse
import csv
import datetime as dt
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np

VECTOR_SIZE = 1662
MASK_COLUMNS = 4  # pose, face, left_hand, right_hand
POSE_SLICE = slice(0, 132)          # 33 x (x, y, z, visibility)
LEFT_HAND_SLICE = slice(1536, 1599)  # 21 x (x, y, z)
RIGHT_HAND_SLICE = slice(1599, 1662)
ARM_LANDMARKS = (11, 12, 13, 14, 15, 16)  # shoulders, elbows, wrists
L_SHOULDER, R_SHOULDER = 11, 12
MAX_INTERP_GAP = 5
TIME_STEPS = 16
DEFAULT_CLASSES = (52, 83, 211)  # DOKTOR, HASTANE, YARDIM (SB-60 / SB-62)
MODEL_PARAMS = {"C": 1.0, "solver": "lbfgs", "max_iter": 5000}  # L2 (scikit-learn default)
FRAME_FEATURES = 2 * len(ARM_LANDMARKS) + 42 + 42 + 2
TRAIN_SPLITS = ("train",)
VAL_SPLITS = ("val", "validation")


# ----------------------------------------------------------------------------- loading
def load_clip(path):
    """Load one SB-50 ``.npz`` and return (keypoints, mask, meta)."""
    with np.load(path, allow_pickle=False) as data:
        keypoints = data["keypoints"].astype(np.float32)
        mask = data["mask"].astype(np.uint8)
        meta = json.loads(str(data["meta"]))
    if keypoints.ndim != 2 or keypoints.shape[1] != VECTOR_SIZE:
        raise ValueError(f"{Path(path).name}: keypoints shape {keypoints.shape}, expected (T, {VECTOR_SIZE})")
    if mask.shape != (keypoints.shape[0], MASK_COLUMNS):
        raise ValueError(f"{Path(path).name}: mask shape {mask.shape}, expected ({keypoints.shape[0]}, {MASK_COLUMNS})")
    if keypoints.shape[0] == 0:
        raise ValueError(f"{Path(path).name}: no frames")
    if not np.isfinite(keypoints).all():
        raise ValueError(f"{Path(path).name}: non-finite coordinates")
    return keypoints, mask, meta


def load_split(folder, expected_splits, classes):
    """Load all clips of one split folder. Returns a list of dicts."""
    files = sorted(Path(folder).glob("*.npz"))
    if not files:
        raise SystemExit(f"no .npz files in {folder}")
    clips, seen = [], set()
    for path in files:
        keypoints, mask, meta = load_clip(path)
        split = meta.get("split")
        if split == "test":
            raise SystemExit(f"{path.name}: stored split is 'test'; the test split must not be used")
        if split not in expected_splits:
            raise SystemExit(f"{path.name}: stored split {split!r}, expected one of {expected_splits}")
        cid = meta.get("class_id")
        if cid is None:
            raise SystemExit(f"{path.name}: no class_id in metadata")
        if int(cid) not in classes:
            continue  # outside the pilot classes
        sid = meta.get("sample_id") or path.stem
        if sid in seen:
            raise SystemExit(f"duplicate sample_id {sid} in {folder}")
        seen.add(sid)
        reported = meta.get("frame_count_reported")
        clips.append({
            "sample_id": sid, "class_id": int(cid), "split": split,
            "keypoints": keypoints, "mask": mask,
            "frames": int(keypoints.shape[0]),
            "frame_mismatch": reported is not None and int(reported) != int(keypoints.shape[0]),
        })
    return clips


def read_manifest_ids(path, split="train"):
    """Selected sample IDs of one split from the SB-49 ``manifest.csv``."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        need = {"split", "sample_id", "included"}
        if not need <= set(reader.fieldnames or []):
            raise SystemExit(f"{path}: expected SB-49 manifest columns {sorted(need)}")
        return {r["sample_id"] for r in reader if r["split"] == split and r["included"] == "yes"}


# ----------------------------------------------------------------------------- features
def fill_gaps(values, present, max_gap=MAX_INTERP_GAP):
    """MEDIAPIPE_EVAL.md Section 6 rule for one landmark group.

    ``values``: (T, D) with zeros where ``present`` is 0. Interior gaps of up to
    ``max_gap`` frames are linearly interpolated; other gaps stay zero.
    Returns (filled values, presence after filling).
    """
    values = values.copy()
    present = present.astype(bool).copy()
    idx = np.flatnonzero(present)
    for a, b in zip(idx[:-1], idx[1:]):
        gap = b - a - 1
        if 0 < gap <= max_gap:
            for k in range(1, gap + 1):
                w = k / (gap + 1)
                values[a + k] = (1 - w) * values[a] + w * values[b]
            present[a + 1:b] = True
    values[~present] = 0.0
    return values, present.astype(np.float32)


def normalise_frame_points(xy, centre, scale):
    return (xy - centre) / scale


def clip_features(keypoints, mask, time_steps=TIME_STEPS):
    """Turn one ``(T, 1662)`` clip into a fixed-length feature vector."""
    T = keypoints.shape[0]
    pose = keypoints[:, POSE_SLICE].reshape(T, 33, 4)[:, :, :2]
    pose_ok = mask[:, 0].astype(bool)
    if pose_ok.any():
        ls, rs = pose[pose_ok, L_SHOULDER], pose[pose_ok, R_SHOULDER]
        centre = np.median((ls + rs) / 2, axis=0)
        scale = float(np.median(np.linalg.norm(ls - rs, axis=1)))
    else:
        centre, scale = np.array([0.5, 0.5], dtype=np.float32), 1.0
    if not np.isfinite(scale) or scale < 1e-6:
        scale = 1.0

    arms = pose[:, ARM_LANDMARKS, :]
    arms = np.where(pose_ok[:, None, None], normalise_frame_points(arms, centre, scale), 0.0).reshape(T, -1)

    hands, flags = [], []
    for sl, col in ((LEFT_HAND_SLICE, 2), (RIGHT_HAND_SLICE, 3)):
        xy = keypoints[:, sl].reshape(T, 21, 3)[:, :, :2]
        ok = mask[:, col].astype(bool)
        norm = np.where(ok[:, None, None], normalise_frame_points(xy, centre, scale), 0.0).reshape(T, -1)
        filled, presence = fill_gaps(norm, ok)
        hands.append(filled)
        flags.append(presence[:, None])

    frames = np.concatenate([arms] + hands + flags, axis=1).astype(np.float64)  # (T, 98)
    return resample(frames, time_steps).reshape(-1).astype(np.float32)


def resample(frames, time_steps):
    """Linear interpolation over the frame index to ``time_steps`` rows."""
    T = frames.shape[0]
    if T == 1:
        return np.repeat(frames, time_steps, axis=0)
    src = np.linspace(0, T - 1, time_steps)
    lo = np.floor(src).astype(int)
    hi = np.minimum(lo + 1, T - 1)
    w = (src - lo)[:, None]
    return (1 - w) * frames[lo] + w * frames[hi]


def hand_coverage(clips):
    """Frames with at least one hand detected / decoded frames (raw masks)."""
    hand = sum(int((c["mask"][:, 2] | c["mask"][:, 3]).sum()) for c in clips)
    total = sum(c["frames"] for c in clips)
    return hand, total


# ----------------------------------------------------------------------------- model
def fit(X, y, classes):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler().fit(X)
    clf = LogisticRegression(**MODEL_PARAMS).fit(scaler.transform(X), y)
    if list(clf.classes_) != list(classes):
        raise SystemExit(f"training data does not contain every class: {list(clf.classes_)} vs {list(classes)}")
    return {
        "classes": [int(c) for c in clf.classes_],
        "scaler_mean": scaler.mean_.tolist(),
        "scaler_scale": scaler.scale_.tolist(),
        "coef": clf.coef_.tolist(),
        "intercept": clf.intercept_.tolist(),
    }


def predict_proba(model, X):
    X = (np.asarray(X, dtype=np.float64) - np.array(model["scaler_mean"])) / np.array(model["scaler_scale"])
    logits = X @ np.array(model["coef"]).T + np.array(model["intercept"])
    logits -= logits.max(axis=1, keepdims=True)
    p = np.exp(logits)
    return p / p.sum(axis=1, keepdims=True)


def evaluate(classes, y_true, y_pred):
    index = {c: i for i, c in enumerate(classes)}
    cm = np.zeros((len(classes), len(classes)), dtype=int)
    for t, p in zip(y_true, y_pred):
        cm[index[t], index[p]] += 1
    per_class = []
    for c in classes:
        i = index[c]
        n = int(cm[i].sum())
        per_class.append({"class_id": c, "samples": n, "correct": int(cm[i, i]),
                          "incorrect": n - int(cm[i, i]),
                          "recall": round(cm[i, i] / n, 4) if n else None})
    total = int(cm.sum())
    return {"confusion_matrix": cm.tolist(), "per_class": per_class,
            "correct": int(np.trace(cm)), "total": total,
            "accuracy": round(float(np.trace(cm)) / total, 4) if total else None}


# ----------------------------------------------------------------------------- output safety
def inside_repo_unignored(path):
    """True if ``path`` is inside a git work tree and not gitignored."""
    path = Path(path).resolve()
    probe = path if path.exists() else path.parent
    while not probe.exists():
        probe = probe.parent
    try:
        root = subprocess.run(["git", "-C", str(probe), "rev-parse", "--show-toplevel"],
                              capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return False
    if root.returncode != 0:
        return False
    rel = path.relative_to(Path(root.stdout.strip()).resolve()).as_posix() + "/"
    res = subprocess.run(["git", "-C", root.stdout.strip(), "check-ignore", "-q", rel],
                         capture_output=True, check=False)
    return res.returncode != 0


PATH_FLAGS = ("--train-dir", "--val-dir", "--out", "--train-manifest", "--model", "--npz")


def redacted_command(argv):
    """Command line for metrics.json: script name and flags kept, path values replaced by <path>."""
    out = [Path(argv[0]).name] if argv else []
    redact_next = False
    for arg in argv[1:]:
        if redact_next:
            out.append("<path>")
            redact_next = False
        elif arg in PATH_FLAGS:
            out.append(arg)
            redact_next = True
        elif arg.split("=", 1)[0] in PATH_FLAGS and "=" in arg:
            out.append(arg.split("=", 1)[0] + "=<path>")
        else:
            out.append(arg)
    return " ".join(out)


def versions():
    import sklearn
    return {"python": platform.python_version(), "numpy": np.__version__,
            "scikit-learn": sklearn.__version__, "platform": platform.platform()}


# ----------------------------------------------------------------------------- commands
def cmd_train(a):
    classes = tuple(sorted(a.classes))
    if inside_repo_unignored(a.out):
        print(f"refusing to write to {a.out}: inside the repository and not gitignored", file=sys.stderr)
        return 2

    train = load_split(a.train_dir, TRAIN_SPLITS, classes)
    val = load_split(a.val_dir, VAL_SPLITS, classes)
    overlap = {c["sample_id"] for c in train} & {c["sample_id"] for c in val}
    if overlap:
        raise SystemExit(f"{len(overlap)} sample IDs appear in both train and validation")

    available_train = len(train)
    manifest_info = None
    if a.train_manifest:
        wanted = read_manifest_ids(a.train_manifest)
        train = [c for c in train if c["sample_id"] in wanted]
        manifest_info = {"selected_ids_in_manifest": len(wanted), "matched": len(train)}

    mismatched = [c for c in train if c["frame_mismatch"]]
    if a.frame_mismatch == "drop":
        train = [c for c in train if not c["frame_mismatch"]]

    X_train = np.stack([clip_features(c["keypoints"], c["mask"]) for c in train])
    y_train = np.array([c["class_id"] for c in train])
    X_val = np.stack([clip_features(c["keypoints"], c["mask"]) for c in val])
    y_val = np.array([c["class_id"] for c in val])

    model = fit(X_train, y_train, classes)
    proba = predict_proba(model, X_val)
    pred = [model["classes"][i] for i in proba.argmax(axis=1)]
    metrics = evaluate(list(classes), y_val.tolist(), pred)

    counts = {split: {str(c): int(sum(1 for x in clips if x["class_id"] == c)) for c in classes}
              for split, clips in (("train", train), ("val", val))}
    majority = max(classes, key=lambda c: (counts["train"][str(c)], -c))
    hand_tr, total_tr = hand_coverage(train)
    hand_va, total_va = hand_coverage(val)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    feature_config = {
        "arm_pose_landmarks": list(ARM_LANDMARKS), "hand_landmarks": 21, "coordinates": ["x", "y"],
        "normalisation": "centre = median mid-shoulder point, scale = median shoulder width (frames with pose)",
        "missing_hands": f"interior gaps <= {MAX_INTERP_GAP} frames linearly interpolated; longer and edge gaps zero-filled; presence flag kept",
        "time_steps": TIME_STEPS, "frame_features": FRAME_FEATURES,
        "clip_features": TIME_STEPS * FRAME_FEATURES,
    }
    model_doc = {
        "issue": "SB-64", "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "model": "StandardScaler + LogisticRegression (multinomial)", "params": MODEL_PARAMS,
        "feature_config": feature_config, "versions": versions(),
        "train_sample_ids": sorted(c["sample_id"] for c in train), **model,
    }
    (out / "model.json").write_text(json.dumps(model_doc), encoding="utf-8")

    metrics_doc = {
        "issue": "SB-64", "created_at": model_doc["created_at"], "classes": list(classes),
        "train_samples": counts["train"], "val_samples": counts["val"],
        "train_available_before_selection": available_train,
        "train_manifest": manifest_info,
        "frame_mismatch_policy": a.frame_mismatch,
        "frame_mismatch_in_training_selection": len(mismatched),
        "hand_frames_train": [hand_tr, total_tr], "hand_frames_val": [hand_va, total_va],
        "majority_class_val_accuracy": round(counts["val"][str(majority)] / len(val), 4),
        "validation": metrics, "model": model_doc["model"], "params": MODEL_PARAMS,
        "feature_config": feature_config, "versions": model_doc["versions"],
        "command": redacted_command(a.argv),
        "train_ids_sha256": hashlib.sha256("\n".join(model_doc["train_sample_ids"]).encode()).hexdigest(),
    }
    (out / "metrics.json").write_text(json.dumps(metrics_doc, indent=2), encoding="utf-8")

    with open(out / "per-class.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["class_id", "train_samples", "val_samples", "val_correct", "val_incorrect", "val_recall"])
        for row in metrics["per_class"]:
            c = row["class_id"]
            w.writerow([c, counts["train"][str(c)], row["samples"], row["correct"], row["incorrect"], row["recall"]])
    with open(out / "confusion.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["true\\predicted"] + list(classes))
        for c, row in zip(classes, metrics["confusion_matrix"]):
            w.writerow([c] + row)
    with open(out / "predictions.csv", "w", newline="", encoding="utf-8") as f:  # private: sample IDs
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["sample_id", "true_class", "predicted_class"] + [f"p_{c}" for c in classes])
        for c, p, pr in zip(val, pred, proba):
            w.writerow([c["sample_id"], c["class_id"], p] + [f"{x:.4f}" for x in pr])

    print(f"train clips: {len(X_train)} {counts['train']}  (frame-count mismatches in selection: {len(mismatched)}, policy {a.frame_mismatch})")
    print(f"validation clips: {len(X_val)} {counts['val']}")
    print(f"validation accuracy: {metrics['correct']}/{metrics['total']} = {metrics['accuracy']}"
          f"  (majority-class reference {metrics_doc['majority_class_val_accuracy']})")
    print("confusion matrix (rows true, columns predicted):", list(classes))
    for c, row in zip(classes, metrics["confusion_matrix"]):
        print(f"  {c:>4}: {row}")
    print(f"written: {out / 'metrics.json'}, per-class.csv, confusion.csv, predictions.csv, model.json")
    return 0


def cmd_predict(a):
    model = json.loads(Path(a.model).read_text(encoding="utf-8"))
    keypoints, mask, meta = load_clip(a.npz)
    sid = meta.get("sample_id") or Path(a.npz).stem
    # SB-83: the runtime model (ml/train/handover.py) carries no training IDs.
    known_ids = model.get("train_sample_ids")
    in_training = known_ids is not None and sid in set(known_ids)
    proba = predict_proba(model, clip_features(keypoints, mask)[None, :])[0]
    predicted = model["classes"][int(proba.argmax())]
    expected = a.expected if a.expected is not None else meta.get("class_id")
    print(f"clip: {Path(a.npz).name}  split: {meta.get('split')}  frames: {keypoints.shape[0]}")
    if known_ids is None:
        print("excluded from training: unknown (runtime model has no training IDs)")
    else:
        print(f"excluded from training: {'no' if in_training else 'yes'}")
    print(f"expected class: {expected}")
    print(f"predicted class: {predicted}")
    print("probabilities: " + ", ".join(f"{c}={p:.3f}" for c, p in zip(model["classes"], proba)))
    print(f"note: the model always chooses one of its {len(model['classes'])} classes {model['classes']}; "
          "it cannot answer 'none of these'.")
    if in_training:
        print("warning: this clip was used for training; it does not demonstrate generalisation", file=sys.stderr)
        return 3
    return 0


def build_parser():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    t = sub.add_parser("train", help="fit on the training split, evaluate on validation")
    t.add_argument("--train-dir", required=True, help="SB-62 training .npz folder")
    t.add_argument("--val-dir", required=True, help="SB-62 validation .npz folder")
    t.add_argument("--out", required=True, help="output folder outside the repository")
    t.add_argument("--classes", type=int, nargs="+", default=list(DEFAULT_CLASSES))
    t.add_argument("--train-manifest", help="SB-49 manifest.csv; keep only training rows with included=yes")
    t.add_argument("--frame-mismatch", choices=("keep", "drop"), default="keep",
                   help="training clips whose decoded and reported frame counts differ (default keep)")
    t.set_defaults(func=cmd_train)
    q = sub.add_parser("predict", help="predict one clip with a saved model")
    q.add_argument("--model", required=True)
    q.add_argument("--npz", required=True)
    q.add_argument("--expected", type=int, help="expected class (default: class_id in the clip metadata)")
    q.set_defaults(func=cmd_predict)
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    a.argv = [sys.argv[0]] + list(sys.argv[1:] if argv is None else argv)  # recorded redacted only
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
