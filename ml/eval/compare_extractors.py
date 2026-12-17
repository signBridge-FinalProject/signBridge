"""Paired legacy/Tasks landmark extraction comparison (Jira SB-76).

This module measures detector/preprocessing compatibility on identical local
video frames. It does not change the SB-72 feature contract or SB-64 model.
Private measurements, source videos and model assets must stay outside Git.
"""

import argparse
import dataclasses
import datetime as dt
import hashlib
import json
import platform
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from landmark_layout import flatten_frame

ARM_LANDMARKS = (11, 12, 13, 14, 15, 16)
LEGACY_VECTOR_SIZE = 1662
TASKS_LAYOUT = "tasks_holistic_553"


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def coordinate_stats(values):
    """Return aggregate absolute differences for a finite 1-D float array."""
    a = np.asarray(values, dtype=np.float64).ravel()
    a = a[np.isfinite(a)]
    if not a.size:
        return {"count": 0, "mean": None, "median": None, "p95": None, "max": None}
    return {
        "count": int(a.size),
        "mean": float(a.mean()),
        "median": float(np.median(a)),
        "p95": float(np.percentile(a, 95)),
        "max": float(a.max()),
    }


def summarize_presence(mask_a, mask_b):
    """Compare frame-presence masks shaped (T, 4) in legacy group order."""
    a = np.asarray(mask_a, dtype=np.uint8)
    b = np.asarray(mask_b, dtype=np.uint8)
    if a.shape != b.shape:
        raise ValueError(f"presence mask shapes differ: {a.shape} != {b.shape}")
    names = ("pose", "face", "left_hand", "right_hand")
    return {
        name: {
            "agreement_pct": 100.0 * float(np.mean(a[:, i] == b[:, i])),
            "a_coverage_pct": 100.0 * float(a[:, i].mean()),
            "b_coverage_pct": 100.0 * float(b[:, i].mean()),
        }
        for i, name in enumerate(names)
    }


def matched_xy_differences(a, b, indices=None):
    """Absolute x/y differences for two (T, N, 2/3/4) landmark arrays."""
    a = np.asarray(a)
    b = np.asarray(b)
    if a.shape != b.shape:
        raise ValueError(f"matched landmark shapes differ: {a.shape} != {b.shape}")
    if a.ndim != 3 or a.shape[2] < 2:
        raise ValueError(f"expected (T, N, fields), got {a.shape}")
    if indices is not None:
        a = a[:, indices, :]
        b = b[:, indices, :]
    finite = np.isfinite(a[:, :, :2]) & np.isfinite(b[:, :, :2])
    differences = np.abs(a[:, :, :2] - b[:, :, :2])
    return differences[finite]


def feature_vector_difference(a, b):
    """Return finite absolute differences and summary for 98/1568 vectors."""
    a = np.asarray(a, dtype=np.float64).ravel()
    b = np.asarray(b, dtype=np.float64).ravel()
    if a.shape != b.shape:
        raise ValueError(f"feature shapes differ: {a.shape} != {b.shape}")
    finite = np.isfinite(a) & np.isfinite(b)
    differences = np.abs(a[finite] - b[finite])
    return differences, coordinate_stats(differences)


def compare_raw_clip(keypoints_a, mask_a, keypoints_b, mask_b):
    """Compare matched legacy/Tasks raw fields for one clip.

    keypoints are (T, 1662) legacy-shaped arrays. Tasks is converted to this
    layout before calling this helper so it never changes model preprocessing.
    """
    a = np.asarray(keypoints_a, dtype=np.float32)
    b = np.asarray(keypoints_b, dtype=np.float32)
    if a.shape != b.shape:
        raise ValueError(f"raw clip shapes differ: {a.shape} != {b.shape}")
    if a.ndim != 2 or a.shape[1] != LEGACY_VECTOR_SIZE:
        raise ValueError(f"raw clip must be (T, 1662), got {a.shape}")

    ta = a[:, :132].reshape(-1, 33, 4) if a.shape[0] else np.zeros((0, 33, 4), dtype=np.float32)
    tb = b[:, :132].reshape(-1, 33, 4) if b.shape[0] else np.zeros((0, 33, 4), dtype=np.float32)

    # Reinterpreting the flattened legacy layout: pose is the first 132 values.
    pose_a = ta
    pose_b = tb
    differences = {}
    differences["pose_11_16_xy"] = coordinate_stats(
        matched_xy_differences(pose_a, pose_b, indices=ARM_LANDMARKS))

    for name, sl in (("left_hand", slice(1536, 1599)), ("right_hand", slice(1599, 1662))):
        ha = a[:, sl].reshape(-1, 21, 3)
        hb = b[:, sl].reshape(-1, 21, 3)
        mask_col = 2 if name == "left_hand" else 3
        paired = np.ones(a.shape[0], dtype=bool)
        paired &= np.asarray(mask_a)[:, mask_col].astype(bool)
        paired &= np.asarray(mask_b)[:, mask_col].astype(bool)
        differences[name + "_xy_detected_in_both"] = coordinate_stats(
            matched_xy_differences(ha[paired], hb[paired]))

    raw = np.abs(a - b)
    raw = raw[np.isfinite(raw)]
    differences["raw_1662_xy_z_visibility_abs"] = coordinate_stats(raw)
    differences["presence"] = summarize_presence(mask_a, mask_b)
    return differences


