"""Hand landmark overlay for one local video and its SB-50 .npz (Jira SB-61).

Draws the MediaPipe Holistic hand landmarks stored by ``extract_landmarks.py``
(SB-50) onto the matching video frames. Every run writes into its own new run
directory ``<out>/<clip stem>/<run id>/``:

- an upscaled, annotated MP4 at the source FPS,
- a contact sheet PNG and one PNG per selected frame,
- optionally, for ``--verify-frames``, a raw-vs-overlay PNG per frame and the
  wrist coordinates and masks at frames i-1, i, i+1 (printed and saved as JSON),
- a run record JSON listing the checks, warnings and every file of the run.

Alignment is by frame index only: ``keypoints[i]`` is drawn on the i-th decoded
frame. Timestamps are only used for the on-frame label (t = i / source_fps).
A hand is drawn only when its mask value is 1; zero-filled hands (mask 0) are
never drawn. Fuller missing-hand handling is out of scope here (SB-66).

Before anything is created, every destination of the run is resolved
(symlinks followed) and the run is refused if any of them lies inside a git
working tree without being gitignored there.

The pure helpers (layout offsets, pixel conversion, checks, config, output
guard) need only numpy and the standard library. OpenCV is imported inside the
rendering functions.

Usage:
    python ml/eval/visualize_landmarks.py --video VIDEO.mp4 \
        --landmarks VIDEO.npz --out OUT_DIR [--scale 4] \
        [--frames 8 10 13 ...] [--draw both] [--verify-frames 10 18] \
        [--grid-cols 4] [--allow-frame-mismatch] [--run-id ID] \
        [--config overlay.json]
"""

import argparse
import datetime as dt
import json
import platform
import re
import secrets
import subprocess
import sys
from pathlib import Path

import numpy as np

from extract_landmarks import read_npz
from landmark_layout import HAND_CONNECTIONS, HAND_WRIST

EXPECTED_LAYOUT = "legacy_holistic_543"
HAND_GROUPS = ("left_hand", "right_hand")
DRAW_MODES = ("landmarks", "bbox", "both")
DEFAULT_SCALE = 4
DEFAULT_GRID_COLS = 4
DEFAULT_SHEET_FRAMES = 8
BBOX_PAD_PX = 3  # bounding-box padding in source-video pixels (before upscaling)

# Clip stems and run ids become directory names: letters, digits, '.', '_'
# and '-' only, starting with a letter or digit, and never containing "..".
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

# BGR colours. MediaPipe's left_hand / right_hand naming is kept as stored.
HAND_COLORS = {"left_hand": (0, 165, 255),    # orange
               "right_hand": (255, 191, 0)}   # blue
HAND_LABELS = {"left_hand": "left_hand", "right_hand": "right_hand"}

CONFIG_PATH_KEYS = ("video", "landmarks", "out")
CONFIG_KEYS = CONFIG_PATH_KEYS + ("scale", "frames", "draw", "verify_frames",
                                  "grid_cols", "allow_frame_mismatch", "run_id")
DEFAULTS = {"scale": DEFAULT_SCALE, "frames": None, "draw": "both",
            "verify_frames": None, "grid_cols": DEFAULT_GRID_COLS,
            "allow_frame_mismatch": False, "run_id": None}


class OverlayError(Exception):
    """Input problem that stops the run with a clear message (exit code 1)."""


# --------------------------------------------------------------------------
# Pure helpers (numpy only)
# --------------------------------------------------------------------------

def group_slices(meta):
    """{group: (start, stop, landmarks, fields)} computed from meta.

    Offsets follow ``meta["concat_order"]`` and the per-group ``landmarks`` and
    ``fields`` counts in ``meta["groups"]``; nothing is hardcoded.
    """
    try:
        order = meta["concat_order"]
        groups = meta["groups"]
    except KeyError as exc:
        raise OverlayError(f"landmark meta has no {exc.args[0]!r} field") from None
    slices, offset = {}, 0
    for name in order:
        g = groups[name]
        landmarks, fields = int(g["landmarks"]), len(g["fields"])
        values = landmarks * fields
        if "values" in g and int(g["values"]) != values:
            raise OverlayError(f"meta groups.{name}: values={g['values']} but "
                               f"landmarks x fields = {values}")
        slices[name] = (offset, offset + values, landmarks, fields)
        offset += values
    if "vector_size" in meta and int(meta["vector_size"]) != offset:
        raise OverlayError(f"meta vector_size={meta['vector_size']} but groups sum to {offset}")
    return slices


