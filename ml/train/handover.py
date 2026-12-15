"""Hand over the SB-64 three-class model (Jira SB-83).

Three commands, all built on ``train_baseline.py`` (no copied maths):

    python ml/train/handover.py export-model --model OUT/model.json \
        --version sb64-all365-v1 --out HANDOVER_DIR

    python ml/train/handover.py verify-baseline --model MODEL_JSON \
        --val-dir VAL_NPZ_DIR [--predictions OUT/predictions.csv] \
        [--source-model OUT/model.json]

    python ml/train/handover.py export-vectors --model HANDOVER_DIR/<runtime>.json \
        --val-dir VAL_NPZ_DIR --out HANDOVER_DIR [--per-class 2]

``export-model`` writes a runtime JSON built from an allow-list of fields: the
scaler, the coefficients, the class order and the feature configuration. It
contains no sample IDs, signer IDs, paths, host or platform string. Parameters
keep full float64 precision and are checked for an exact round trip.

``verify-baseline`` recomputes the validation predictions of a source or
runtime model and prints aggregates only (counts, confusion matrix, maximum
probability difference, signer counts).

``export-vectors`` writes parity vectors for SB-74: identical 1,568-value
feature vectors in, expected scaled values, logits and scores out. Real cases
are named case_01, case_02, ... and carry no sample ID or file name.

The feature layout follows docs/datasets/SB-72_Landmark_Feature_Contract.md.
Every output is private: commands refuse to write inside the repository unless
the path is gitignored.
"""

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import train_baseline as tb  # noqa: E402

RUNTIME_SCHEMA = "signbridge-lr-runtime/1"
VECTORS_SCHEMA = "signbridge-lr-parity/1"
CLASSES = list(tb.DEFAULT_CLASSES)  # stored order
LABELS = {52: "DOKTOR", 83: "HASTANE", 211: "YARDIM"}
FEATURE_COUNT = tb.TIME_STEPS * tb.FRAME_FEATURES  # 1568
FEATURE_CONFIG_KEYS = ("arm_pose_landmarks", "hand_landmarks", "coordinates", "normalisation",
                       "missing_hands", "time_steps", "frame_features", "clip_features")
TRAINED_WITH_KEYS = ("python", "numpy", "scikit-learn")
VECTOR_LAYOUT = {
    "time_steps": tb.TIME_STEPS,
    "frame_features": tb.FRAME_FEATURES,
    "order": "time-major: step 0 values 0-97, step 1 values 98-195, ...",
    "frame_block": [
        {"name": "arm_pose", "values": 12, "content": "pose landmarks 11-16, x then y per landmark"},
        {"name": "left_hand", "values": 42, "content": "left-hand landmarks 0-20, x then y per landmark"},
        {"name": "right_hand", "values": 42, "content": "right-hand landmarks 0-20, x then y per landmark"},
        {"name": "presence", "values": 2, "content": "left-hand presence, right-hand presence (fractional after resampling)"},
    ],
    "contract": "docs/datasets/SB-72_Landmark_Feature_Contract.md",
}
FEATURE_DTYPE = ("features are float32 (clip_features); each value is written as the exact decimal of "
                 "that float32, so a JavaScript Number holds the same value and Math.fround leaves it "
                 "unchanged; features are converted to float64 before scaling; all other numbers are float64")
INFERENCE = ("x = (float64(features) - scaler_mean) / scaler_scale; logits = coef @ x + intercept; "
             "scores = softmax(logits - max(logits)); predicted class = classes[argmax(scores)]")
NOTE = ("Closed three-class model: it always returns one of DOKTOR, HASTANE or YARDIM and cannot "
        "answer 'none of these'. The scores are softmax outputs, not calibrated confidence.")
SELECTION_RULE = ("validation clips of each class in stored class order, sorted by sample ID "
                  "(Python code-point order); the first N per class; cases numbered in that order")
FABRICATED_SEED = 83
PRIVATE_PATTERN = re.compile(r"signer\d|sample\d|_color|[A-Za-z]:\\|/Users/|/home/", re.IGNORECASE)
SIGNER_ID = re.compile(r"signer(\d+)_sample(\d+)")
VERSION_OK = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


