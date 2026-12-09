"""Deterministic synthetic fixture for the missing-hand demo (Jira SB-66).

Writes into a new (or empty) folder outside the repository:

- the video: missing_hand_fixture.mp4 (mp4v, the SB-61 codec) or, where mp4v
  cannot be read back, missing_hand_fixture.avi (MJPG). 20 frames, 160x120,
  25 fps. Each visible hand is painted as a simple light hand shape at the
  position stored in the .npz; a missing hand is not painted.
- missing_hand_fixture.npz: the exact SB-50 layout (legacy_holistic_543, same
  meta fields and mask_order). Missing hands are zeros with mask 0; pose and
  face are zeros with mask 0.
- missing_hand_fixture_expected.json: the expected state, event and drawn flag
  per frame and hand, written from the hand-written specification FIXTURE
  below (not computed by the code under test).
- missing_hand_fixture_manifest.json: the video file actually written and its
  codec, the .npz and expected file names, the decoded frame count and
  versions. Use its ``video`` entry (also printed) as ``--video``; never
  assume the .mp4 name. ``load_manifest`` reads it.

Nothing is random, so two runs give the same .npz, expected file and frames.
After writing, the video is decoded again and its frame count must be 20; if
mp4v cannot be read back, MJPG .avi is used instead and recorded.

Usage:
    python ml/eval/make_missing_hand_fixture.py --out <SB66_OUT_DIR>/fixture
"""

import argparse
import json
import platform
import sys
from pathlib import Path

import numpy as np

import extract_landmarks as el
import hand_states as hs
import visualize_landmarks as vl
from landmark_layout import HAND_CONNECTIONS

STEM = "missing_hand_fixture"
MANIFEST_FORMAT = "sb66-fixture-manifest/1"
MANIFEST_KEYS = ("format", "fixture", "video", "codec", "npz", "expected", "frames_written",
                 "frames_decoded", "size", "fps", "versions")
CODECS = {"mp4v": ".mp4", "MJPG": ".avi"}  # codec -> file suffix, in the order tried
WIDTH, HEIGHT, FPS = 160, 120, 25.0
CREATED_AT = "2026-12-09T00:00:00+00:00"  # fixed, so the .npz is reproducible
BACKGROUND = (60, 48, 40)                 # BGR
SKIN = (170, 190, 215)                    # BGR, light hand shape in the video

# Hand shape: 21 landmark offsets in source pixels around the hand centre,
# MediaPipe order (0 wrist; 1-4 thumb, 5-8 index, 9-12 middle, 13-16 ring,
# 17-20 pinky). The left hand uses the mirrored shape.
HAND_SHAPE = np.array([
    (0, 12),
    (-5, 8), (-8, 4), (-10, 0), (-11, -3),
    (-4, 0), (-5, -5), (-5, -9), (-5, -13),
    (0, -1), (0, -6), (0, -10), (0, -14),
    (4, 0), (5, -5), (5, -9), (5, -12),
    (8, 2), (9, -2), (10, -5), (10, -8),
], dtype=np.float64)

# The fixture specification. One row per frame:
#   frame, left_hand centre or None (missing), right_hand centre or None,
#   expected left_hand label, expected right_hand label
# A label is the event on event frames, otherwise the state (as on the
# overlay label). Centres are source pixels in the 160x120 frame.
# After every gap the hand comes back at least 20 px away from where it was
# last seen, so any carried-forward drawing would be visible and detected.
FIXTURE = [
    (0,  None,       None,       "missing",         "missing"),          # both missing at the start
    (1,  None,       None,       "missing",         "missing"),
    (2,  (120, 60),  (40, 60),   "first_detection", "first_detection"),  # both first detected
    (3,  (118, 60),  (42, 60),   "visible",         "visible"),
    (4,  None,       (44, 60),   "lost",            "visible"),          # left missing, right visible
    (5,  None,       (46, 60),   "missing",         "visible"),
    (6,  (95, 40),   (48, 60),   "restored",        "visible"),          # left back 31 px away
    (7,  None,       None,       "lost",            "lost"),             # both missing
    (8,  None,       None,       "missing",         "missing"),
    (9,  (125, 85),  (40, 30),   "restored",        "restored"),         # both restored, moved
    (10, (123, 85),  (42, 32),   "visible",         "visible"),
    (11, (121, 85),  None,       "visible",         "lost"),             # single-frame right gap
    (12, (119, 85),  (70, 80),   "visible",         "restored"),
    (13, (100, 82),  None,       "visible",         "lost"),             # right missing, left visible
    (14, (72, 80),   None,       "visible",         "missing"),          # left inside right's last box
    (15, (100, 82),  None,       "visible",         "missing"),
    (16, (120, 60),  (40, 85),   "visible",         "restored"),
    (17, None,       (42, 85),   "lost",            "visible"),          # single-frame left gap
    (18, (95, 35),   (44, 85),   "restored",        "visible"),
    (19, None,       None,       "lost",            "lost"),             # both missing at the last frame
]
N_FRAMES = len(FIXTURE)