def mask_column(meta, name):
    """Column of ``name`` in the mask array, from ``meta["mask_order"]``."""
    order = meta.get("mask_order") or meta.get("concat_order")
    if not order or name not in order:
        raise OverlayError(f"group {name!r} not in meta mask_order {order}")
    return order.index(name)


def group_points(row, slices, name):
    """One frame's landmarks of ``name`` as an array [landmarks, fields]."""
    start, stop, landmarks, fields = slices[name]
    return np.asarray(row[start:stop], dtype=np.float32).reshape(landmarks, fields)


def to_pixels(points, width, height, scale=1.0):
    """Normalized MediaPipe x, y (0-1) -> pixel x, y in a width x height frame
    upscaled by ``scale``. Returns float64 [N, 2]; rounding happens at draw time."""
    pts = np.asarray(points, dtype=np.float64)
    return np.stack([pts[:, 0] * width * scale, pts[:, 1] * height * scale], axis=1)


def hand_bbox(pixels, pad, img_w, img_h):
    """(x0, y0, x1, y1) int box around pixel points, padded and clamped to the image."""
    x0, y0 = np.floor(pixels.min(axis=0) - pad)
    x1, y1 = np.ceil(pixels.max(axis=0) + pad)
    return (int(max(0, x0)), int(max(0, y0)),
            int(min(img_w - 1, x1)), int(min(img_h - 1, y1)))


def present_hands(mask_row, meta):
    """Hand groups whose mask value is 1 in this frame (MediaPipe naming)."""
    return [name for name in HAND_GROUPS if int(mask_row[mask_column(meta, name)]) == 1]


def frame_label(index, fps, hands):
    """Corner text lines: frame index, time in seconds and the drawn hands."""
    t = index / fps if fps else 0.0
    return [f"frame {index}  t={t:.3f}s",
            "hands: " + (", ".join(hands) if hands else "none")]


def check_layout(meta):
    name = meta.get("layout_name")
    if name != EXPECTED_LAYOUT:
        raise OverlayError(f"layout_name is {name!r}, expected {EXPECTED_LAYOUT!r}; "
                           "this tool only reads SB-50 legacy Holistic files")


def check_video_name(meta, video_path):
    """Warning text if the .npz was made from a different file name, else None."""
    stored = meta.get("video")
    actual = Path(video_path).name
    if stored != actual:
        return f"video name in .npz meta is {stored!r} but --video is {actual!r}"
    return None


def check_frame_counts(decoded, meta, rows):
    """List of mismatch messages between decoded frames, meta and keypoint rows."""
    problems = []
    meta_count = meta.get("frame_count")
    if meta_count is not None and int(meta_count) != decoded:
        problems.append(f"video decoded {decoded} frames but meta frame_count is {meta_count}")
    if rows != decoded:
        problems.append(f"video decoded {decoded} frames but .npz has {rows} keypoint rows")
    return problems


def default_sheet_frames(n, count=DEFAULT_SHEET_FRAMES):
    """Evenly spaced frame indices across [0, n-1] when --frames is not given."""
    if n <= 0:
        return []
    return sorted({int(round(v)) for v in np.linspace(0, n - 1, min(count, n))})


def check_frame_indices(indices, n_drawn, option):
    """Every index must be a frame that is actually drawn: 0 <= i < n_drawn."""
    bad = [i for i in indices if i < 0 or i >= n_drawn]
    if bad:
        raise OverlayError(f"{option} {bad} out of range; only frames 0..{n_drawn - 1} "
                           f"are drawn in this run")


