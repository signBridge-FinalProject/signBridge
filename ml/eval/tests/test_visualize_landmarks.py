"""SB-61 checks for the hand landmark overlay, using synthetic data only.

A small .npz and a few-frame video are generated inside pytest's tmp_path; no
real video or dataset file is used or added to the repository. OpenCV is
imported inside the tests that need it, so this module can be collected
without importing cv2 (the SB-50 tests check that it was not imported).
Run from the repository root:  python -m pytest ml/eval/tests -v
"""
import json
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
HAND_BGR = np.array(vl.HAND_COLORS["right_hand"])
LEFT_BGR = np.array(vl.HAND_COLORS["left_hand"])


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
    video = tmp_path / "synthetic.mp4"
    write_video(cv2, video)
    kp, mask = make_landmarks()
    npz = tmp_path / "synthetic.npz"
    el.write_npz(npz, kp, mask, make_meta())
    return video, npz, kp, mask


def run_cli(*args):
    return vl.main([str(a) for a in args])


def colour_pixels(img, bgr, tol=40):
    return np.all(np.abs(img.astype(int) - bgr) <= tol, axis=2)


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
    pts = np.array([[0.0, 0.0, 0.1], [1.0, 1.0, 0.0], [0.5, 0.25, 0.0], [0.314, 0.73, 0.0]])
    assert np.allclose(vl.to_pixels(pts, 162, 108),
                       [[0, 0], [162, 108], [81, 27], [0.314 * 162, 0.73 * 108]])
    assert np.allclose(vl.to_pixels(pts, 162, 108, scale=4),
                       [[0, 0], [648, 432], [324, 108], [0.314 * 648, 0.73 * 432]])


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


def test_video_name_check():
    assert vl.check_video_name(make_meta("a.mp4"), "/x/a.mp4") is None
    assert "b.mp4" in vl.check_video_name(make_meta("a.mp4"), "/x/b.mp4")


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
    recs = vl.wrist_neighbourhood(kp, mask, meta, s, 2, W, H, 4)
    assert [r["frame"] for r in recs] == [1, 2, 3]
    for r in recs:
        cx, cy = square_centre(r["frame"])
        assert r["right_hand"]["mask"] == 1
        assert r["right_hand"]["px"] == pytest.approx([cx, cy], abs=0.05)
        assert r["right_hand"]["px_scaled"] == pytest.approx([4 * cx, 4 * cy], abs=0.2)
        assert r["left_hand"]["mask"] == 0
    assert [r["frame"] for r in vl.wrist_neighbourhood(kp, mask, meta, s, 0, W, H, 4)] == [0, 1]


def test_config_merging(tmp_path):
    cfg_path = tmp_path / "cfg" / "overlay.json"
    cfg_path.parent.mkdir()
    cfg_path.write_text(json.dumps({"video": "v.mp4", "landmarks": "/abs/v.npz", "out": "out",
                                    "scale": 3, "frames": [1, 2]}))
    cfg = vl.load_config(cfg_path)
    assert cfg["video"] == str((cfg_path.parent / "v.mp4").resolve())
    assert cfg["landmarks"] == "/abs/v.npz"
    s = vl.merge_settings(vl.parse_args(["--scale", "5"]), cfg)
    assert s["scale"] == 5 and s["frames"] == [1, 2] and s["draw"] == "both"
    assert s["allow_frame_mismatch"] is False
    cfg_path.write_text(json.dumps({"vidoe": "typo.mp4"}))
    with pytest.raises(vl.OverlayError, match="unknown keys"):
        vl.load_config(cfg_path)
    with pytest.raises(vl.OverlayError, match="--video"):
        vl.merge_settings(vl.parse_args(["--out", "x"]), None)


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
    assert drawn.shape == (2 * H, 2 * W, 3)


def test_keypoints_i_are_drawn_on_frame_i(clip, tmp_path, monkeypatch):
    """End to end: in the PNG for frame i, the drawn hand sits on frame i's own
    square (not on the square of frame i-1 or i+1)."""
    video, npz, kp, _ = clip
    # Text boxes are drawn in the hand colour as well; leave them out so the
    # hand-coloured pixels are the landmarks only.
    monkeypatch.setattr(vl, "_put_text_box", lambda *a, **k: None)
    scale = 2
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--scale", scale,
                   "--draw", "landmarks", "--frames", *range(N_FRAMES)) == 0
    import cv2

    for i in range(N_FRAMES):
        img = cv2.imread(str(out / "synthetic" / "frames" / f"synthetic_frame_{i:03d}.png"))
        assert img.shape == (H * scale, W * scale, 3)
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


def test_full_run_writes_outputs(clip, tmp_path):
    video, npz, _, _ = clip
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out,
                   "--verify-frames", 2, 4) == 0
    d = out / "synthetic"
    assert (d / "synthetic_overlay.mp4").is_file()
    assert (d / "synthetic_contact_sheet.png").is_file()
    assert (d / "synthetic_verify_frame_002.png").is_file()
    rec = json.loads((d / "synthetic_run.json").read_text())
    assert rec["frames_drawn"] == N_FRAMES and rec["warnings"] == []
    assert rec["frames_with_hand_drawn"] == {"left_hand": 0, "right_hand": N_FRAMES}
    ver = json.loads((d / "synthetic_verify.json").read_text())
    assert [r["frame"] for r in ver["frames"][0]["wrists"]] == [1, 2, 3]
    import cv2

    cap = cv2.VideoCapture(str(d / "synthetic_overlay.mp4"))
    count = 0
    while cap.read()[0]:
        count += 1
    assert count == N_FRAMES
    assert cap.get(cv2.CAP_PROP_FPS) == pytest.approx(25.0)
    assert int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) == W * vl.DEFAULT_SCALE


def test_frame_count_mismatch_fails_unless_allowed(tmp_path, cv2, capsys):
    video = tmp_path / "synthetic.mp4"
    write_video(cv2, video, frames=N_FRAMES)
    kp, mask = make_landmarks(rows=N_FRAMES - 1)
    npz = tmp_path / "synthetic.npz"
    el.write_npz(npz, kp, mask, make_meta(frames=N_FRAMES - 1))
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out) == 1
    assert "frame count mismatch" in capsys.readouterr().err
    assert not (out / "synthetic").exists()
    assert run_cli("--video", video, "--landmarks", npz, "--out", out,
                   "--allow-frame-mismatch") == 0
    rec = json.loads((out / "synthetic" / "synthetic_run.json").read_text())
    assert rec["frames_drawn"] == N_FRAMES - 1 and len(rec["warnings"]) == 2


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