# ----------------------------------------------------------------------------- helpers
def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def validate_params(doc):
    """Raise ValueError unless ``doc`` holds a complete, finite three-class model."""
    if list(doc.get("classes", [])) != CLASSES:
        raise ValueError(f"classes must be exactly {CLASSES} in this order, got {doc.get('classes')}")
    shapes = {"coef": (len(CLASSES), FEATURE_COUNT), "intercept": (len(CLASSES),),
              "scaler_mean": (FEATURE_COUNT,), "scaler_scale": (FEATURE_COUNT,)}
    arrays = {}
    for key, shape in shapes.items():
        if key not in doc:
            raise ValueError(f"missing field {key}")
        try:
            arr = np.array(doc[key], dtype=np.float64)
        except (TypeError, ValueError):
            raise ValueError(f"{key} is not a numeric array") from None
        if arr.shape != shape:
            raise ValueError(f"{key} shape {arr.shape}, expected {shape}")
        if not np.isfinite(arr).all():
            raise ValueError(f"{key} contains non-finite values")
        arrays[key] = arr
    if not (arrays["scaler_scale"] > 0).all():
        raise ValueError("scaler_scale must be > 0 everywhere")
    return arrays


def model_scores(model, features):
    """Scaled values, logits and scores of float32 features (rows), as train_baseline computes them."""
    x = np.asarray(features, dtype=np.float64)
    scaled = (x - np.array(model["scaler_mean"])) / np.array(model["scaler_scale"])
    logits = scaled @ np.array(model["coef"]).T + np.array(model["intercept"])
    scores = tb.predict_proba(model, features)
    return scaled, logits, scores


def refuse_repo_path(path):
    if tb.inside_repo_unignored(path):
        print(f"refusing to write to {path}: inside the repository and not gitignored", file=sys.stderr)
        return True
    return False


def write_with_checksum(path, text):
    """Write ``text`` with LF line ends and ``<path>.sha256`` (sha256sum format)."""
    data = text.encode("utf-8")
    path.write_bytes(data)
    digest = sha256_bytes(data)
    Path(str(path) + ".sha256").write_bytes(f"{digest}  {path.name}\n".encode("utf-8"))
    return digest


def private_hits(text, ids=()):
    """Number of private-looking tokens in ``text`` (patterns plus any given ID)."""
    return len(PRIVATE_PATTERN.findall(text)) + sum(text.count(i) for i in ids if i)


def write_private_json(path, doc, ids, what):
    """Format ``doc``, refuse on any private-looking token or given ID, else write it and its .sha256.

    Returns the SHA-256 of the written bytes, or None if nothing was written.
    """
    text = json.dumps(doc, indent=1, ensure_ascii=True) + "\n"
    hits = private_hits(text, ids)
    if hits:
        print(f"refusing to write: {hits} private-looking tokens in the {what}", file=sys.stderr)
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    return write_with_checksum(path, text)


def signer_of(sample_id):
    """Signer number of an AUTSL ID ``signer<N>_sample<M>`` (full match), else None."""
    m = SIGNER_ID.fullmatch(sample_id)
    return int(m.group(1)) if m else None


def signer_counts(train_ids, val_ids):
    """Aggregate train/validation separation counts. No IDs are returned."""
    train_ids, val_ids = set(train_ids), set(val_ids)
    tr = {signer_of(i) for i in train_ids}
    va = {signer_of(i) for i in val_ids}
    unparsed = sum(1 for i in train_ids | val_ids if signer_of(i) is None)
    tr.discard(None)
    va.discard(None)
    return {"train_samples": len(train_ids), "val_samples": len(val_ids),
            "train_signers": len(tr), "val_signers": len(va),
            "shared_signers": len(tr & va), "shared_sample_ids": len(train_ids & val_ids),
            "unparsed_ids": unparsed}


# ----------------------------------------------------------------------------- export-model
def build_runtime(source, source_sha256, version):
    """Runtime model from an allow-list of source fields."""
    arrays = validate_params(source)
    fc = source.get("feature_config") or {}
    feature_config = {k: fc[k] for k in FEATURE_CONFIG_KEYS if k in fc}
    if feature_config.get("clip_features", FEATURE_COUNT) != FEATURE_COUNT:
        raise ValueError(f"feature_config.clip_features {feature_config.get('clip_features')} != {FEATURE_COUNT}")
    if "train_sample_ids" not in source:
        raise ValueError("source model has no train_sample_ids: export from the SB-64 model.json")
    trained = source.get("versions") or {}
    return {
        "schema": RUNTIME_SCHEMA,
        "model_version": version,
        "source_issue": "SB-64",
        "model": "StandardScaler + LogisticRegression (multinomial)",
        "classes": [int(c) for c in source["classes"]],
        "labels": [LABELS[int(c)] for c in source["classes"]],
        "feature_count": FEATURE_COUNT,
        "feature_config": feature_config,
        "vector_layout": VECTOR_LAYOUT,
        "feature_dtype": FEATURE_DTYPE,
        "inference": INFERENCE,
        "training_clips": len(source["train_sample_ids"]),
        "trained_with": {k: trained[k] for k in TRAINED_WITH_KEYS if k in trained},
        "source_model_sha256": source_sha256,
        "note": NOTE,
        "scaler_mean": [float(v) for v in arrays["scaler_mean"]],
        "scaler_scale": [float(v) for v in arrays["scaler_scale"]],
        "coef": [[float(v) for v in row] for row in arrays["coef"]],
        "intercept": [float(v) for v in arrays["intercept"]],
    }