def label_to_state_event(label):
    if label in (hs.LOST,):
        return hs.MISSING, label
    if label in (hs.RESTORED, hs.FIRST_DETECTION):
        return hs.VISIBLE, label
    if label in (hs.VISIBLE, hs.MISSING):
        return label, ""
    raise ValueError(f"unknown label {label!r}")


def hand_points(hand, centre):
    """21 source-pixel points of one hand around ``centre``."""
    shape = HAND_SHAPE.copy()
    if hand == "left_hand":
        shape[:, 0] *= -1
    return shape + np.asarray(centre, dtype=np.float64)


def build_arrays():
    """(keypoints [T,1662] float32, mask [T,4] uint8, meta) from FIXTURE."""
    slices = vl.group_slices(el.build_meta(
        video="x", sample_id="x", class_id=None, split="fixture", source_fps=FPS,
        frame_count=N_FRAMES, frame_count_reported=N_FRAMES, width=WIDTH, height=HEIGHT,
        versions={}, created_at=CREATED_AT))
    keypoints = np.zeros((N_FRAMES, el.VECTOR_SIZE), np.float32)
    mask = np.zeros((N_FRAMES, len(el.GROUP_NAMES)), np.uint8)
    for frame, left, right, _, _ in FIXTURE:
        for hand, centre in (("left_hand", left), ("right_hand", right)):
            if centre is None:
                continue  # zeros, mask 0 (SB-50 missing_fill)
            pts = hand_points(hand, centre)
            xyz = np.column_stack([pts[:, 0] / WIDTH, pts[:, 1] / HEIGHT, np.zeros(21)])
            start, stop, _, _ = slices[hand]
            keypoints[frame, start:stop] = xyz.reshape(-1)
            mask[frame, el.GROUP_NAMES.index(hand)] = 1
    meta = el.build_meta(
        video=f"{STEM}.mp4", sample_id=STEM, class_id=None, split="fixture", source_fps=FPS,
        frame_count=N_FRAMES, frame_count_reported=N_FRAMES, width=WIDTH, height=HEIGHT,
        versions={"fixture": "SB-66 make_missing_hand_fixture.py v1"}, created_at=CREATED_AT)
    return keypoints, mask, meta


def expected_doc(video_name):
    masks = {"left_hand": [0 if row[1] is None else 1 for row in FIXTURE],
             "right_hand": [0 if row[2] is None else 1 for row in FIXTURE]}
    events = {"left_hand": [label_to_state_event(row[3]) for row in FIXTURE],
              "right_hand": [label_to_state_event(row[4]) for row in FIXTURE]}
    return hs.expected_document(video_name, hs.expected_rows(masks, events),
                                "SB-66 fixture specification (make_missing_hand_fixture.py)")


def render_frames():
    """BGR frames of the synthetic video."""
    import cv2

    frames = []
    for frame, left, right, _, _ in FIXTURE:
        img = np.full((HEIGHT, WIDTH, 3), BACKGROUND, np.uint8)
        for hand, centre in (("left_hand", left), ("right_hand", right)):
            if centre is None:
                continue
            pts = [tuple(int(round(v)) for v in p) for p in hand_points(hand, centre)]
            palm = np.array([pts[i] for i in (0, 1, 5, 9, 13, 17)], np.int32)
            cv2.fillConvexPoly(img, palm, SKIN)
            for a, b in HAND_CONNECTIONS:
                cv2.line(img, pts[a], pts[b], SKIN, 2)
        cv2.putText(img, str(frame), (WIDTH - 22, HEIGHT - 6), cv2.FONT_HERSHEY_SIMPLEX,
                    0.4, (200, 200, 200), 1)
        frames.append(img)
    return frames


def write_and_check_video(path, frames, fourcc):
    """Write ``frames`` and decode them again. Returns the decoded frame count."""
    import cv2

    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*fourcc), FPS, (WIDTH, HEIGHT))
    if not writer.isOpened():
        return 0
    for img in frames:
        writer.write(img)
    writer.release()
    cap = cv2.VideoCapture(str(path))
    count = 0
    while cap.isOpened() and cap.read()[0]:
        count += 1
    cap.release()
    return count


