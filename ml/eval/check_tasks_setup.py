"""Setup check for the Python MediaPipe Tasks HolisticLandmarker (Jira SB-83).

Checks that the Tasks environment (ml/eval/requirements-tasks.txt) can load
the SB-57 model bundle and run it on one video in VIDEO mode. It is a setup
check only, not an extractor: it prints counts, never landmark values, and
writes nothing. The extraction comparison belongs to SB-76.

    python ml/eval/check_tasks_setup.py --model holistic_landmarker.task --video VIDEO \
        [--max-frames N]

The model's SHA-256 is compared with the SB-57 value. The result structure
is inspected in the installed package; it is not assumed to have the same
nesting as the JavaScript result.
"""

import argparse
import dataclasses
import hashlib
import sys
from pathlib import Path

SB57_SHA256 = "e2dab61191e2dcd0a15f943d8e3ed1dce13c82dfa597b9dd39f562975a50c3f8"
SB57_BYTES = 13_683_609
GROUPS = ("pose_landmarks", "face_landmarks", "left_hand_landmarks", "right_hand_landmarks")


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def shape_of(value):
    """Describe a result field without reading coordinates: (nesting, landmark count)."""
    if value is None:
        return "none", 0
    if isinstance(value, (list, tuple)):
        if not value:
            return "empty list", 0
        if isinstance(value[0], (list, tuple)):
            return f"list of {len(value)} list(s)", len(value[0])
        return "flat list", len(value)
    return type(value).__name__, 0


def next_timestamp(frame_index, fps, previous):
    """Timestamp in ms from the frame index; strictly increasing even with a bad FPS."""
    ts = int(round(frame_index * 1000.0 / fps)) if fps and fps > 0 else frame_index * 33
    return max(ts, previous + 1)


def run(a):
    model = Path(a.model)
    if not model.is_file():
        print(f"model not found: {model}", file=sys.stderr)
        return 2
    digest, size = file_sha256(model), model.stat().st_size
    if digest == SB57_SHA256 and size == SB57_BYTES:
        print(f"model: SB-57 bundle (sha256 {digest}, {size} bytes)")
    else:
        print(f"WARNING: model differs from SB-57: sha256 {digest}, {size} bytes "
              f"(expected {SB57_SHA256}, {SB57_BYTES} bytes)")

    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    print(f"mediapipe {mp.__version__}  opencv {cv2.__version__}  "
          f"legacy mp.solutions present: {hasattr(mp, 'solutions')}")
    cap = cv2.VideoCapture(str(a.video))
    if not cap.isOpened():
        print("could not open video", file=sys.stderr)
        return 2
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    options = vision.HolisticLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(model)),
        running_mode=vision.RunningMode.VIDEO)

    frames, ts = 0, -1
    found = {g: 0 for g in GROUPS}
    counts = {g: set() for g in GROUPS}
    nesting = {g: set() for g in GROUPS}
    fields = None
    with vision.HolisticLandmarker.create_from_options(options) as landmarker:
        while a.max_frames is None or frames < a.max_frames:
            ok, bgr = cap.read()
            if not ok:
                break
            ts = next_timestamp(frames, fps, ts)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
            result = landmarker.detect_for_video(image, ts)
            if fields is None:
                fields = ([f.name for f in dataclasses.fields(result)] if dataclasses.is_dataclass(result)
                          else sorted(k for k in vars(result) if not k.startswith("_")))
            for g in GROUPS:
                kind, n = shape_of(getattr(result, g, None))
                nesting[g].add(kind)
                if n:
                    found[g] += 1
                    counts[g].add(n)
            frames += 1
    cap.release()

    print(f"result type: {type(result).__name__ if frames else '-'}; fields: {fields}")
    print(f"frames processed: {frames} (VIDEO mode, strictly increasing timestamps, last {ts} ms)")
    for g in GROUPS:
        print(f"  {g}: found in {found[g]}/{frames} frames; landmarks per detection {sorted(counts[g])}; "
              f"structure {sorted(nesting[g])}")
    total = sum(max(counts[g]) for g in GROUPS if counts[g])
    print(f"landmarks when every group is found: {total} (a count, not evidence of equivalence with legacy 543)")
    return 0 if frames else 1


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--model", required=True, help="holistic_landmarker.task (SB-57 bundle)")
    p.add_argument("--video", required=True, help="one local video")
    p.add_argument("--max-frames", type=int, help="stop after N frames (default: whole video)")
    return p.parse_args(argv)


if __name__ == "__main__":
    sys.exit(run(parse_args()))
