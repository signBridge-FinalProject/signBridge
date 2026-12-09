"""SB-61 checks for the hand landmark overlay, using synthetic data only.

A small .npz and a few-frame video are generated inside pytest's tmp_path; no
real video or dataset file is used or added to the repository, and nothing is
written inside the real checkout. OpenCV is imported inside the tests that need
it, so this module can be collected without importing cv2 (the SB-50 tests
check that it was not imported). Paths are built with pathlib so the tests
behave the same on Windows and macOS.
Run from the repository root:  python -m pytest ml/eval/tests -v
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extract_landmarks as el  # noqa: E402
import visualize_landmarks as vl  # noqa: E402
from landmark_layout import GROUPS, HAND_CONNECTIONS  # noqa: E402

W, H = 160, 120          # synthetic video size
N_FRAMES = 6
SQUARE = 10              # white square side, source pixels
RUN = "r1"               # fixed run id used by most tests
HAND_BGR = np.array(vl.HAND_COLORS["right_hand"])
LEFT_BGR = np.array(vl.HAND_COLORS["left_hand"])

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def square_centre(i):
    """Centre of the white square in frame i: moves right and down each frame."""
    return 20 + 22 * i, 15 + 16 * i


def make_meta(name="synthetic.mp4", frames=N_FRAMES, **over):
    meta = el.build_meta(video=name, sample_id=Path(name).stem, class_id=None, split="dev",
                         source_fps=25.0, frame_count=frames, frame_count_reported=frames,
                         width=W, height=H, versions={"python": "test"},
                         created_at="2026-12-08T00:00:00+00:00")
    meta.update(over)
    return meta


def make_landmarks(rows=N_FRAMES, left_present=False):
    """Right hand (all 21 points) on the square centre of frame i, in row i."""
    kp = np.zeros((rows, el.VECTOR_SIZE), np.float32)
    mask = np.zeros((rows, 4), np.uint8)
    mask[:, 0:2] = 1
    for i in range(rows):
        cx, cy = square_centre(i)
        kp[i, 1599:1662] = np.tile([cx / W, cy / H, 0.0], 21)
        mask[i, 3] = 1
        if left_present:
            kp[i, 1536:1599] = np.tile([0.9, 0.9, 0.0], 21)
            mask[i, 2] = 1
    return kp, mask


@pytest.fixture
def cv2():
    return pytest.importorskip("cv2")


def write_video(cv2, path, frames=N_FRAMES):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 25.0, (W, H))
    assert writer.isOpened()
    for i in range(frames):
        img = np.zeros((H, W, 3), np.uint8)
        cx, cy = square_centre(i)
        img[cy - SQUARE // 2: cy + SQUARE // 2, cx - SQUARE // 2: cx + SQUARE // 2] = 255
        writer.write(img)
    writer.release()


@pytest.fixture
def clip(tmp_path, cv2):
    src = tmp_path / "src"
    src.mkdir()
    video = src / "synthetic.mp4"
    write_video(cv2, video)
    kp, mask = make_landmarks()
    npz = src / "synthetic.npz"
    el.write_npz(npz, kp, mask, make_meta())
    return video, npz, kp, mask


def mismatch_clip(tmp_path, cv2, frames, rows):
    """Video with ``frames`` frames and an .npz with ``rows`` rows."""
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    video = src / "synthetic.mp4"
    write_video(cv2, video, frames=frames)
    kp, mask = make_landmarks(rows=rows)
    npz = src / "synthetic.npz"
    el.write_npz(npz, kp, mask, make_meta(frames=rows))
    return video, npz


def run_cli(*args):
    return vl.main([str(a) for a in args])


def run_dir(out, run_id=RUN):
    return out / "synthetic" / run_id


def colour_pixels(img, bgr, tol=40):
    return np.all(np.abs(img.astype(int) - bgr) <= tol, axis=2)


def snapshot(root):
    """{relative posix path: (mtime_ns, size, sha256 or None)} for everything under root."""
    state = {}
    for d, dirs, files in os.walk(root):
        for name in dirs + files:
            p = Path(d) / name
            st = p.lstat()
            digest = (hashlib.sha256(p.read_bytes()).hexdigest()
                      if p.is_file() and not p.is_symlink() else None)
            state[p.relative_to(root).as_posix()] = (st.st_mtime_ns, st.st_size, digest)
    return state


def git_init(path):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True, capture_output=True)
    return path


def make_dir_symlink(link, target):
    try:
        os.symlink(target, link, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"cannot create directory symlinks on this platform/account: {exc}")


# --- layout offsets -------------------------------------------------------

def test_offsets_computed_from_meta():
    s = vl.group_slices(make_meta())
    assert s["pose"] == (0, 132, 33, 4)
    assert s["face"] == (132, 1536, 468, 3)
    assert s["left_hand"] == (1536, 1599, 21, 3)
    assert s["right_hand"] == (1599, 1662, 21, 3)


def test_offsets_follow_a_different_concat_order_and_group_sizes():
    groups = {"right_hand": {"landmarks": 21, "fields": ["x", "y", "z"], "values": 63},
              "left_hand": {"landmarks": 21, "fields": ["x", "y", "z"], "values": 63},
              "pose": {"landmarks": 2, "fields": ["x", "y"], "values": 4}}
    meta = {"concat_order": ["right_hand", "pose", "left_hand"], "groups": groups,
            "mask_order": ["left_hand", "right_hand", "pose"], "vector_size": 130}
    s = vl.group_slices(meta)
    assert s["right_hand"] == (0, 63, 21, 3)
    assert s["pose"] == (63, 67, 2, 2)
    assert s["left_hand"] == (67, 130, 21, 3)
    assert vl.mask_column(meta, "left_hand") == 0
    assert vl.mask_column(meta, "right_hand") == 1


def test_inconsistent_meta_sizes_rejected():
    meta = make_meta()
    meta["vector_size"] = 1000
    with pytest.raises(vl.OverlayError, match="vector_size"):
        vl.group_slices(meta)
    meta = make_meta()
    meta["groups"]["face"]["values"] = 5
    with pytest.raises(vl.OverlayError, match="face"):
        vl.group_slices(meta)


def test_group_points_reads_the_right_block():
    kp, _ = make_landmarks(rows=1)
    s = vl.group_slices(make_meta())
    pts = vl.group_points(kp[0], s, "right_hand")
    assert pts.shape == (21, 3)
    cx, cy = square_centre(0)
    assert np.allclose(pts[0, :2], [cx / W, cy / H])
    assert np.all(vl.group_points(kp[0], s, "left_hand") == 0)


# --- pixel conversion -------------------------------------------------------

def test_normalized_to_pixel_conversion():
    # Synthetic values only (no landmark values from a real clip).
    pts = np.array([[0.0, 0.0, 0.1], [1.0, 1.0, 0.0], [0.5, 0.25, 0.0], [0.2, 0.6, 0.0]])
    assert np.allclose(vl.to_pixels(pts, 162, 108),
                       [[0, 0], [162, 108], [81, 27], [32.4, 64.8]])
    assert np.allclose(vl.to_pixels(pts, 162, 108, scale=4),
                       [[0, 0], [648, 432], [324, 108], [129.6, 259.2]])


def test_bbox_is_padded_and_clamped():
    px = np.array([[10.0, 20.0], [30.0, 25.0]])
    assert vl.hand_bbox(px, 3, 100, 100) == (7, 17, 33, 28)
    assert vl.hand_bbox(np.array([[1.0, 1.0], [99.0, 99.0]]), 5, 100, 100) == (0, 0, 99, 99)


def test_hand_connections_constant():
    assert len(HAND_CONNECTIONS) == 21
    assert {p for edge in HAND_CONNECTIONS for p in edge} == set(range(21))


# --- startup checks ---------------------------------------------------------

def test_layout_name_must_match():
    vl.check_layout(make_meta())
    with pytest.raises(vl.OverlayError, match="legacy_holistic_543"):
        vl.check_layout(make_meta(layout_name="tasks_holistic_553"))


def test_frame_count_mismatch_detected():
    meta = make_meta(frames=6)
    assert vl.check_frame_counts(6, meta, 6) == []
    problems = vl.check_frame_counts(7, meta, 6)
    assert len(problems) == 2
    assert "meta frame_count is 6" in problems[0] and "6 keypoint rows" in problems[1]
    assert len(vl.check_frame_counts(6, meta, 5)) == 1


def test_video_name_check(tmp_path):
    assert vl.check_video_name(make_meta("a.mp4"), tmp_path / "a.mp4") is None
    assert "b.mp4" in vl.check_video_name(make_meta("a.mp4"), tmp_path / "b.mp4")


def test_present_hands_uses_the_mask_not_the_coordinates():
    meta = make_meta()
    assert vl.present_hands(np.array([1, 1, 0, 1]), meta) == ["right_hand"]
    assert vl.present_hands(np.array([1, 1, 1, 0]), meta) == ["left_hand"]
    assert vl.present_hands(np.array([1, 1, 0, 0]), meta) == []
    assert vl.frame_label(10, 25.0, []) == ["frame 10  t=0.400s", "hands: none"]


def test_wrist_neighbourhood_reports_i_minus_1_to_i_plus_1():
    kp, mask = make_landmarks()
    meta = make_meta()
    s = vl.group_slices(meta)
    recs = vl.wrist_neighbourhood(kp, mask, meta, s, 2, N_FRAMES, W, H, 4)
    assert [r["frame"] for r in recs] == [1, 2, 3]
    for r in recs:
        cx, cy = square_centre(r["frame"])
        assert r["right_hand"]["mask"] == 1
        assert r["right_hand"]["px"] == pytest.approx([cx, cy], abs=0.05)
        assert r["right_hand"]["px_scaled"] == pytest.approx([4 * cx, 4 * cy], abs=0.2)
        assert r["left_hand"]["mask"] == 0
    first = vl.wrist_neighbourhood(kp, mask, meta, s, 0, N_FRAMES, W, H, 4)
    assert [r["frame"] for r in first] == [0, 1]


# --- drawing and frame alignment (synthetic video) ----------------------------

def test_mask0_hand_is_not_drawn(cv2):
    meta = make_meta()
    s = vl.group_slices(meta)
    kp, mask = make_landmarks(rows=1, left_present=True)
    frame = np.zeros((H, W, 3), np.uint8)
    drawn = vl.draw_overlay(frame, kp[0], mask[0], meta, s, 2, "both", 0, 25.0)
    assert colour_pixels(drawn, LEFT_BGR).sum() > 0
    mask[0, 2] = 0  # same coordinates, but the mask says "not detected"
    drawn = vl.draw_overlay(frame, kp[0], mask[0], meta, s, 2, "both", 0, 25.0)
    assert colour_pixels(drawn, LEFT_BGR).sum() == 0
    kp[0, 1536:1599] = 0  # zero-filled hand: nothing appears at (0, 0) either
    drawn = vl.draw_overlay(frame, kp[0], mask[0], meta, s, 2, "both", 0, 25.0)
    assert colour_pixels(drawn, LEFT_BGR).sum() == 0
    # SB-66: the label band sits above the frame, so the image grows by its height.
    assert drawn.shape == (vl.BAND_HEIGHT + 2 * H, 2 * W, 3)


def test_keypoints_i_are_drawn_on_frame_i(clip, tmp_path, monkeypatch, cv2):
    """End to end: in the PNG for frame i, the drawn hand sits on frame i's own
    square (not on the square of frame i-1 or i+1)."""
    video, npz, kp, _ = clip
    # Text boxes are drawn in the hand colour as well; leave them out so the
    # hand-coloured pixels are the landmarks only.
    monkeypatch.setattr(vl, "_put_text_box", lambda *a, **k: None)
    scale = 2
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--scale", scale,
                   "--draw", "landmarks", "--run-id", RUN, "--frames", *range(N_FRAMES)) == 0
    for i in range(N_FRAMES):
        img = cv2.imread(str(run_dir(out) / "frames" / f"synthetic_frame_{i:03d}.png"))
        assert img.shape == (vl.BAND_HEIGHT + H * scale, W * scale, 3)
        img = img[vl.BAND_HEIGHT:]  # frame area below the SB-66 label band
        ys, xs = np.nonzero(colour_pixels(img, HAND_BGR))
        assert len(xs) > 0
        drawn = np.array([xs.mean(), ys.mean()])
        expected = vl.to_pixels(kp[i, 1599:1602][None, :], W, H, scale)[0]
        assert np.allclose(drawn, expected, atol=1.5), (i, drawn, expected)
        for j in (i - 1, i + 1):
            if 0 <= j < N_FRAMES:
                other = np.array(square_centre(j)) * scale
                assert np.linalg.norm(drawn - other) > 20
        # The background under the drawing is frame i's own square.
        cx, cy = np.array(square_centre(i)) * scale
        assert img[cy, cx + SQUARE - 2].mean() > 180


def test_full_run_writes_outputs(clip, tmp_path, cv2):
    video, npz, _, _ = clip
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--run-id", RUN,
                   "--verify-frames", 2, 4) == 0
    d = run_dir(out)
    assert (d / "synthetic_overlay.mp4").is_file()
    assert (d / "synthetic_contact_sheet.png").is_file()
    assert (d / "synthetic_verify_frame_002.png").is_file()
    rec = json.loads((d / "synthetic_run.json").read_text(encoding="utf-8"))
    assert rec["n_drawn"] == N_FRAMES and rec["warnings"] == []
    assert rec["frames_with_hand_drawn"] == {"left_hand": 0, "right_hand": N_FRAMES}
    ver = json.loads((d / "synthetic_verify.json").read_text(encoding="utf-8"))
    assert [r["frame"] for r in ver["frames"][0]["wrists"]] == [1, 2, 3]
    cap = cv2.VideoCapture(str(d / "synthetic_overlay.mp4"))
    count = 0
    while cap.read()[0]:
        count += 1
    assert count == N_FRAMES
    assert cap.get(cv2.CAP_PROP_FPS) == pytest.approx(25.0)
    assert int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) == W * vl.DEFAULT_SCALE


def test_frame_count_mismatch_fails_unless_allowed(tmp_path, cv2, capsys):
    video, npz = mismatch_clip(tmp_path, cv2, frames=N_FRAMES, rows=N_FRAMES - 1)
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out) == 1
    assert "frame count mismatch" in capsys.readouterr().err
    assert not out.exists()
    assert run_cli("--video", video, "--landmarks", npz, "--out", out,
                   "--run-id", RUN, "--allow-frame-mismatch") == 0
    rec = json.loads((run_dir(out) / "synthetic_run.json").read_text(encoding="utf-8"))
    assert rec["n_drawn"] == N_FRAMES - 1 and len(rec["warnings"]) == 2


def test_wrong_layout_and_name_mismatch(clip, tmp_path, capsys):
    video, _, kp, mask = clip
    bad = tmp_path / "bad.npz"
    el.write_npz(bad, kp, mask, make_meta(layout_name="other"))
    assert run_cli("--video", video, "--landmarks", bad, "--out", tmp_path / "o1") == 1
    assert "layout_name" in capsys.readouterr().err
    renamed = tmp_path / "renamed.npz"
    el.write_npz(renamed, kp, mask, make_meta("another_clip.mp4"))
    assert run_cli("--video", video, "--landmarks", renamed, "--out", tmp_path / "o2") == 0
    assert "another_clip.mp4" in capsys.readouterr().err


def test_out_of_range_frame_rejected(clip, tmp_path, capsys):
    video, npz, _, _ = clip
    assert run_cli("--video", video, "--landmarks", npz, "--out", tmp_path / "o",
                   "--verify-frames", N_FRAMES) == 1
    assert "out of range" in capsys.readouterr().err


def test_layout_groups_unchanged_by_sb61():
    assert [g[0] for g in GROUPS] == ["pose", "face", "left_hand", "right_hand"]


# --- review item 1: final output destinations ---------------------------------

@pytest.mark.parametrize("name", ["..", ".", "a..b", "-x", "a b", "a/b", "a\\b", "", "ä"])
def test_unsafe_names_rejected(name):
    with pytest.raises(vl.OverlayError, match="not allowed"):
        vl.validate_name(name, "clip stem")


def test_safe_names_accepted():
    for name in ("630-02_cr_0.1", "synthetic", "20261209T101530Z-3f9a1c"):
        assert vl.validate_name(name, "clip stem") == name


def test_clip_stem_with_dotdot_is_refused(clip, tmp_path, capsys):
    video, npz, _, _ = clip
    odd = video.with_name("x..y.mp4")
    shutil.copyfile(video, odd)
    out = tmp_path / "out"
    assert run_cli("--video", odd, "--landmarks", npz, "--out", out) == 1
    assert "not allowed" in capsys.readouterr().err
    assert not out.exists()


def test_planned_outputs_cover_every_file(tmp_path):
    events = [{"hand": "right_hand", "event": "restored", "frame": 2}]  # SB-66
    run_dir_, dirs, files = vl.plan_outputs(tmp_path / "out", "clip", "r1", [1, 2], [2],
                                            transition_events=events, expect=True)
    assert run_dir_ == tmp_path / "out" / "clip" / "r1"
    paths = [p for p, _ in vl.planned_destinations(dirs, files)]
    assert run_dir_ in paths and run_dir_ / "frames" in paths
    assert run_dir_ / "transitions" in paths
    names = {p.name for p in paths}
    assert {"clip_overlay.mp4", "clip_contact_sheet.png", "clip_frame_001.png",
            "clip_frame_002.png", "clip_verify_frame_002.png", "clip_verify.json",
            "clip_run.json", "clip_hand_states.csv", "clip_transitions.json",
            "clip_right_hand_restored_002.png", "clip_expected_vs_observed.md",
            "clip_expected_vs_observed.json"} <= names
    # Every file is inside the run directory.
    assert all(run_dir_ in p.parents for p, is_dir in vl.planned_destinations(dirs, files)
               if not is_dir)


def test_resolve_destination_removes_dotdot_and_follows_symlinks(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    assert vl.resolve_destination(tmp_path / "real" / "new" / ".." / "x" / "f.png") == \
        (real / "x" / "f.png").resolve()
    link = tmp_path / "link"
    make_dir_symlink(link, real)
    assert vl.resolve_destination(link / "a" / "b.png") == (real / "a" / "b.png").resolve()


@needs_git
def test_refused_when_final_destination_is_a_checkout(clip, tmp_path, capsys):
    """(a) --out is a plain folder, but <out>/<stem> is itself a git checkout."""
    video, npz, _, _ = clip
    out = tmp_path / "out"
    git_init(out / "synthetic")
    before = snapshot(tmp_path)
    assert run_cli("--video", video, "--landmarks", npz, "--out", out) == 2
    assert "inside a git working tree" in capsys.readouterr().err
    assert snapshot(tmp_path) == before  # (c) nothing created or changed


@needs_git
def test_refused_when_destination_is_a_symlink_into_a_checkout(clip, tmp_path, capsys):
    """(b) <out>/<stem> is a symlink that points into a checkout."""
    video, npz, _, _ = clip
    checkout = git_init(tmp_path / "checkout")
    (checkout / "data").mkdir()
    out = tmp_path / "out"
    out.mkdir()
    make_dir_symlink(out / "synthetic", checkout / "data")
    before = snapshot(tmp_path)
    assert run_cli("--video", video, "--landmarks", npz, "--out", out) == 2
    assert "inside a git working tree" in capsys.readouterr().err
    assert snapshot(tmp_path) == before  # (c)


@needs_git
def test_refused_when_out_root_inside_checkout(clip, tmp_path):
    video, npz, _, _ = clip
    checkout = git_init(tmp_path / "checkout")
    before = snapshot(tmp_path)
    assert run_cli("--video", video, "--landmarks", npz,
                   "--out", checkout / "not_ignored" / "deeper") == 2
    assert snapshot(tmp_path) == before  # (c)


@needs_git
def test_gitignored_destination_inside_checkout_is_allowed(clip, tmp_path):
    """(d) a destination that git reports as ignored is still allowed."""
    video, npz, _, _ = clip
    checkout = git_init(tmp_path / "checkout")
    (checkout / ".gitignore").write_text("overlay_out/\n", encoding="utf-8")
    out = checkout / "overlay_out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--run-id", RUN) == 0
    assert (run_dir(out) / "synthetic_overlay.mp4").is_file()


# --- review item 2: drawn frames only, one directory per run ------------------

def test_verification_never_reports_undrawn_frames(tmp_path, cv2, monkeypatch):
    """Reviewer case: 6 video frames, 7 rows, --allow-frame-mismatch, verify 5."""
    video, npz = mismatch_clip(tmp_path, cv2, frames=6, rows=7)
    panel_records = []
    original = vl.verify_panel

    def capture(raw_up, overlay, index, scale, records):
        panel_records.append([r["frame"] for r in records])
        return original(raw_up, overlay, index, scale, records)

    monkeypatch.setattr(vl, "verify_panel", capture)
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--run-id", RUN,
                   "--allow-frame-mismatch", "--verify-frames", 5) == 0
    assert panel_records == [[4, 5]]
    d = run_dir(out)
    ver = json.loads((d / "synthetic_verify.json").read_text(encoding="utf-8"))
    assert [r["frame"] for r in ver["frames"][0]["wrists"]] == [4, 5]
    assert ver["n_drawn"] == 6
    rec = json.loads((d / "synthetic_run.json").read_text(encoding="utf-8"))
    assert (rec["n_drawn"], rec["frames_decoded"], rec["landmark_rows"]) == (6, 6, 7)
    assert all(i <= 5 for i in rec["sheet_frames"] + rec["verify_frames"])


def test_verify_frame_beyond_drawn_frames_is_error(tmp_path, cv2, capsys):
    video, npz = mismatch_clip(tmp_path, cv2, frames=6, rows=7)
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out,
                   "--allow-frame-mismatch", "--verify-frames", 6) == 1
    err = capsys.readouterr().err
    assert "out of range" in err and "0..5" in err
    assert run_cli("--video", video, "--landmarks", npz, "--out", out,
                   "--allow-frame-mismatch", "--frames", 0, 6) == 1
    assert not out.exists()


def test_each_run_gets_its_own_directory(clip, tmp_path):
    video, npz, _, _ = clip
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--verify-frames", 2) == 0
    first_dirs = list((out / "synthetic").iterdir())
    assert len(first_dirs) == 1
    first = first_dirs[0]
    first_state = snapshot(first)
    assert any("verify" in k for k in first_state)

    assert run_cli("--video", video, "--landmarks", npz, "--out", out) == 0
    dirs = sorted((out / "synthetic").iterdir())
    assert len(dirs) == 2
    second = next(d for d in dirs if d != first)
    assert not any("verify" in p.name for p in second.rglob("*"))
    assert snapshot(first) == first_state  # first run untouched


def test_existing_run_directory_is_refused(clip, tmp_path, capsys):
    video, npz, _, _ = clip
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--run-id", RUN) == 0
    before = snapshot(tmp_path)
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--run-id", RUN) == 1
    assert "already exists" in capsys.readouterr().err
    assert snapshot(tmp_path) == before


def test_run_record_lists_every_artifact(clip, tmp_path):
    video, npz, _, _ = clip
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--run-id", RUN,
                   "--frames", 0, 3, "--verify-frames", 1, 4) == 0
    d = run_dir(out)
    rec = json.loads((d / "synthetic_run.json").read_text(encoding="utf-8"))
    listed = []
    for value in rec["artifacts"].values():
        listed.extend(value if isinstance(value, list) else [value])
    on_disk = [p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()]
    assert sorted(listed) == sorted(on_disk)
    assert Path(rec["run_dir"]) == d and rec["run_id"] == RUN


# --- review item 3: strict, portable configuration -----------------------------

def write_config(tmp_path, data):
    path = tmp_path / "cfg" / "overlay.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_config_paths_resolved_with_pathlib(tmp_path):
    absolute = (tmp_path / "abs" / "v.npz").resolve()
    cfg_path = write_config(tmp_path, {"video": "v.mp4", "landmarks": str(absolute),
                                       "out": "out", "scale": 3, "frames": [1, 2]})
    cfg = vl.load_config(cfg_path)
    assert Path(cfg["video"]) == (cfg_path.parent / "v.mp4").resolve()
    assert Path(cfg["landmarks"]) == absolute
    assert Path(cfg["out"]) == (cfg_path.parent / "out").resolve()
    s = vl.merge_settings(vl.parse_args(["--scale", "5"]), cfg)
    assert s["scale"] == 5 and s["frames"] == [1, 2] and s["draw"] == "both"
    assert s["allow_frame_mismatch"] is False
    assert Path(s["landmarks"]) == absolute


def test_unknown_config_key_and_missing_paths_rejected(tmp_path):
    with pytest.raises(vl.OverlayError, match="unknown keys"):
        vl.load_config(write_config(tmp_path, {"vidoe": "typo.mp4"}))
    with pytest.raises(vl.OverlayError, match="--video"):
        vl.merge_settings(vl.parse_args(["--out", str(tmp_path)]), None)


@pytest.mark.parametrize("value", ["false", "true", 0, 1, None, [], "no"])
def test_allow_frame_mismatch_must_be_a_json_boolean(tmp_path, value):
    with pytest.raises(vl.OverlayError, match="allow_frame_mismatch.*JSON boolean"):
        vl.load_config(write_config(tmp_path, {"allow_frame_mismatch": value}))


def test_boolean_false_keeps_override_off_and_true_turns_it_on(tmp_path):
    base = {"video": "v.mp4", "landmarks": "v.npz", "out": "out"}
    cfg = vl.load_config(write_config(tmp_path, dict(base, allow_frame_mismatch=False)))
    assert vl.merge_settings(vl.parse_args([]), cfg)["allow_frame_mismatch"] is False
    cfg = vl.load_config(write_config(tmp_path, dict(base, allow_frame_mismatch=True)))
    assert vl.merge_settings(vl.parse_args([]), cfg)["allow_frame_mismatch"] is True


def test_config_false_still_fails_on_mismatch(tmp_path, cv2, capsys):
    video, npz = mismatch_clip(tmp_path, cv2, frames=N_FRAMES, rows=N_FRAMES - 1)
    cfg = write_config(tmp_path, {"video": str(video), "landmarks": str(npz),
                                  "out": str(tmp_path / "out"), "allow_frame_mismatch": False})
    assert run_cli("--config", cfg) == 1
    assert "frame count mismatch" in capsys.readouterr().err
    cfg = write_config(tmp_path, {"video": str(video), "landmarks": str(npz),
                                  "out": str(tmp_path / "out"), "allow_frame_mismatch": True})
    assert run_cli("--config", cfg) == 0


@pytest.mark.parametrize("key,value", [
    ("scale", "4"), ("scale", 0), ("scale", -2), ("scale", 2.5), ("scale", True),
    ("grid_cols", "4"), ("grid_cols", 0),
    ("frames", 8), ("frames", "8 10"), ("frames", [8, "10"]), ("frames", [-1]),
    ("frames", [1.5]), ("frames", [True]), ("frames", []),
    ("verify_frames", "10"), ("verify_frames", [10, -18]), ("verify_frames", None),
    ("draw", "points"), ("draw", ["both"]), ("draw", None),
    ("video", 5), ("video", ""), ("landmarks", ["a.npz"]), ("out", None),
    ("run_id", "../x"), ("run_id", 7),
])
def test_each_config_key_rejects_a_wrong_type(tmp_path, key, value):
    with pytest.raises(vl.OverlayError, match=f"config key '{key}'"):
        vl.load_config(write_config(tmp_path, {key: value}))