def cmd_export_model(a):
    if not VERSION_OK.match(a.version):
        print("--version may use only letters, digits, '.', '_' and '-' (max 64)", file=sys.stderr)
        return 2
    out = Path(a.out)
    if refuse_repo_path(out):
        return 2
    raw = Path(a.model).read_bytes()
    source = json.loads(raw.decode("utf-8"))
    try:
        runtime = build_runtime(source, sha256_bytes(raw), a.version)
    except ValueError as exc:
        print(f"invalid source model: {exc}", file=sys.stderr)
        return 1
    path = out / f"runtime-model-{a.version}.json"
    digest = write_private_json(path, runtime, source.get("train_sample_ids", []), "runtime model")
    if digest is None:
        return 1

    reloaded = json.loads(path.read_text(encoding="utf-8"))
    for key in ("classes", "scaler_mean", "scaler_scale", "coef", "intercept"):
        if reloaded[key] != source[key]:
            print(f"round trip failed for {key}", file=sys.stderr)
            return 1
    print(f"runtime model: {path.name}  version {a.version}")
    print(f"classes {runtime['classes']} {runtime['labels']}  features {FEATURE_COUNT}  "
          f"training clips {runtime['training_clips']}")
    print("parameters reloaded and exactly equal to the source: yes")
    print(f"sha256 {digest}  (written to {path.name}.sha256)")
    print(f"source model.json sha256 {runtime['source_model_sha256']}")
    return 0


# ----------------------------------------------------------------------------- verify-baseline
ROUNDING = 5e-5 + 1e-12  # predictions.csv stores probabilities rounded to 4 decimals


def read_predictions(path):
    """Rows of a SB-64 predictions.csv (a list, so duplicate sample IDs stay visible)."""
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def stored_probabilities(row, classes):
    """Stored probabilities of one CSV row; an unreadable value becomes NaN (counted as non-finite)."""
    values = []
    for k in classes:
        try:
            values.append(float(row[f"p_{k}"]))
        except (KeyError, TypeError, ValueError):
            values.append(float("nan"))
    return np.array(values)


def check_predictions(path, val, pred, proba, classes):
    """Compare with predictions.csv in both directions. Prints counts only; True if everything matches."""
    rows = read_predictions(path)
    ref = {}
    duplicates = 0
    for r in rows:
        duplicates += r["sample_id"] in ref
        ref.setdefault(r["sample_id"], r)
    clip_ids = {c["sample_id"] for c in val}
    no_row, no_clip = len(clip_ids - set(ref)), len(set(ref) - clip_ids)

    compared = same = non_finite = 0
    max_diff = 0.0
    for c, p, pr in zip(val, pred, proba):
        r = ref.get(c["sample_id"])
        if r is None:
            continue
        compared += 1
        same += int(r["predicted_class"]) == p
        stored = stored_probabilities(r, classes)
        bad = ~np.isfinite(stored) | ~np.isfinite(pr)
        non_finite += int(bad.sum())
        if not bad.all():
            max_diff = max(max_diff, float(np.abs(stored - pr)[~bad].max()))

    ok = True
    if no_row or no_clip:
        print(f"FAILED: ID sets differ: {no_row} clips without a CSV row, {no_clip} CSV rows without a local clip")
        ok = False
    else:
        print(f"ID sets equal: {len(clip_ids)} clips, {len(ref)} CSV rows")
    if duplicates:
        print(f"FAILED: {duplicates} duplicate sample_id rows in predictions.csv")
        ok = False
    print(f"predictions.csv: {compared} clips compared; same predicted class {same}/{compared}")
    if same != compared:
        print(f"FAILED: {compared - same} clips with a different predicted class")
        ok = False
    if non_finite:
        print(f"FAILED: {non_finite} non-finite probabilities (stored or computed)")
        ok = False
    else:
        within = max_diff <= ROUNDING
        print(f"max |probability difference| {max_diff:.3g} (stored values are rounded to 4 decimals, "
              f"so up to 5e-05 is rounding): {'within rounding' if within else 'EXCEEDS rounding'}")
        ok = ok and within
    return ok