def wrist_record(keypoints, mask, meta, slices, index, width, height, scale):
    """Wrist position and mask of each hand at one frame."""
    rec = {"frame": index, "t_s": round(index / meta["source_fps"], 3)
           if meta.get("source_fps") else None}
    for name in HAND_GROUPS:
        m = int(mask[index, mask_column(meta, name)])
        xy = group_points(keypoints[index], slices, name)[HAND_WRIST, :2]
        px = to_pixels(xy[None, :], width, height)[0]
        entry = {"mask": m, "norm_xy": [round(float(v), 4) for v in xy],
                 "px": [round(float(v), 1) for v in px],
                 "px_scaled": [round(float(v) * scale, 1) for v in px]}
        if m == 0:
            entry["note"] = "mask 0: zero-filled, not drawn"
        rec[name] = entry
    return rec


def wrist_neighbourhood(keypoints, mask, meta, slices, index, n_drawn, width, height, scale):
    """Wrist records for frames index-1, index, index+1, clipped to the drawn
    frames [0, n_drawn - 1]. A frame that was not drawn is never reported."""
    return [wrist_record(keypoints, mask, meta, slices, j, width, height, scale)
            for j in (index - 1, index, index + 1) if 0 <= j < n_drawn]


def format_wrist_table(records, centre, scale):
    lines = [f"  {'frame':>6}  {'right_hand wrist':<44}  left_hand wrist"]
    for rec in records:
        cells = []
        for name in ("right_hand", "left_hand"):
            e = rec[name]
            if e["mask"]:
                cells.append(f"mask=1 y={e['norm_xy'][1]:.3f} px=({e['px'][0]:.1f},{e['px'][1]:.1f})"
                             f" x{scale}=({e['px_scaled'][0]:.0f},{e['px_scaled'][1]:.0f})")
            else:
                cells.append("mask=0 (not drawn)")
        marker = "*" if rec["frame"] == centre else " "
        lines.append(f" {marker}{rec['frame']:>6}  {cells[0]:<44}  {cells[1]}")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _check_config_value(key, value):
    """Raise OverlayError unless ``value`` has the exact JSON type ``key`` needs."""
    if key in CONFIG_PATH_KEYS:
        ok, want = isinstance(value, str) and value.strip() != "", "a non-empty string path"
    elif key in ("scale", "grid_cols"):
        ok, want = _is_int(value) and value >= 1, "a positive integer"
    elif key in ("frames", "verify_frames"):
        ok = (isinstance(value, list) and len(value) > 0
              and all(_is_int(v) and v >= 0 for v in value))
        want = "a non-empty list of non-negative integers"
    elif key == "draw":
        ok, want = value in DRAW_MODES and isinstance(value, str), f"one of {list(DRAW_MODES)}"
    elif key == "allow_frame_mismatch":
        ok, want = isinstance(value, bool), "a JSON boolean (true or false, without quotes)"
    elif key == "run_id":
        ok, want = isinstance(value, str) and is_safe_name(value), \
            "a string of letters, digits, '.', '_' or '-'"
    else:  # pragma: no cover - keys are checked before
        ok, want = False, "a known key"
    if not ok:
        raise OverlayError(f"config key {key!r} must be {want}, got {json.dumps(value)}")


def load_config(path):
    """Read and strictly validate a JSON config.

    Unknown keys and values of the wrong JSON type are errors. Relative paths
    are resolved against the config file's folder.
    """
    path = Path(path)
    with path.open(encoding="utf-8") as fh:
        cfg = json.load(fh)
    if not isinstance(cfg, dict):
        raise OverlayError(f"config {path} must be a JSON object")
    unknown = sorted(set(cfg) - set(CONFIG_KEYS))
    if unknown:
        raise OverlayError(f"config {path}: unknown keys {unknown}; allowed: {list(CONFIG_KEYS)}")
    for key, value in cfg.items():
        _check_config_value(key, value)
    for key in CONFIG_PATH_KEYS:
        if key in cfg:
            p = Path(cfg[key]).expanduser()
            cfg[key] = p if p.is_absolute() else (path.parent / p).resolve()
    return cfg


