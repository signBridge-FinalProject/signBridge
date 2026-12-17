"""Paired legacy/Tasks landmark extraction comparison (Jira SB-76).

This module measures detector/preprocessing compatibility on identical local
video frames. It does not change the SB-72 feature contract or SB-64 model.
Private measurements, source videos and model assets must stay outside Git.
"""

import argparse
import datetime as dt
import hashlib
import json
import os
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
SB57_TASKS_SHA256 = "e2dab61191e2dcd0a15f943d8e3ed1dce13c82dfa597b9dd39f562975a50c3f8"
SB57_TASKS_BYTES = 13_683_609


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_tasks_model(path):
    model = Path(path)
    if not model.is_file():
        raise ValueError("SB-57 Tasks model bundle was not found")
    digest = file_sha256(model)
    size = model.stat().st_size
    if digest != SB57_TASKS_SHA256 or size != SB57_TASKS_BYTES:
        raise ValueError("Tasks model does not match the pinned SB-57 bundle")
    return {"sha256": digest, "bytes": size}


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
    pose_mask_a = np.asarray(mask_a, dtype=np.uint8)
    pose_mask_b = np.asarray(mask_b, dtype=np.uint8)
    if pose_mask_a.shape != (a.shape[0], 4) or pose_mask_b.shape != (b.shape[0], 4):
        raise ValueError("presence masks must have shape (T, 4)")
    paired_pose = pose_mask_a[:, 0].astype(bool) & pose_mask_b[:, 0].astype(bool)
    differences = {}
    differences["pose_11_16_xy"] = coordinate_stats(
        matched_xy_differences(pose_a[paired_pose], pose_b[paired_pose], indices=ARM_LANDMARKS))

    for name, sl in (("left_hand", slice(1536, 1599)), ("right_hand", slice(1599, 1662))):
        ha = a[:, sl].reshape(-1, 21, 3)
        hb = b[:, sl].reshape(-1, 21, 3)
        mask_col = 2 if name == "left_hand" else 3
        paired = np.ones(a.shape[0], dtype=bool)
        paired &= pose_mask_a[:, mask_col].astype(bool)
        paired &= pose_mask_b[:, mask_col].astype(bool)
        differences[name + "_xy_detected_in_both"] = coordinate_stats(
            matched_xy_differences(ha[paired], hb[paired]))

    raw_parts = [np.abs(
        pose_a[paired_pose][:, ARM_LANDMARKS, :] -
        pose_b[paired_pose][:, ARM_LANDMARKS, :]
    ).ravel()]
    for name, sl, mask_col in (
        ("left_hand", slice(1536, 1599), 2),
        ("right_hand", slice(1599, 1662), 3),
    ):
        paired = pose_mask_a[:, mask_col].astype(bool) & pose_mask_b[:, mask_col].astype(bool)
        hand_a = a[:, sl].reshape(-1, 21, 3)[paired]
        hand_b = b[:, sl].reshape(-1, 21, 3)[paired]
        raw_parts.append(np.abs(hand_a - hand_b).ravel())
    raw_values = np.concatenate(raw_parts)
    raw_values = raw_values[np.isfinite(raw_values)]
    differences["raw_matched_pose_hand_vector"] = coordinate_stats(
        raw_values)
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
        visibility = getattr(lm, "visibility", 1.0)
        if visibility is None:
            visibility = 1.0
        out.append([float(getattr(lm, "x", 0.0)), float(getattr(lm, "y", 0.0)),
                    float(getattr(lm, "z", 0.0)), float(visibility)])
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