def landmark_list_xy(results, group):
    """Convert a Tasks landmark group to float32 (N, fields) x/y/z/w form."""
    value = getattr(results, group, None)
    if value is None:
        return None
    lms = getattr(value, "landmark", value)
    if lms is None:
        return None
    out = []
    for lm in lms:
        out.append([float(getattr(lm, "x", 0.0)), float(getattr(lm, "y", 0.0)),
                    float(getattr(lm, "z", 0.0)), float(getattr(lm, "visibility", 1.0))])
    return np.asarray(out, dtype=np.float32)


def tasks_frame_to_legacy_layout(result):
    """Convert Tasks Holistic fields to an SB-50-style 1662-value frame.

    Face 478 is matched through its first 468 values for compatibility only;
    face is not used by the SB-72 98-value frame contract.
    """
    arrays = {}
    pose = landmark_list_xy(result, "pose_landmarks")
    arrays["pose"] = pose[:, :4] if pose is not None and pose.shape[0] == 33 else None

    face = landmark_list_xy(result, "face_landmarks")
    if face is not None and face.shape[0] >= 468:
        arrays["face"] = face[:468, :3]
    else:
        arrays["face"] = None

    for name, group in (("left_hand", "left_hand_landmarks"),
                        ("right_hand", "right_hand_landmarks")):
        hand = landmark_list_xy(result, group)
        arrays[name] = hand[:, :3] if hand is not None and hand.shape[0] == 21 else None

    out = {}
    for name, count, fields in (
        ("pose", 33, ("x", "y", "z", "visibility")),
        ("face", 468, ("x", "y", "z")),
        ("left_hand", 21, ("x", "y", "z")),
        ("right_hand", 21, ("x", "y", "z")),
    ):
        arr = arrays[name]
        if arr is None:
            arr = np.zeros((count, len(fields)), dtype=np.float32)
        out[name] = arr
    return flatten_frame(out)


def tasks_presence_mask(result):
    """Build legacy-order presence from Tasks result fields."""
    def present(value):
        if value is None:
            return False
        landmarks = getattr(value, "landmark", value)
        if isinstance(landmarks, (list, tuple)):
            return len(landmarks) > 0
        try:
            return len(landmarks) > 0
        except TypeError:
            return True

    return np.array([
        present(getattr(result, "pose_landmarks", None)),
        present(getattr(result, "face_landmarks", None)),
        present(getattr(result, "left_hand_landmarks", None)),
        present(getattr(result, "right_hand_landmarks", None)),
    ], dtype=np.uint8)


def aspect_ratio_status(width, height):
    """Record whether a clip is a native matched 16:9 1280x720 case."""
    if width == 1280 and height == 720:
        return "native_1280x720"
    return "not_matched_1280x720"


def next_timestamp(frame_index, fps, previous):
    value = int(round(frame_index * 1000.0 / fps)) if fps and fps > 0 else frame_index * 33
    return max(value, previous + 1)