def merge_settings(args, cfg=None):
    """Command line wins over the config file, which wins over the defaults."""
    cfg = cfg or {}
    out = {}
    for key in CONFIG_KEYS:
        cli = getattr(args, key, None)
        if key == "allow_frame_mismatch":
            cli = True if cli else None
        if cli is not None:
            out[key] = cli
        elif key in cfg:
            out[key] = cfg[key]
        else:
            out[key] = DEFAULTS.get(key)
    missing = [k for k in CONFIG_PATH_KEYS if not out.get(k)]
    if missing:
        raise OverlayError("missing required setting(s): "
                           + ", ".join("--" + k for k in missing)
                           + " (give them on the command line or in --config)")
    for key in CONFIG_PATH_KEYS:
        out[key] = Path(out[key])
    if out["draw"] not in DRAW_MODES:
        raise OverlayError(f"draw must be one of {DRAW_MODES}, got {out['draw']!r}")
    if int(out["scale"]) < 1:
        raise OverlayError("scale must be >= 1")
    if int(out["grid_cols"]) < 1:
        raise OverlayError("grid_cols must be >= 1")
    out["scale"] = int(out["scale"])
    out["grid_cols"] = int(out["grid_cols"])
    for key in ("frames", "verify_frames"):
        if out[key] is not None:
            out[key] = [int(v) for v in out[key]]
    out["allow_frame_mismatch"] = bool(out["allow_frame_mismatch"])
    return out


# --------------------------------------------------------------------------
# Output destinations and the repository guard
# --------------------------------------------------------------------------

def is_safe_name(name):
    return bool(SAFE_NAME.match(name)) and ".." not in name


def validate_name(name, what):
    if not is_safe_name(name):
        raise OverlayError(f"{what} {name!r} is not allowed: use only letters, digits, "
                           "'.', '_' and '-', start with a letter or digit, and no '..'")
    return name


def new_run_id():
    """UTC timestamp plus a short random suffix, e.g. 20261209T101530Z-3f9a1c."""
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{secrets.token_hex(3)}"


def plan_outputs(out_root, stem, run_id, sheet_frames, verify_frames):
    """Every directory and file this run will create, before anything is written.

    Returns (run_dir, dirs, files) where ``files`` maps an artifact name to a
    path (or a list of paths for frame and verify PNGs).
    """
    run_dir = Path(out_root) / stem / run_id
    dirs = [Path(out_root), Path(out_root) / stem, run_dir]
    files = {"overlay_mp4": run_dir / f"{stem}_overlay.mp4"}
    if sheet_frames:
        dirs.append(run_dir / "frames")
        files["contact_sheet"] = run_dir / f"{stem}_contact_sheet.png"
        files["frame_pngs"] = [run_dir / "frames" / f"{stem}_frame_{i:03d}.png"
                               for i in sheet_frames]
    if verify_frames:
        files["verify_pngs"] = [run_dir / f"{stem}_verify_frame_{i:03d}.png"
                                for i in verify_frames]
        files["verify_json"] = run_dir / f"{stem}_verify.json"
    files["run_json"] = run_dir / f"{stem}_run.json"
    return run_dir, dirs, files


def planned_destinations(dirs, files):
    """[(path, is_dir)] for every planned directory and file."""
    dests = [(d, True) for d in dirs]
    for value in files.values():
        for p in (value if isinstance(value, list) else [value]):
            dests.append((p, False))
    return dests


def resolve_destination(path):
    """Absolute path with symlinks followed and '..' removed.

    The nearest existing ancestor is resolved by the OS (following symlinks);
    the parts below it do not exist yet, so they are appended lexically.
    """
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = Path.cwd() / p
    tail, cur = [], p
    while not (cur.exists() or cur.is_symlink()) and cur.parent != cur:
        tail.append(cur.name)
        cur = cur.parent
    base = cur.resolve()
    for part in reversed(tail):
        if part == "..":
            base = base.parent
        elif part not in ("", "."):
            base = base / part
    return base


def _nearest_existing_dir(path):
    cur = Path(path)
    while not cur.is_dir() and cur.parent != cur:
        cur = cur.parent
    return cur


def git_checkout_root(path):
    """Top folder of the git working tree containing ``path``, or None.

    Asks git from the nearest existing ancestor. If git is not installed or
    fails, falls back to looking for a ``.git`` entry, so any checkout is found.
    """
    start = _nearest_existing_dir(path)
    try:
        res = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=False)
    except (FileNotFoundError, OSError):
        res = None
    if res is not None and res.returncode == 0 and res.stdout.strip():
        return Path(res.stdout.strip()).resolve()
    for candidate in [start, *start.parents]:
        if (candidate / ".git").exists():
            return candidate.resolve()
    return None