def check_separation(train_ids, val_ids):
    """Verified, FAILED (overlap) or NOT VERIFIED (no training IDs, unparsed IDs). True only if verified."""
    s = signer_counts(train_ids, val_ids)
    print(f"distinct training signers {s['train_signers']}, distinct validation signers {s['val_signers']}, "
          f"shared signers {s['shared_signers']}, shared sample IDs {s['shared_sample_ids']}, "
          f"IDs without a signer number {s['unparsed_ids']}")
    overlap = s["shared_signers"] or s["shared_sample_ids"]
    unknown = s["train_samples"] == 0 or s["val_samples"] == 0 or s["unparsed_ids"] > 0
    if overlap:
        print(f"FAILED: training and validation overlap ({s['shared_signers']} shared signers, "
              f"{s['shared_sample_ids']} shared sample IDs)")
    if unknown:
        print(f"NOT VERIFIED: train/validation separation ({s['train_samples']} training IDs, "
              f"{s['val_samples']} validation IDs, {s['unparsed_ids']} IDs without a signer number)")
    if overlap or unknown:
        return False
    print("train/validation separation verified: no shared signers, no shared sample IDs")
    return True


def check_source_model(path, model, val):
    """Source hash (runtime model only), training-ID hash and the separation check."""
    raw = Path(path).read_bytes()
    source = json.loads(raw.decode("utf-8"))
    ok = True
    if model.get("source_model_sha256"):
        same = model["source_model_sha256"] == sha256_bytes(raw)
        print(f"runtime model source hash matches --source-model: {'yes' if same else 'NO'}")
        ok = same
    ids = source.get("train_sample_ids")
    if ids is None:
        print("NOT VERIFIED: train/validation separation (source model has no train_sample_ids)")
        return False
    print(f"training IDs: {len(ids)}  sha256 of newline-joined IDs: {sha256_bytes(chr(10).join(ids).encode())}")
    return check_separation(ids, [c["sample_id"] for c in val]) and ok


def cmd_verify_baseline(a):
    model = json.loads(Path(a.model).read_text(encoding="utf-8"))
    validate_params(model)
    classes = model["classes"]
    val = load_val(a.val_dir, classes)
    X = np.stack([tb.clip_features(c["keypoints"], c["mask"]) for c in val])
    proba = tb.predict_proba(model, X)
    pred = [classes[i] for i in proba.argmax(axis=1)]
    metrics = tb.evaluate(classes, [c["class_id"] for c in val], pred)

    print(f"model schema: {model.get('schema', 'SB-64 model.json')}  version: {model.get('model_version', '-')}")
    print("validation clips per class: " + ", ".join(f"{r['class_id']}={r['samples']}" for r in metrics["per_class"]))
    print(f"correct: {metrics['correct']}/{metrics['total']}")
    print(f"confusion matrix (rows true, columns predicted): {classes}")
    for c, row in zip(classes, metrics["confusion_matrix"]):
        print(f"  {c:>4}: {row}")

    # Run every requested check, then fail if any of them failed.
    results = []
    if a.predictions:
        results.append(check_predictions(a.predictions, val, pred, proba, classes))
    if a.source_model:
        results.append(check_source_model(a.source_model, model, val))
    if not all(results):
        print(f"verify-baseline: {results.count(False)} of {len(results)} checks failed or not verified")
        return 1
    return 0


def load_val(val_dir, classes):
    return tb.load_split(val_dir, tb.VAL_SPLITS, tuple(classes))


# ----------------------------------------------------------------------------- export-vectors
def exact(values):
    """float32/float64 array -> list of Python floats (float32 widened exactly)."""
    return [float(v) for v in np.asarray(values).reshape(-1)]