def process_tasks_video(video_path, model_path, max_frames=None):
    """Extract one video with Python Tasks; no model-affecting preprocessing."""
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    video = Path(video_path)
    model = Path(model_path)
    if not model.is_file():
        return {"status": "failed", "error": "Tasks model not found"}

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return {"status": "failed", "error": "could not open video"}

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    reported_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    options = vision.HolisticLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(model)),
        running_mode=vision.RunningMode.VIDEO,
    )
    keypoints = []
    masks = []
    timestamp = -1

    try:
        with vision.HolisticLandmarker.create_from_options(options) as landmarker:
            frame_index = 0
            while max_frames is None or frame_index < max_frames:
                ok, bgr = cap.read()
                if not ok:
                    break
                timestamp = next_timestamp(frame_index, fps, timestamp)
                image = mp.Image(image_format=mp.ImageFormat.SRGB,
                                 data=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                result = landmarker.detect_for_video(image, timestamp)
                keypoints.append(tasks_frame_to_legacy_layout(result))
                masks.append(tasks_presence_mask(result))
                frame_index += 1
    finally:
        cap.release()

    if not keypoints:
        return {"status": "failed", "error": "no frames decoded"}
    return {
        "status": "ok",
        "frames": len(keypoints),
        "keypoints": np.stack(keypoints).astype(np.float32),
        "mask": np.stack(masks).astype(np.uint8),
        "source": {"fps": fps, "frame_count_reported": reported_frames,
                   "width": width, "height": height},
    }


def library_versions():
    import cv2
    import mediapipe as mp
    return {
        "python": platform.python_version(),
        "mediapipe": mp.__version__,
        "opencv": cv2.__version__,
        "numpy": np.__version__,
    }


def environment_record(legacy_versions, tasks_versions, model_path, git_revision=None):
    model = Path(model_path)
    return {
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "git_revision": git_revision,
        "legacy_versions": legacy_versions,
        "tasks_versions": tasks_versions,
        "tasks_model": {
            "path_kind": "private",
            "sha256": file_sha256(model) if model.is_file() else None,
            "bytes": model.stat().st_size if model.is_file() else None,
        },
    }


def earlier_run(out):
    if not out.is_dir():
        return []
    return sorted(p.name for p in out.iterdir() if p.name.startswith("clip_") or p.name == "results.json")


def write_results(out, document):
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(document, indent=2, ensure_ascii=False), encoding="utf-8")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--videos", nargs="+", required=True, help="permitted local videos")
    parser.add_argument("--tasks-model", required=True, help="private SB-57 .task bundle")
    parser.add_argument("--legacy-out", required=True, help="private legacy output folder")
    parser.add_argument("--tasks-out", required=True, help="private Tasks output folder")
    parser.add_argument("--report-out", required=True, help="private paired-report folder")
    parser.add_argument("--model", help="optional private SB-64 runtime JSON for LR agreement")
    parser.add_argument("--max-frames", type=int, help="limit paired frame count")
    parser.add_argument("--matched-1280x720", help="optional permitted 1280x720 clip for AC-2")
    parser.add_argument("--anonymise", action="store_true", help="omit video names from private report")
    return parser.parse_args(argv)