def git_ignores(root, path, is_dir):
    """True only if git confirms that ``path`` is ignored in checkout ``root``."""
    rel = Path(path).relative_to(root).as_posix()
    if rel in ("", "."):
        return False
    if is_dir:
        rel += "/"
    try:
        res = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", "--", rel],
                             capture_output=True, check=False)
    except (FileNotFoundError, OSError):
        return False  # cannot confirm -> not ignored (conservative)
    return res.returncode == 0


def unsafe_destinations(destinations):
    """[(resolved path, checkout root)] for destinations inside a git working
    tree that git does not report as ignored."""
    unsafe = []
    for path, is_dir in destinations:
        resolved = resolve_destination(path)
        root = git_checkout_root(resolved)
        if root is not None and not git_ignores(root, resolved, is_dir):
            unsafe.append((resolved, root))
    return unsafe


# --------------------------------------------------------------------------
# Rendering (OpenCV)
# --------------------------------------------------------------------------

def read_video(path):
    """Decode every frame. Returns (frames [BGR], fps, width, height).

    Sign clips are a few seconds long, so all frames are held in memory.
    """
    import cv2

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise OverlayError(f"could not open video {path}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    cap.release()
    if not frames:
        raise OverlayError(f"no frames decoded from {path}")
    return frames, fps, width, height


def upscale(frame, scale):
    import cv2

    if scale == 1:
        return frame.copy()
    h, w = frame.shape[:2]
    return cv2.resize(frame, (w * scale, h * scale), interpolation=cv2.INTER_CUBIC)


def _put_text_box(img, lines, origin, font_scale=0.5, color=(255, 255, 255),
                  bg=(0, 0, 0), alpha=0.6):
    """Text lines on a semi-transparent box; origin is the box's top-left corner."""
    import cv2

    font = cv2.FONT_HERSHEY_SIMPLEX
    sizes = [cv2.getTextSize(t, font, font_scale, 1) for t in lines]
    line_h = max(s[0][1] + s[1] for s in sizes) + 4
    box_w = max(s[0][0] for s in sizes) + 8
    box_h = line_h * len(lines) + 4
    x, y = origin
    h, w = img.shape[:2]
    x = max(0, min(x, w - box_w))
    y = max(0, min(y, h - box_h))
    roi = img[y:y + box_h, x:x + box_w]
    overlay = roi.copy()
    overlay[:] = bg
    cv2.addWeighted(overlay, alpha, roi, 1 - alpha, 0, dst=roi)
    for k, text in enumerate(lines):
        cv2.putText(img, text, (x + 4, y + (k + 1) * line_h - 2), font, font_scale,
                    color, 1, cv2.LINE_AA)


def draw_overlay(frame, kp_row, mask_row, meta, slices, scale, draw, index, fps):
    """Upscaled copy of ``frame`` with this frame's hand landmarks drawn.

    ``kp_row`` / ``mask_row`` must be row ``index`` of the .npz; only hands
    with mask 1 are drawn.
    """
    import cv2

    src_h, src_w = frame.shape[:2]
    img = upscale(frame, scale)
    out_h, out_w = img.shape[:2]
    hands = present_hands(mask_row, meta)
    radius = max(2, scale - 1)
    for name in hands:
        color = HAND_COLORS[name]
        px = to_pixels(group_points(kp_row, slices, name)[:, :2], src_w, src_h, scale)
        pts = [(int(round(x)), int(round(y))) for x, y in px]
        label_anchor = (pts[HAND_WRIST][0] + radius + 2, pts[HAND_WRIST][1])
        if draw in ("landmarks", "both"):
            for a, b in HAND_CONNECTIONS:
                cv2.line(img, pts[a], pts[b], color, max(1, scale // 2), cv2.LINE_AA)
            for k, p in enumerate(pts):
                cv2.circle(img, p, radius + (1 if k == HAND_WRIST else 0), color, -1, cv2.LINE_AA)
                cv2.circle(img, p, radius + (1 if k == HAND_WRIST else 0), (0, 0, 0), 1, cv2.LINE_AA)
        if draw in ("bbox", "both"):
            x0, y0, x1, y1 = hand_bbox(px, BBOX_PAD_PX * scale, out_w, out_h)
            cv2.rectangle(img, (x0, y0), (x1, y1), color, max(1, scale // 2))
            label_anchor = (x0, y0 - 18)
        _put_text_box(img, [HAND_LABELS[name]], label_anchor, font_scale=0.45,
                      color=color, alpha=0.7)
    _put_text_box(img, frame_label(index, fps, hands), (4, 4))
    return img


def _caption(img, text, height=26):
    """Image with a caption strip on top."""
    import cv2

    strip = np.full((height, img.shape[1], 3), 32, dtype=np.uint8)
    cv2.putText(strip, text, (6, height - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                (255, 255, 255), 1, cv2.LINE_AA)
    return np.vstack([strip, img])


def contact_sheet(tiles, cols, title=None):
    """Grid of (index, fps, image) tiles, each captioned with its frame number."""
    import cv2

    captioned = [_caption(img, f"frame {i}  (t={i / fps:.2f}s)" if fps else f"frame {i}")
                 for i, fps, img in tiles]
    h, w = captioned[0].shape[:2]
    rows = (len(captioned) + cols - 1) // cols
    gap = 6
    sheet = np.full((rows * h + (rows + 1) * gap, cols * w + (cols + 1) * gap, 3), 255, np.uint8)
    for k, img in enumerate(captioned):
        r, c = divmod(k, cols)
        y, x = gap + r * (h + gap), gap + c * (w + gap)
        sheet[y:y + h, x:x + w] = img
    if title:
        bar = np.full((34, sheet.shape[1], 3), 255, np.uint8)
        cv2.putText(bar, title, (gap, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 0), 1, cv2.LINE_AA)
        sheet = np.vstack([bar, sheet])
    return sheet


def verify_panel(raw_up, overlay, index, scale, records):
    """Raw (upscaled) frame next to the overlaid frame, with wrist values below."""
    import cv2

    left = _caption(raw_up, f"frame {index} raw (x{scale})")
    right = _caption(overlay, f"frame {index} overlay")
    gap = np.full((left.shape[0], 6, 3), 255, np.uint8)
    top = np.hstack([left, gap, right])
    lines = []
    for rec in records:
        parts = []
        for name in ("right_hand", "left_hand"):
            e = rec[name]
            parts.append(f"{name} wrist mask={e['mask']}" + (
                f" norm=({e['norm_xy'][0]:.3f},{e['norm_xy'][1]:.3f}) px=({e['px'][0]:.1f},{e['px'][1]:.1f})"
                if e["mask"] else " (not drawn)"))
        mark = ">" if rec["frame"] == index else " "
        lines.append(f"{mark} frame {rec['frame']:>3}: " + " | ".join(parts))
    line_h = 20
    text = np.full((line_h * len(lines) + 10, top.shape[1], 3), 255, np.uint8)
    for k, line in enumerate(lines):
        cv2.putText(text, line, (6, (k + 1) * line_h), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                    (0, 0, 0), 1, cv2.LINE_AA)
    return np.vstack([top, text])


def write_video(path, images, fps):
    import cv2

    h, w = images[0].shape[:2]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    if not writer.isOpened():
        raise OverlayError(f"could not open video writer for {path}")
    for img in images:
        writer.write(img)
    writer.release()


def write_png(path, img):
    import cv2

    if not cv2.imwrite(str(path), img):
        raise OverlayError(f"could not write {path}")


# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------

def warn(msg, warnings):
    warnings.append(msg)
    print(f"WARNING: {msg}", file=sys.stderr)


def run(settings):
    import cv2

    video, npz_path = Path(settings["video"]), Path(settings["landmarks"])
    out_root = Path(settings["out"])
    scale, draw = settings["scale"], settings["draw"]
    warnings = []

    if not npz_path.is_file():
        raise OverlayError(f"landmark file not found: {npz_path}")
    if not video.is_file():
        raise OverlayError(f"video not found: {video}")
    stem = validate_name(video.stem, "clip stem (from the video file name)")
    run_id = (validate_name(settings["run_id"], "--run-id") if settings.get("run_id")
              else new_run_id())

    keypoints, mask, meta = read_npz(npz_path)
    check_layout(meta)
    slices = group_slices(meta)
    if keypoints.ndim != 2 or keypoints.shape[1] != max(s[1] for s in slices.values()):
        raise OverlayError(f"keypoints shape {keypoints.shape} does not match the meta layout")
    if mask.shape[0] != keypoints.shape[0]:
        raise OverlayError(f"mask has {mask.shape[0]} rows but keypoints has {keypoints.shape[0]}")
    for name in HAND_GROUPS:
        if name not in slices:
            raise OverlayError(f"group {name!r} missing from meta concat_order")
        mask_column(meta, name)

    name_warning = check_video_name(meta, video)
    if name_warning:
        warn(name_warning, warnings)

    frames, video_fps, src_w, src_h = read_video(video)
    frames_decoded, landmark_rows = len(frames), int(keypoints.shape[0])
    problems = check_frame_counts(frames_decoded, meta, landmark_rows)
    if problems:
        if not settings["allow_frame_mismatch"]:
            raise OverlayError("frame count mismatch: " + "; ".join(problems)
                               + " (use --allow-frame-mismatch to draw the overlapping frames only)")
        for p in problems:
            warn(p + " (--allow-frame-mismatch: drawing overlapping frames only)", warnings)
    # Only frames that exist in both the video and the .npz are drawn; every
    # index used below (sheet, verify, neighbourhood) stays inside [0, n_drawn-1].
    n_drawn = min(frames_decoded, landmark_rows)

    fps = float(meta.get("source_fps") or video_fps or 25.0)
    if video_fps and abs(video_fps - fps) > 0.01:
        warn(f"video reports {video_fps} fps but meta source_fps is {fps}; using meta", warnings)
    width, height = int(meta.get("width") or src_w), int(meta.get("height") or src_h)
    if (width, height) != (src_w, src_h):
        warn(f"meta size {width}x{height} differs from video {src_w}x{src_h}; "
             "pixel conversion uses the decoded video size", warnings)
        width, height = src_w, src_h

    sheet_frames = (settings["frames"] if settings["frames"] is not None
                    else default_sheet_frames(n_drawn))
    check_frame_indices(sheet_frames, n_drawn, "--frames")
    verify_frames = settings["verify_frames"] or []
    check_frame_indices(verify_frames, n_drawn, "--verify-frames")

    # Plan and check every destination before creating anything.
    run_dir, dirs, files = plan_outputs(out_root, stem, run_id, sheet_frames, verify_frames)
    unsafe = unsafe_destinations(planned_destinations(dirs, files))
    if unsafe:
        print("ERROR: refusing to write video-derived files inside a git working tree "
              "(not gitignored there). Nothing was created. Offending destinations:",
              file=sys.stderr)
        for resolved, root in unsafe:
            print(f"  {resolved}  (checkout: {root})", file=sys.stderr)
        print("Use an output folder outside any checkout, or a gitignored one.", file=sys.stderr)
        return 2
    if run_dir.exists() or run_dir.is_symlink():
        raise OverlayError(f"run directory already exists: {run_dir}; "
                           "each run needs a new run directory (choose another --run-id)")

    run_dir.parent.mkdir(parents=True, exist_ok=True)
    try:
        run_dir.mkdir(exist_ok=False)
    except FileExistsError:
        raise OverlayError(f"run directory already exists: {run_dir}") from None
    if sheet_frames:
        (run_dir / "frames").mkdir(exist_ok=False)

    # Frame i of the decoded video gets row i of the .npz (index alignment).
    overlays = [draw_overlay(frames[i], keypoints[i], mask[i], meta, slices, scale, draw, i, fps)
                for i in range(n_drawn)]

    write_video(files["overlay_mp4"], overlays, fps)
    for i, p in zip(sheet_frames, files.get("frame_pngs", [])):
        write_png(p, overlays[i])
    if sheet_frames:
        sheet = contact_sheet([(i, fps, overlays[i]) for i in sheet_frames], settings["grid_cols"],
                              title=f"{video.name}  ({src_w}x{src_h} x{scale}, {fps:g} fps, draw={draw})")
        write_png(files["contact_sheet"], sheet)

    verification = []
    for i, p in zip(verify_frames, files.get("verify_pngs", [])):
        records = wrist_neighbourhood(keypoints, mask, meta, slices, i, n_drawn,
                                      width, height, scale)
        write_png(p, verify_panel(upscale(frames[i], scale), overlays[i], i, scale, records))
        verification.append({"frame": i, "png": p.name, "wrists": records})
        print(f"\nVerify frame {i} (t={i / fps:.3f}s), wrists at frames i-1, i, i+1 "
              f"(drawn frames 0..{n_drawn - 1}):")
        print(format_wrist_table(records, i, scale))
    if verification:
        with files["verify_json"].open("w", encoding="utf-8") as fh:
            json.dump({"video": video.name, "run_id": run_id, "scale": scale,
                       "n_drawn": n_drawn, "frames": verification}, fh, indent=2)

    def rel(p):
        return p.relative_to(run_dir).as_posix()

    artifacts = {k: ([rel(p) for p in v] if isinstance(v, list) else rel(v))
                 for k, v in files.items()}
    hand_frames = {name: int(mask[:n_drawn, mask_column(meta, name)].sum()) for name in HAND_GROUPS}
    record = {
        "command": " ".join([Path(sys.argv[0]).name] + sys.argv[1:]),
        "run_id": run_id, "run_dir": str(run_dir),
        "video": video.name, "landmarks": npz_path.name,
        "layout_name": meta.get("layout_name"),
        "frames_decoded": frames_decoded, "landmark_rows": landmark_rows,
        "meta_frame_count": meta.get("frame_count"), "n_drawn": n_drawn,
        "fps": fps, "source_size": [src_w, src_h], "scale": scale, "draw": draw,
        "sheet_frames": sheet_frames, "verify_frames": verify_frames,
        "frames_with_hand_drawn": hand_frames,
        "warnings": warnings,
        "artifacts": artifacts,
        "sb50_meta": {k: meta.get(k) for k in ("created_at", "holistic_settings", "versions")},
        "versions": {"python": platform.python_version(), "opencv": cv2.__version__,
                     "numpy": np.__version__},
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    with files["run_json"].open("w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, ensure_ascii=False)

    print(f"\n{video.name}: drew {n_drawn} frames "
          f"(left_hand in {hand_frames['left_hand']}, right_hand in {hand_frames['right_hand']}); "
          f"{len(warnings)} warning(s)")
    print(f"Run directory:  {run_dir}")
    print(f"Overlay video:  {files['overlay_mp4']}")
    if "contact_sheet" in files:
        print(f"Contact sheet:  {files['contact_sheet']}")
    for p in files.get("verify_pngs", []):
        print(f"Verify PNG:     {p}")
    print(f"Run record:     {files['run_json']}")
    return 0


def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        description="Draw SB-50 hand landmarks on the matching video frames (SB-61)")
    ap.add_argument("--config", help="JSON file with any of: " + ", ".join(CONFIG_KEYS)
                    + " (strict types; command-line values take precedence)")
    ap.add_argument("--video", help="source video file")
    ap.add_argument("--landmarks", help="SB-50 .npz file for the same video")
    ap.add_argument("--out", help="output root; each run writes to <out>/<video stem>/<run id>/")
    ap.add_argument("--scale", type=int, help=f"integer upscaling factor (default {DEFAULT_SCALE})")
    ap.add_argument("--frames", type=int, nargs="+",
                    help="frame indices for the PNGs and contact sheet "
                         f"(default {DEFAULT_SHEET_FRAMES} evenly spaced frames)")
    ap.add_argument("--draw", choices=DRAW_MODES, help="what to draw (default both)")
    ap.add_argument("--verify-frames", dest="verify_frames", type=int, nargs="+",
                    help="frames for the raw-vs-overlay check and wrist printout (e.g. 10 18)")
    ap.add_argument("--grid-cols", dest="grid_cols", type=int,
                    help=f"contact sheet columns (default {DEFAULT_GRID_COLS})")
    ap.add_argument("--allow-frame-mismatch", dest="allow_frame_mismatch", action="store_true",
                    help="warn instead of failing when video and .npz frame counts differ")
    ap.add_argument("--run-id", dest="run_id",
                    help="name of the new run directory (default: UTC timestamp + random suffix); "
                         "must not exist yet")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        cfg = load_config(args.config) if args.config else None
        settings = merge_settings(args, cfg)
        return run(settings)
    except (OverlayError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