def build_vectors(model, model_sha256, val, per_class):
    cases, inputs = [], []
    for cls in model["classes"]:
        chosen = sorted((c for c in val if c["class_id"] == cls), key=lambda c: c["sample_id"])[:per_class]
        if len(chosen) < per_class:
            raise ValueError(f"class {cls}: only {len(chosen)} validation clips, {per_class} requested")
        for c in chosen:
            inputs.append((tb.clip_features(c["keypoints"], c["mask"]), "validation-derived", cls))
    rng = np.random.default_rng(FABRICATED_SEED)
    fabricated = [("all zeros", np.zeros(FEATURE_COUNT, np.float32)),
                  ("all ones", np.ones(FEATURE_COUNT, np.float32)),
                  (f"standard normal, numpy default_rng({FABRICATED_SEED})",
                   rng.standard_normal(FEATURE_COUNT).astype(np.float32))]
    inputs += [(x, "fabricated: " + name, None) for name, x in fabricated]

    X = np.stack([x for x, _, _ in inputs]).astype(np.float32)
    scaled, logits, scores = model_scores(model, X)
    for i, (x, source, true_class) in enumerate(inputs):
        k = int(scores[i].argmax())
        cases.append({
            "case": f"case_{i + 1:02d}",
            "source": source.split(":")[0],
            "description": source,
            "true_class": true_class,
            "features": exact(X[i]),
            "scaled": exact(scaled[i]),
            "logits": exact(logits[i]),
            "scores": exact(scores[i]),
            "predicted_class": model["classes"][k],
            "predicted_label": LABELS[model["classes"][k]],
        })
    return {
        "schema": VECTORS_SCHEMA,
        "model_version": model.get("model_version"),
        "runtime_model_sha256": model_sha256,
        "classes": model["classes"],
        "labels": [LABELS[c] for c in model["classes"]],
        "feature_count": FEATURE_COUNT,
        "vector_layout": VECTOR_LAYOUT,
        "dtype": FEATURE_DTYPE,
        "inference": INFERENCE,
        "selection_rule": SELECTION_RULE,
        "per_class": per_class,
        "note": NOTE,
        "cases": cases,
    }


def check_vectors(doc, model):
    """Recompute every case from its stored features; True if all outputs are identical."""
    X = np.array([c["features"] for c in doc["cases"]], dtype=np.float64)
    if not np.array_equal(X.astype(np.float32).astype(np.float64), X):
        return False
    scaled, logits, scores = model_scores(model, X.astype(np.float32))
    for i, c in enumerate(doc["cases"]):
        if (exact(scaled[i]) != c["scaled"] or exact(logits[i]) != c["logits"]
                or exact(scores[i]) != c["scores"]
                or model["classes"][int(scores[i].argmax())] != c["predicted_class"]):
            return False
    return True


def cmd_export_vectors(a):
    out = Path(a.out)
    if refuse_repo_path(out):
        return 2
    raw = Path(a.model).read_bytes()
    model = json.loads(raw.decode("utf-8"))
    if model.get("schema") != RUNTIME_SCHEMA:
        print(f"--model must be a runtime model ({RUNTIME_SCHEMA}); run export-model first", file=sys.stderr)
        return 2
    validate_params(model)
    val = load_val(a.val_dir, model["classes"])
    try:
        doc = build_vectors(model, sha256_bytes(raw), val, a.per_class)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    path = out / f"parity-vectors-{model['model_version']}.json"
    digest = write_private_json(path, doc, [c["sample_id"] for c in val], "vectors")
    if digest is None:
        return 1
    ok = check_vectors(json.loads(path.read_text(encoding="utf-8")), model)

    real = [c for c in doc["cases"] if c["source"] == "validation-derived"]
    print(f"parity vectors: {path.name}  cases {len(doc['cases'])} "
          f"({len(real)} validation-derived, {len(doc['cases']) - len(real)} fabricated)")
    print(f"validation-derived cases predicted as their true class: "
          f"{sum(c['predicted_class'] == c['true_class'] for c in real)}/{len(real)}")
    print(f"reloaded file reproduces its own scaled values, logits and scores exactly: {'yes' if ok else 'NO'}")
    print(f"sha256 {digest}  (written to {path.name}.sha256)")
    return 0 if ok else 1


# ----------------------------------------------------------------------------- CLI
def build_parser():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    e = sub.add_parser("export-model", help="write the runtime model JSON and its .sha256")
    e.add_argument("--model", required=True, help="SB-64 model.json")
    e.add_argument("--version", required=True, help="model version, e.g. sb64-all365-v1")
    e.add_argument("--out", required=True, help="private output folder outside the repository")
    e.set_defaults(func=cmd_export_model)
    v = sub.add_parser("verify-baseline", help="recompute validation predictions and print aggregates")
    v.add_argument("--model", required=True, help="SB-64 model.json or runtime model")
    v.add_argument("--val-dir", required=True, help="SB-62 validation .npz folder")
    v.add_argument("--predictions", help="SB-64 predictions.csv to compare with")
    v.add_argument("--source-model", help="SB-64 model.json with training IDs (signer counts)")
    v.set_defaults(func=cmd_verify_baseline)
    x = sub.add_parser("export-vectors", help="write parity vectors for SB-74")
    x.add_argument("--model", required=True, help="runtime model written by export-model")
    x.add_argument("--val-dir", required=True, help="SB-62 validation .npz folder")
    x.add_argument("--out", required=True, help="private output folder outside the repository")
    x.add_argument("--per-class", type=int, default=2, help="validation clips per class (default 2)")
    x.set_defaults(func=cmd_export_vectors)
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