def main(argv=None):  # NOSONAR
    args = parse_args(argv)
    import subprocess

    sys.path.insert(0, str(HERE.parent / "train"))
    import extract_landmarks as el
    import train_baseline as tb

    out_paths = [
        (Path(args.legacy_out), True),
        (Path(args.tasks_out), True),
        (Path(args.report_out), True),
    ]
    unsafe = el.unsafe_output_paths(out_paths)
    if unsafe:
        print("refusing to write: private output is inside the repository and not gitignored:", file=sys.stderr)
        for path in unsafe:
            print(f"  {path}", file=sys.stderr)
        return 2

    legacy_out = Path(args.legacy_out)
    tasks_out = Path(args.tasks_out)
    report_out = Path(args.report_out)
    legacy_out.mkdir(parents=True, exist_ok=True)
    tasks_out.mkdir(parents=True, exist_ok=True)
    report_out.mkdir(parents=True, exist_ok=True)

    try:
        legacy_versions = el.library_versions()
    except Exception as exc:
        print(f"cannot load legacy MediaPipe/OpenCV: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    try:
        tasks_versions = library_versions()
    except Exception as exc:
        print(f"cannot load Tasks MediaPipe/OpenCV: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    try:
        revision = subprocess.run(
            ["git", "-C", str(HERE.parents[1]), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    except Exception:
        revision = None

    model = None
    if args.model:
        model_path = Path(args.model)
        model = json.loads(model_path.read_text(encoding="utf-8"))
        required = ("classes", "scaler_mean", "scaler_scale", "coef", "intercept")
        missing = [key for key in required if key not in model]
        if missing:
            print(f"invalid runtime model: missing {missing}", file=sys.stderr)
            return 2

    environment = environment_record(legacy_versions, tasks_versions, args.tasks_model, revision)
    clips = []
    failed = 0

    paired_videos = list(args.videos)
    matched_index = None
    if args.matched_1280x720:
        import cv2
        matched = Path(args.matched_1280x720)
        cap = cv2.VideoCapture(str(matched))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()
        if (width, height) == (1280, 720):
            matched_index = len(paired_videos) + 1
            paired_videos.append(str(matched))
        else:
            clips.append({
                "clip": "matched_1280x720" if args.anonymise else matched.name,
                "status": "not_tested",
                "source_resolution": f"{width}x{height}",
                "aspect_ratio_test": aspect_ratio_status(width, height),
            })

    for index, given in enumerate(paired_videos, start=1):
        video = Path(given)
        if index == matched_index:
            label = "matched_1280x720"
        elif args.anonymise:
            label = f"clip_{index:02d}"
        else:
            label = video.name
        entry = {"clip": label, "status": "failed"}

        legacy_dir = legacy_out / f"clip_{index:02d}"
        tasks_dir = tasks_out / f"clip_{index:02d}"
        legacy_dir.mkdir(parents=True, exist_ok=True)
        tasks_dir.mkdir(parents=True, exist_ok=True)

        legacy_result = el.process_video(
            video, legacy_dir, f"clip_{index:02d}", None, "val", legacy_versions,
        )
        if legacy_result["status"] != "ok":
            entry["error"] = legacy_result.get("error")
            clips.append(entry)
            failed += 1
            continue

        legacy_npz = legacy_dir / f"{video.stem}.npz"
        try:
            legacy_keypoints, legacy_mask, _ = el.read_npz(legacy_npz)
        except Exception as exc:
            entry["error"] = f"legacy read failed: {type(exc).__name__}: {exc}"
            clips.append(entry)
            failed += 1
            continue

        tasks_result = process_tasks_video(video, args.tasks_model, args.max_frames)
        if tasks_result["status"] != "ok":
            entry["error"] = tasks_result.get("error")
            clips.append(entry)
            failed += 1
            continue

        task_keypoints = tasks_result["keypoints"]
        task_mask = tasks_result["mask"]
        if args.max_frames is not None:
            legacy_keypoints = legacy_keypoints[:args.max_frames]
            legacy_mask = legacy_mask[:args.max_frames]

        legacy_frames_decoded = int(legacy_keypoints.shape[0])
        tasks_frames_decoded = int(task_keypoints.shape[0])
        paired_frames = min(legacy_frames_decoded, tasks_frames_decoded)
        legacy_keypoints = legacy_keypoints[:paired_frames]
        legacy_mask = legacy_mask[:paired_frames]
        task_keypoints = task_keypoints[:paired_frames]
        task_mask = task_mask[:paired_frames]

        task_meta = {
            "video": label,
            "split": "val",
            "frame_count": paired_frames,
            "frame_count_reported": tasks_result["source"]["frame_count_reported"],
            "width": tasks_result["source"]["width"],
            "height": tasks_result["source"]["height"],
            "layout_name": TASKS_LAYOUT,
            "missing_fill": "zeros, mask=0; no interpolation",
            "versions": tasks_versions,
        }
        el.write_npz(tasks_dir / f"{video.stem}.npz", task_keypoints, task_mask, task_meta)

        if paired_frames == 0:
            entry["error"] = "no paired frames"
            clips.append(entry)
            failed += 1
            continue

        raw = compare_raw_clip(legacy_keypoints, legacy_mask, task_keypoints, task_mask)
        legacy_features = tb.clip_features(legacy_keypoints, legacy_mask)
        tasks_features = tb.clip_features(task_keypoints, task_mask)
        _, feature_stats = feature_vector_difference(legacy_features, tasks_features)

        lr = None
        if model is not None:
            legacy_scores = tb.predict_proba(model, legacy_features[None, :])[0]
            tasks_scores = tb.predict_proba(model, tasks_features[None, :])[0]
            legacy_index = int(legacy_scores.argmax())
            tasks_index = int(tasks_scores.argmax())
            lr = {
                "legacy_scores": [float(v) for v in legacy_scores],
                "tasks_scores": [float(v) for v in tasks_scores],
                "legacy_predicted_class": model["classes"][legacy_index],
                "tasks_predicted_class": model["classes"][tasks_index],
                "agreement": legacy_index == tasks_index,
                "max_score_abs_difference": float(np.max(np.abs(legacy_scores - tasks_scores))),
            }

        width = tasks_result["source"]["width"]
        height = tasks_result["source"]["height"]
        entry.update({
            "status": "ok",
            "frames": paired_frames,
            "legacy_frames_decoded": legacy_frames_decoded,
            "tasks_frames_decoded": tasks_frames_decoded,
            "source_resolution": f"{width}x{height}",
            "aspect_ratio_test": aspect_ratio_status(width, height),
            "raw": raw,
            "feature_vector": feature_stats,
            "lr": lr,
        })
        clips.append(entry)

    document = {
        "schema": "signbridge-sb76-extractor-comparison/1",
        "environment": environment,
        "clips": clips,
        "succeeded": sum(c["status"] == "ok" for c in clips),
        "failed": failed,
        "measurement_scope": "detector/preprocessing compatibility; no retraining or Tasks migration",
    }
    write_results(report_out, document)
    print(json.dumps(document, indent=2, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