def planned_files(out_dir):
    return {"video_mp4": out_dir / f"{STEM}.mp4", "video_avi": out_dir / f"{STEM}.avi",
            "npz": out_dir / f"{STEM}.npz", "expected": out_dir / f"{STEM}_expected.json",
            "manifest": out_dir / f"{STEM}_manifest.json"}


def load_manifest(out_dir):
    """The fixture's manifest with full paths: {video, codec, npz, expected, ...}.

    ``video`` is the file the generator actually wrote (.mp4 or .avi).
    """
    out_dir = Path(out_dir)
    path = planned_files(out_dir)["manifest"]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise vl.OverlayError(f"fixture manifest not found: {path} "
                              "(run make_missing_hand_fixture.py first)") from None
    if not isinstance(doc, dict) or set(doc) != set(MANIFEST_KEYS) \
            or doc["format"] != MANIFEST_FORMAT:
        raise vl.OverlayError(f"{path} is not a {MANIFEST_FORMAT} manifest")
    if doc["codec"] not in CODECS or Path(doc["video"]).suffix != CODECS[doc["codec"]]:
        raise vl.OverlayError(f"{path}: codec {doc['codec']!r} does not match video "
                              f"{doc['video']!r}")
    for key in ("video", "npz", "expected"):
        if Path(doc[key]).name != doc[key]:
            raise vl.OverlayError(f"{path}: {key} must be a file name in the fixture folder")
    return dict(doc, video=out_dir / doc["video"], npz=out_dir / doc["npz"],
                expected=out_dir / doc["expected"])


def generate(out_dir):
    """Write the fixture into ``out_dir``. Returns 0, or 2 if refused by the guard."""
    import cv2

    out_dir = Path(out_dir)
    files = planned_files(out_dir)
    dests = [(p, True) for p in [*reversed(out_dir.parents), out_dir] if not p.exists()]
    dests += [(p, False) for p in files.values()]
    unsafe = vl.unsafe_destinations(dests)
    if unsafe:
        print("ERROR: refusing to write the fixture inside a git working tree "
              "(not gitignored there). Nothing was created.", file=sys.stderr)
        for resolved, root in unsafe:
            print(f"  {resolved}  (checkout: {root})", file=sys.stderr)
        return 2
    if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
        raise vl.OverlayError(f"{out_dir} already exists and is not an empty folder; "
                              "use a new folder for the fixture")
    out_dir.mkdir(parents=True, exist_ok=True)

    frames = render_frames()
    video, codec = files["video_mp4"], "mp4v"
    decoded = write_and_check_video(video, frames, "mp4v")
    if decoded != N_FRAMES:
        # Fallback documented in SB-66: MJPG in .avi decodes everywhere OpenCV runs.
        if video.exists():
            video.unlink()  # this run's own unreadable file
        video, codec = files["video_avi"], "MJPG"
        decoded = write_and_check_video(video, frames, "MJPG")
        if decoded != N_FRAMES:
            raise vl.OverlayError(f"fixture video decodes to {decoded} frames, expected {N_FRAMES}")

    keypoints, mask, meta = build_arrays()
    meta["video"] = video.name
    el.write_npz(files["npz"], keypoints, mask, meta)
    with files["expected"].open("x", encoding="utf-8") as fh:
        json.dump(expected_doc(video.name), fh, indent=2)
    manifest = {"format": MANIFEST_FORMAT, "fixture": STEM, "video": video.name, "codec": codec,
                "npz": files["npz"].name, "expected": files["expected"].name,
                "frames_written": N_FRAMES, "frames_decoded": decoded,
                "size": [WIDTH, HEIGHT], "fps": FPS,
                "versions": {"python": platform.python_version(), "opencv": cv2.__version__,
                             "numpy": np.__version__}}
    with files["manifest"].open("x", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)

    n_events = sum(1 for row in FIXTURE for label in row[3:] if label in hs.EVENTS)
    print(f"fixture: {N_FRAMES} frames ({WIDTH}x{HEIGHT}, {FPS:g} fps, {codec}), "
          f"decoded {decoded}/{N_FRAMES}; {n_events} expected events")
    print(f"Video (pass as --video): {video}")
    print(f"Landmarks: {files['npz']}")
    print(f"Expected:  {files['expected']}")
    print(f"Manifest:  {files['manifest']}")
    return 0


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Write the SB-66 missing-hand fixture")
    ap.add_argument("--out", required=True,
                    help="new or empty folder outside the repository (or gitignored)")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        return generate(args.out)
    except (vl.OverlayError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