def write_results(out, document):
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(document, indent=2, ensure_ascii=False), encoding="utf-8")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--worker", choices=("legacy", "tasks"), help=argparse.SUPPRESS)
    parser.add_argument("--worker-video", help=argparse.SUPPRESS)
    parser.add_argument("--worker-out", help=argparse.SUPPRESS)
    parser.add_argument("--videos", nargs="+", help="permitted local videos")
    parser.add_argument("--legacy-python", help="SB-83 legacy environment Python executable")
    parser.add_argument("--tasks-python", help="SB-83 Tasks environment Python executable")
    parser.add_argument("--tasks-model", help="private SB-57 .task bundle")
    parser.add_argument("--legacy-out", help="private legacy output folder")
    parser.add_argument("--tasks-out", help="private Tasks output folder")
    parser.add_argument("--report-out", help="private paired-report folder")
    parser.add_argument("--max-frames", type=int, help="limit paired frame count")
    parser.add_argument("--matched-1280x720", help="optional permitted 1280x720 clip for AC-2")
    parser.add_argument("--anonymise", action="store_true", help="omit video names from private report")
    parser.add_argument("--model", help="required private SB-64 runtime JSON for LR agreement")
    return parser.parse_args(argv)


def revision():
    import subprocess
    result = subprocess.run(
        ["git", "-C", str(HERE.parents[1]), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def revision_state():
    import subprocess
    commit = revision()
    status = subprocess.run(
        ["git", "-C", str(HERE.parents[1]), "status", "--porcelain"],
        capture_output=True, text=True, check=False,
    )
    return {"commit": commit, "working_tree_dirty": bool(status.stdout.strip())}


def run_worker(args):
    """Run one extractor worker inside its own pinned Python environment."""
    video = Path(args.worker_video)
    out = Path(args.worker_out)
    out.mkdir(parents=True, exist_ok=True)
    if args.worker == "legacy":
        sys.path.insert(0, str(HERE))
        import extract_landmarks as el
        import mediapipe as mp
        versions = el.library_versions()
        if not hasattr(mp, "solutions"):
            print("legacy worker interpreter does not expose mp.solutions", file=sys.stderr)
            return 2
        result = el.process_video(video, out, "private", None, "val", versions)
        if result["status"] != "ok":
            print("legacy extraction failed", file=sys.stderr)
            return 1
        keypoints, mask, meta = el.read_npz(out / f"{video.stem}.npz")
        (out / f"{video.stem}.npz").unlink()
        source = {"width": meta["width"], "height": meta["height"],
                  "frames": int(keypoints.shape[0]), "fps": meta["source_fps"]}
        has_legacy = True
    else:
        import mediapipe as mp
        versions = library_versions()
        if hasattr(mp, "solutions"):
            print("Tasks worker must use the SB-83 Tasks environment, not the legacy environment", file=sys.stderr)
            return 2
        result = process_tasks_video(video, args.tasks_model, args.max_frames)
        if result["status"] != "ok":
            print("Tasks extraction failed", file=sys.stderr)
            return 1
        keypoints, mask = result["keypoints"], result["mask"]
        source = result["source"]
        source["frames"] = int(keypoints.shape[0])
        has_legacy = False

    np.savez_compressed(out / "landmarks.npz", keypoints=keypoints, mask=mask)
    worker_record = {
        "role": args.worker,
        "status": "ok",
        "python_executable": sys.executable,
        "sys_prefix": sys.prefix,
        "versions": versions,
        "has_legacy_solutions": has_legacy,
        "git_revision": revision(),
        "source": source,
    }
    if args.worker == "tasks":
        worker_record["tasks_model_sha256"] = file_sha256(args.tasks_model)
        worker_record["tasks_model_bytes"] = Path(args.tasks_model).stat().st_size
    (out / "worker.json").write_text(json.dumps(worker_record, indent=2), encoding="utf-8")
    return 0


def run_extractor(python, role, video, out, model, max_frames):
    import subprocess
    command = [str(python), str(Path(__file__).resolve()), "--worker", role,
               "--worker-video", str(video), "--worker-out", str(out)]
    if role == "tasks":
        command.extend(("--tasks-model", str(model)))
    if max_frames is not None:
        command.extend(("--max-frames", str(max_frames)))
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    record_path = Path(out) / "worker.json"
    if result.returncode != 0 or not record_path.is_file():
        raise RuntimeError(f"{role} worker failed with exit code {result.returncode}")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    if record.get("role") != role or record.get("status") != "ok":
        raise RuntimeError(f"{role} worker returned invalid metadata")
    if (role == "legacy") != record.get("has_legacy_solutions"):
        raise RuntimeError(f"{role} worker ran in the wrong MediaPipe environment")
    with np.load(Path(out) / "landmarks.npz", allow_pickle=False) as data:
        return data["keypoints"], data["mask"], record


def check_new_directory(path):
    path = Path(path)
    if path.exists() and any(path.iterdir()):
        raise ValueError(f"output directory is not empty: {path}")
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_runtime_model(path):
    if not path:
        return None
    model = json.loads(Path(path).read_text(encoding="utf-8"))
    required = ("classes", "scaler_mean", "scaler_scale", "coef", "intercept")
    missing = [key for key in required if key not in model]
    if missing:
        raise ValueError(f"invalid runtime model: missing {missing}")
    return model


def compare_one_clip(args, tb, index, video, is_matched):
    if is_matched:
        label = "matched_1280x720"
    elif args.anonymise:
        label = f"clip_{index:02d}"
    else:
        label = Path(video).name
    legacy_dir = Path(args.legacy_out) / f"clip_{index:02d}"
    tasks_dir = Path(args.tasks_out) / f"clip_{index:02d}"
    legacy, legacy_mask, legacy_env = run_extractor(
        args.legacy_python, "legacy", video, legacy_dir, None, args.max_frames)
    tasks, tasks_mask, tasks_env = run_extractor(
        args.tasks_python, "tasks", video, tasks_dir, args.tasks_model, args.max_frames)
    validate_worker_pair(legacy_env, tasks_env)

    legacy_count, tasks_count = len(legacy), len(tasks)
    frames = min(legacy_count, tasks_count)
    if frames == 0:
        raise ValueError("extractors returned no paired frames")
    legacy, legacy_mask = legacy[:frames], legacy_mask[:frames]
    tasks, tasks_mask = tasks[:frames], tasks_mask[:frames]

    raw = compare_raw_clip(legacy, legacy_mask, tasks, tasks_mask)
    legacy_features = tb.clip_features(legacy, legacy_mask)
    tasks_features = tb.clip_features(tasks, tasks_mask)
    _, feature_stats = feature_vector_difference(legacy_features, tasks_features)
    model = load_runtime_model(args.model)
    lr = None
    if model is not None:
        legacy_scores = tb.predict_proba(model, legacy_features[None, :])[0]
        tasks_scores = tb.predict_proba(model, tasks_features[None, :])[0]
        legacy_index, tasks_index = int(legacy_scores.argmax()), int(tasks_scores.argmax())
        lr = {
            "legacy_scores": [float(v) for v in legacy_scores],
            "tasks_scores": [float(v) for v in tasks_scores],
            "legacy_predicted_class": model["classes"][legacy_index],
            "tasks_predicted_class": model["classes"][tasks_index],
            "agreement": legacy_index == tasks_index,
            "max_score_abs_difference": float(np.max(np.abs(legacy_scores - tasks_scores))),
        }

    source = tasks_env["source"]
    legacy_source = legacy_env["source"]
    if (source["width"], source["height"]) != (legacy_source["width"], legacy_source["height"]):
        raise ValueError("extractors decoded different source dimensions")
    if is_matched and (source["width"], source["height"]) != (1280, 720):
        raise ValueError("matched aspect-ratio input must be exactly 1280x720")
    legacy_public_env = {key: value for key, value in legacy_env.items() if key != "python_executable"}
    tasks_public_env = {key: value for key, value in tasks_env.items() if key != "python_executable"}
    return {
        "clip": label,
        "status": "ok",
        "frames_paired": frames,
        "legacy_frames_decoded": legacy_count,
        "tasks_frames_decoded": tasks_count,
        "source_resolution": f"{source['width']}x{source['height']}",
        "aspect_ratio_test": aspect_ratio_status(source["width"], source["height"]),
        "raw": raw,
        "feature_vector": feature_stats,
        "lr": lr,
        "extractor_environments": {"legacy": legacy_public_env, "tasks": tasks_public_env},
    }


def validate_worker_pair(legacy_env, tasks_env):
    if legacy_env.get("role") != "legacy" or tasks_env.get("role") != "tasks":
        raise ValueError("extractor worker roles are not a legacy/Tasks pair")
    legacy_prefix = legacy_env.get("sys_prefix")
    tasks_prefix = tasks_env.get("sys_prefix")
    if not legacy_prefix or not tasks_prefix:
        raise ValueError("extractor worker did not report its Python environment prefix")
    if os.path.normcase(os.path.abspath(legacy_prefix)) == os.path.normcase(os.path.abspath(tasks_prefix)):
        raise ValueError("both extractors ran in the same Python environment")
    if not legacy_env.get("has_legacy_solutions") or tasks_env.get("has_legacy_solutions"):
        raise ValueError("extractors did not run in their corresponding MediaPipe environments")
    legacy_versions = legacy_env.get("versions", {})
    tasks_versions = tasks_env.get("versions", {})
    if legacy_versions.get("mediapipe") not in ("0.10.9", "0.10.21"):
        raise ValueError("legacy interpreter is outside the SB-83 MediaPipe environments")
    if not legacy_versions.get("python", "").startswith("3.11."):
        raise ValueError("legacy interpreter is outside the SB-83 Python 3.11 environment")
    if tasks_env.get("versions", {}).get("mediapipe") != "1.3.0":
        raise ValueError("Tasks interpreter is not the SB-83 mediapipe 1.3.0 environment")
    if not tasks_versions.get("python", "").startswith("3.11."):
        raise ValueError("Tasks interpreter is outside the SB-83 Python 3.11 environment")


def prepare_comparison(args):
    sys.path.insert(0, str(HERE.parent / "train"))
    import extract_landmarks as el
    if not args.videos or not args.legacy_python or not args.tasks_python:
        raise ValueError("--videos, --legacy-python, and --tasks-python are required")
    if os.path.normcase(os.path.abspath(args.legacy_python)) == os.path.normcase(os.path.abspath(args.tasks_python)):
        raise ValueError("legacy and Tasks must use distinct Python executable paths")
    validate_tasks_model(args.tasks_model)
    if not args.model:
        raise ValueError("--model is required to measure LR agreement")

    output_args = (args.legacy_out, args.tasks_out, args.report_out)
    if any(not value for value in output_args):
        raise ValueError("--legacy-out, --tasks-out, and --report-out are required")
    out_paths = [(Path(path), True) for path in output_args]
    unsafe = el.unsafe_output_paths(out_paths)
    if unsafe:
        raise ValueError("refusing private output inside unignored repository path")
    check_new_directory(args.legacy_out)
    check_new_directory(args.tasks_out)
    report_out = check_new_directory(args.report_out)
    load_runtime_model(args.model)
    videos = list(args.videos)
    matched_video = args.matched_1280x720
    if matched_video:
        videos.append(matched_video)
    return report_out, videos, matched_video


def compare_videos(args, videos, matched_video):
    import train_baseline as tb
    clips = []
    for index, video in enumerate(videos, start=1):
        is_matched = bool(matched_video and index == len(videos))
        try:
            entry = compare_one_clip(args, tb, index, video, is_matched)
        except Exception as exc:
            if is_matched:
                label = "matched_1280x720"
            elif args.anonymise:
                label = f"clip_{index:02d}"
            else:
                label = Path(video).name
            message = type(exc).__name__ if args.anonymise else f"{type(exc).__name__}: {exc}"
            entry = {"clip": label, "status": "failed", "error": message}
        clips.append(entry)
    return clips


def aggregate_results(clips):
    successful = [clip for clip in clips if clip.get("status") == "ok"]
    metric_names = (
        "pose_11_16_xy",
        "left_hand_xy_detected_in_both",
        "right_hand_xy_detected_in_both",
        "raw_matched_pose_hand_vector",
    )
    metrics = {}
    for metric in metric_names:
        stats = [clip["raw"][metric] for clip in successful if metric in clip.get("raw", {})]
        means = [item["mean"] for item in stats if item["mean"] is not None]
        metrics[metric] = {
            "clips_with_values": len(means),
            "unweighted_mean_of_clip_means": float(np.mean(means)) if means else None,
            "maximum_clip_max": max((item["max"] for item in stats if item["max"] is not None), default=None),
            "total_values": sum(item["count"] for item in stats),
        }
    feature_stats = [clip["feature_vector"] for clip in successful]
    feature_means = [item["mean"] for item in feature_stats if item["mean"] is not None]
    coverage = {}
    for group in ("pose", "face", "left_hand", "right_hand"):
        values = [clip["raw"]["presence"][group] for clip in successful]
        coverage[group] = {
            "mean_clip_agreement_pct": float(np.mean([item["agreement_pct"] for item in values])) if values else None,
            "mean_legacy_coverage_pct": float(np.mean([item["a_coverage_pct"] for item in values])) if values else None,
            "mean_tasks_coverage_pct": float(np.mean([item["b_coverage_pct"] for item in values])) if values else None,
        }
    lr_values = [clip["lr"] for clip in successful if clip.get("lr") is not None]
    aspect_clips = [clip for clip in successful if clip.get("aspect_ratio_test") == "native_1280x720"]
    return {
        "successful_clips": len(successful),
        "native_1280x720_clips": len(aspect_clips),
        "coordinate_and_raw_vector_metrics": metrics,
        "feature_vector": {
            "clips_with_values": len(feature_means),
            "unweighted_mean_of_clip_means": float(np.mean(feature_means)) if feature_means else None,
            "maximum_clip_max": max((item["max"] for item in feature_stats if item["max"] is not None), default=None),
            "total_values": sum(item["count"] for item in feature_stats),
        },
        "coverage": coverage,
        "lr": {
            "clips_compared": len(lr_values),
            "agreements": sum(bool(item["agreement"]) for item in lr_values),
            "disagreements": sum(not bool(item["agreement"]) for item in lr_values),
            "agreement_pct": 100.0 * sum(bool(item["agreement"]) for item in lr_values) / len(lr_values) if lr_values else None,
            "maximum_score_abs_difference": max((item["max_score_abs_difference"] for item in lr_values), default=None),
        },
        "aggregation_note": "coordinate/feature means are unweighted means across successful clips; coverage is also averaged per clip",
    }


def build_report(args, clips):
    revision_details = revision_state()
    task_model = validate_tasks_model(args.tasks_model)
    return {
        "schema": "signbridge-sb76-extractor-comparison/2",
        "tested_revision": revision_details["commit"],
        "working_tree_dirty": revision_details["working_tree_dirty"],
        "comparison_driver": {"python": platform.python_version(), "numpy": np.__version__},
        "tasks_model": task_model,
        "clips": clips,
        "aggregate": aggregate_results(clips),
        "succeeded": sum(entry["status"] == "ok" for entry in clips),
        "failed": sum(entry["status"] != "ok" for entry in clips),
        "measurement_scope": "detector/preprocessing compatibility; unchanged SB-72 features; no retraining or migration mandate",
    }


def run_comparison(args):
    report_out, videos, matched_video = prepare_comparison(args)
    clips = compare_videos(args, videos, matched_video)
    document = build_report(args, clips)
    write_results(report_out, document)
    print(json.dumps(document, indent=2, ensure_ascii=False))
    return 1 if document["failed"] else 0


def main(argv=None):
    args = parse_args(argv)
    if args.worker:
        if not args.worker_video or not args.worker_out:
            print("worker mode requires video and output paths", file=sys.stderr)
            return 2
        return run_worker(args)
    try:
        return run_comparison(args)
    except Exception as exc:
        print(f"SB-76 comparison cannot start: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
