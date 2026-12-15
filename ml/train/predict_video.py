"""Score local videos with the SB-64 three-class model (Jira SB-83, for SB-75).

One command: video file(s) -> SB-50 legacy MediaPipe Holistic extraction
(``ml/eval/extract_landmarks.process_video``) -> SB-64 ``clip_features`` ->
logistic regression scores.

    python ml/train/predict_video.py --videos VIDEO [VIDEO ...] \
        --model RUNTIME_MODEL.json --out PRIVATE_DIR [--results-json] [--anonymise]

Needs mediapipe (legacy ``mp.solutions.holistic``), OpenCV and numpy; it does
not need scikit-learn. ``--out`` receives one ``.npz`` per video (SB-50
format) and, with ``--results-json``, ``results.json``. It must be a private
folder outside the repository (or a gitignored one).

The model is a closed three-class model: it always returns DOKTOR, HASTANE or
YARDIM and cannot answer "none of these". The printed numbers are scores (softmax
outputs), not calibrated confidence. A failed video is reported, the other
videos still run, and the exit code is then 1.
"""

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "eval"))
import extract_landmarks as el  # noqa: E402
import train_baseline as tb  # noqa: E402

LABELS = {52: "DOKTOR", 83: "HASTANE", 211: "YARDIM"}
CLOSED_SET_NOTE = ("note: closed set of three classes; the model always picks one of them and cannot "
                   "answer 'none of these'. Scores are not calibrated confidence.")


def load_model(path):
    model = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("classes", "scaler_mean", "scaler_scale", "coef", "intercept"):
        if key not in model:
            raise SystemExit(f"{path}: not a SB-64 model (missing {key})")
    labels = model.get("labels") or [LABELS.get(int(c), str(c)) for c in model["classes"]]
    return model, labels


def score_npz(model, npz_path):
    """Return a dict with frame coverage and the three scores for one extracted clip."""
    keypoints, mask, _ = tb.load_clip(npz_path)
    frames = int(keypoints.shape[0])
    pose = float(mask[:, 0].mean()) * 100
    hand = float((mask[:, 2] | mask[:, 3]).mean()) * 100
    scores = tb.predict_proba(model, tb.clip_features(keypoints, mask)[None, :])[0]
    return {"frames": frames, "pose_pct": pose, "hand_pct": hand,
            "scores": [float(s) for s in scores], "predicted_index": int(scores.argmax())}


def warnings_for(r):
    out = []
    if r["pose_pct"] == 0:
        out.append("pose was never detected: arm features are all zero")
    if r["hand_pct"] == 0:
        out.append("no hand was detected in any frame: hand features are all zero")
    return out


def run(a):
    out = Path(a.out)
    if tb.inside_repo_unignored(out):
        print(f"refusing to write to {out}: inside the repository and not gitignored", file=sys.stderr)
        return 2
    model, labels = load_model(a.model)
    try:
        versions = el.library_versions()
    except Exception as exc:  # mediapipe or OpenCV missing / broken
        print(f"cannot load mediapipe/OpenCV: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    print(f"model: {model.get('model_version', Path(a.model).name)}  classes {model['classes']} {labels}")
    print(f"mediapipe {versions.get('mediapipe')}  opencv {versions.get('opencv')}  "
          f"numpy {versions.get('numpy')}  python {versions.get('python')}")

    results = []
    for i, video in enumerate(a.videos, start=1):
        video = Path(video)
        name = f"video_{i:02d}" if a.anonymise else video.name
        entry = {"video": name, "status": "failed"}
        r = el.process_video(video, out, el.sample_id_from_filename(video.name), None, None, versions)
        if r["status"] != "ok":
            entry["error"] = r.get("error")
        else:
            try:
                entry.update(score_npz(model, out / f"{video.stem}.npz"), status="ok")
            except Exception as exc:  # unreadable or invalid extraction
                entry["error"] = f"{type(exc).__name__}: {exc}"
        results.append(entry)

        print(f"\n[{i}/{len(a.videos)}] {name}: {entry['status']}")
        if entry["status"] != "ok":
            print(f"  error: {entry['error']}")
            continue
        print(f"  frames: {entry['frames']}  pose in {entry['pose_pct']:.1f}% of frames, "
              f"at least one hand in {entry['hand_pct']:.1f}%")
        print("  scores: " + ", ".join(f"{lab}={s:.4f}" for lab, s in zip(labels, entry["scores"])))
        entry["predicted_class"] = model["classes"][entry["predicted_index"]]
        entry["predicted_label"] = labels[entry["predicted_index"]]
        print(f"  predicted: {entry['predicted_label']} ({entry['predicted_class']})")
        for w in warnings_for(entry):
            print(f"  WARNING: {w}")
        entry["warnings"] = warnings_for(entry)

    failed = sum(1 for e in results if e["status"] != "ok")
    print(f"\n{len(results) - failed} ok, {failed} failed")
    print(CLOSED_SET_NOTE)
    if a.results_json:
        doc = {"created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
               "model_version": model.get("model_version"), "classes": model["classes"],
               "labels": labels, "versions": versions, "note": CLOSED_SET_NOTE, "videos": results}
        (out / "results.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
        print(f"written: {out / 'results.json'}")
    return 1 if failed else 0


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--videos", required=True, nargs="+", help="video file(s)")
    p.add_argument("--model", required=True, help="runtime model JSON (or SB-64 model.json)")
    p.add_argument("--out", required=True, help="private folder for the .npz files and results.json")
    p.add_argument("--results-json", action="store_true", help="also write <out>/results.json")
    p.add_argument("--anonymise", action="store_true",
                   help="print video_01, video_02, ... instead of file names (also in results.json)")
    return p.parse_args(argv)


def main(argv=None):
    return run(parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
