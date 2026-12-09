"""SB-66 checks for missing hand detections, using synthetic data only.

The fixture from make_missing_hand_fixture.py and a few small clips are
generated inside pytest's tmp_path; no real video or dataset file is used, and
nothing is written inside the real checkout. Paths are built with pathlib from
tmp_path and compared as Path objects, so the tests behave the same on Windows
and macOS. Run from the repository root:  python -m pytest ml/eval/tests -v
"""
import csv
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
import hand_states as hs  # noqa: E402
import make_missing_hand_fixture as fx  # noqa: E402
import visualize_landmarks as vl  # noqa: E402

RUN = "r1"
SCALE = 2
W, H = 160, 120
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


@pytest.fixture
def cv2():
    return pytest.importorskip("cv2")


@pytest.fixture(scope="module")
def fixture_dir(tmp_path_factory):
    pytest.importorskip("cv2")
    out = tmp_path_factory.mktemp("sb66") / "fixture"
    assert fx.generate(out) == 0
    return out


def fixture_paths(d):
    """(video, npz, expected) as reported by the generator's manifest; the video
    may be .mp4 (mp4v) or .avi (MJPG fallback), so its name is never assumed."""
    m = fx.load_manifest(d)
    return m["video"], m["npz"], m["expected"]


def run_cli(*args):
    return vl.main([str(a) for a in args])


def run_fixture(fixture_dir, out, *extra):
    video, npz, expected = fixture_paths(fixture_dir)
    return run_cli("--video", video, "--landmarks", npz, "--out", out, "--run-id", RUN,
                   "--scale", SCALE, "--expect", expected, *extra)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def run_files(out, stem=fx.STEM):
    d = out / stem / RUN
    return {"dir": d,
            "csv": read_csv(d / f"{stem}_hand_states.csv"),
            "transitions": json.loads((d / f"{stem}_transitions.json").read_text(encoding="utf-8")),
            "run": json.loads((d / f"{stem}_run.json").read_text(encoding="utf-8"))}


def row(rows, frame, hand):
    return next(r for r in rows if int(r["frame"]) == frame and r["hand"] == hand)


def snapshot(root):
    state = {}
    for d, dirs, files in os.walk(root):
        for name in dirs + files:
            p = Path(d) / name
            st = p.lstat()
            state[p.relative_to(root).as_posix()] = (st.st_mtime_ns, st.st_size)
    return state


def small_clip(tmp_path, cv2, left, right, frames=None):
    """Clip whose hands follow per-frame centres (None = missing), fixture shape."""
    n = len(right)
    rows_ = len(left)
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    video = src / "clip.mp4"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 25.0, (W, H))
    for i in range(frames if frames is not None else n):
        img = np.full((H, W, 3), fx.BACKGROUND, np.uint8)
        writer.write(img)
    writer.release()
    kp = np.zeros((rows_, el.VECTOR_SIZE), np.float32)
    mask = np.zeros((rows_, 4), np.uint8)
    slices = vl.group_slices(make_meta(rows_))
    for i in range(rows_):
        for hand, centres in (("left_hand", left), ("right_hand", right)):
            if centres[i] is None:
                continue
            pts = fx.hand_points(hand, centres[i])
            xyz = np.column_stack([pts[:, 0] / W, pts[:, 1] / H, np.zeros(21)])
            s0, s1, _, _ = slices[hand]
            kp[i, s0:s1] = xyz.reshape(-1)
            mask[i, el.GROUP_NAMES.index(hand)] = 1
    npz = src / "clip.npz"
    el.write_npz(npz, kp, mask, make_meta(rows_))
    return video, npz, kp, mask


def make_meta(frames, name="clip.mp4"):
    return el.build_meta(video=name, sample_id=Path(name).stem, class_id=None, split="dev",
                         source_fps=25.0, frame_count=frames, frame_count_reported=frames,
                         width=W, height=H, versions={"python": "test"},
                         created_at="2026-12-09T00:00:00+00:00")


# --- state and event definitions ---------------------------------------------

@pytest.mark.parametrize("mask,expected", [
    ([0, 0, 0], ["", "", ""]),                                     # never visible: no events
    ([1, 1, 0], ["first_detection", "", "lost"]),                  # visible from frame 0
    ([0, 1, 0, 1], ["", "first_detection", "lost", "restored"]),   # single-frame gap
    ([1, 0, 0, 0, 1, 1], ["first_detection", "lost", "", "", "restored", ""]),
    ([0, 0, 1], ["", "", "first_detection"]),                      # first seen at last frame
    ([1, 1, 1, 0], ["first_detection", "", "", "lost"]),           # lost at last frame
])
def test_events_follow_the_definitions(mask, expected):
    out = hs.hand_states(mask)
    assert [e for _, e in out] == expected
    assert [s for s, _ in out] == ["visible" if v else "missing" for v in mask]


def test_events_match_the_hand_written_fixture_specification():
    """The fixture labels are written by hand; the event code must reproduce them."""
    for col, hand in ((1, "left_hand"), (2, "right_hand")):
        masks = [0 if r[col] is None else 1 for r in fx.FIXTURE]
        labels = [hs.label_text(*se) for se in hs.hand_states(masks)]
        assert labels == [r[col + 2] for r in fx.FIXTURE], hand


def test_mask_values_other_than_0_and_1_are_rejected():
    with pytest.raises(hs.StatesError, match="0 or 1"):
        hs.hand_states([0, 2])


def test_label_shows_each_hand_state_or_event():
    states = {"left_hand": ("missing", "lost"), "right_hand": ("visible", "")}
    assert vl.frame_label(7, 25.0, [], states) == [
        "frame 7  t=0.280s", "left_hand: lost", "right_hand: visible"]


# --- renderer: independent, stateless, no placeholder --------------------------

def render(cv2, kp_row, mask_row, frame=None, draw="both"):
    meta = make_meta(1)
    frame = frame if frame is not None else np.full((H, W, 3), fx.BACKGROUND, np.uint8)
    return vl.render_overlay(frame, kp_row, mask_row, meta, vl.group_slices(meta), SCALE,
                             draw, 0, 25.0)


def one_row(left, right):
    kp = np.zeros(el.VECTOR_SIZE, np.float32)
    mask = np.zeros(4, np.uint8)
    slices = vl.group_slices(make_meta(1))
    for hand, c in (("left_hand", left), ("right_hand", right)):
        if c is not None:
            pts = fx.hand_points(hand, c)
            kp[slices[hand][0]:slices[hand][1]] = np.column_stack(
                [pts[:, 0] / W, pts[:, 1] / H, np.zeros(21)]).reshape(-1)
            mask[el.GROUP_NAMES.index(hand)] = 1
    return kp, mask


def test_one_hand_missing_does_not_change_the_other_hand(cv2):
    """Right hand alone vs right hand + left hand whose mask is 0 (coordinates
    still stored): the frames are pixel-identical and the right hand is drawn."""
    kp_r, m_r = one_row(None, (50, 60))
    img_r, rec_r = render(cv2, kp_r, m_r)
    kp_b, m_b = one_row((110, 60), (50, 60))
    m_b[el.GROUP_NAMES.index("left_hand")] = 0
    img_b, rec_b = render(cv2, kp_b, m_b)
    band = vl.BAND_HEIGHT
    assert np.array_equal(img_r[band:], img_b[band:])
    assert rec_b["right_hand"]["drawn"] and not rec_b["left_hand"]["drawn"]
    assert rec_b["right_hand"]["bbox"] == rec_r["right_hand"]["bbox"]
    # And with both visible, the right hand's own drawing is unchanged too.
    m_b[el.GROUP_NAMES.index("left_hand")] = 1
    img_both, rec_both = render(cv2, kp_b, m_b)
    x0, y0, x1, y1 = rec_r["right_hand"]["bbox"]
    assert np.array_equal(img_both[band + y0:band + y1 + 1, x0:x1 + 1],
                          img_r[band + y0:band + y1 + 1, x0:x1 + 1])
    # Symmetric case: left alone is drawn when right is missing.
    kp_l, m_l = one_row((110, 60), None)
    assert render(cv2, kp_l, m_l)[1]["left_hand"]["drawn"]


def test_missing_hands_leave_the_frame_untouched(cv2):
    """Both hands missing: no placeholder, ghost or marker anywhere in the frame."""
    frame = np.random.default_rng(0).integers(0, 255, (H, W, 3), dtype=np.uint8)
    kp, mask = one_row((110, 60), (50, 60))
    mask[:] = 0
    img, rec = render(cv2, kp, mask, frame)
    assert np.array_equal(img[vl.BAND_HEIGHT:], vl.upscale(frame, SCALE))
    assert not rec["left_hand"]["drawn"] and not rec["right_hand"]["drawn"]
    assert rec["left_hand"]["bbox"] is None and rec["right_hand"]["wrist"] is None


def test_render_record_matches_the_pixels_drawn(cv2):
    """Geometry and label are measured separately; together they are exactly the
    changed pixels, and the box and wrist come from the geometry alone."""
    kp, mask = one_row(None, (50, 60))
    img, rec = render(cv2, kp, mask)
    r = rec["right_hand"]
    changed = np.any(img[vl.BAND_HEIGHT:] != vl.upscale(
        np.full((H, W, 3), fx.BACKGROUND, np.uint8), SCALE), axis=2)
    assert np.array_equal(r["changed"], changed)
    ys, xs = np.nonzero(r["geometry"])
    assert r["bbox"] == (xs.min(), ys.min(), xs.max(), ys.max())
    assert r["label_drawn"] and r["reason"] == ""
    assert (changed & ~r["geometry"]).any()  # label pixels exist but are not geometry
    assert r["region"][1] < r["bbox"][1]     # the label above the box is not in the box
    assert r["wrist"] == vl.expected_wrist_px(kp, vl.group_slices(make_meta(1)), "right_hand",
                                              W, H, SCALE)


OUT_OF_FRAME = (-60, 60)    # all 21 points left of the 160x120 frame (box too)
PARTLY_OUT = (4, 60)        # some points left of the frame, the rest inside


@pytest.mark.parametrize("draw", vl.DRAW_MODES)
def test_hand_with_no_geometry_in_the_frame_is_not_drawn_and_has_no_label(cv2, draw):
    """Ege's case at the renderer: mask 1, every point outside the frame. No
    pixel of the frame changes (no geometry, no label, no 1-px edge line), the
    record says drawn=false / no_geometry_in_frame, the band says not in frame."""
    frame = np.random.default_rng(1).integers(0, 255, (H, W, 3), dtype=np.uint8)
    kp, mask = one_row(None, OUT_OF_FRAME)
    meta = make_meta(1)
    states = {"left_hand": ("missing", ""), "right_hand": ("visible", "restored")}
    img, rec = vl.render_overlay(frame, kp, mask, meta, vl.group_slices(meta), SCALE, draw,
                                 0, 25.0, states)
    assert np.array_equal(img[vl.BAND_HEIGHT:], vl.upscale(frame, SCALE))
    r = rec["right_hand"]
    assert (r["drawn"], r["reason"], r["label_drawn"]) == (False, "no_geometry_in_frame", False)
    assert r["bbox"] is None and r["wrist"] is None
    assert vl.frame_label(0, 25.0, [], states, ["right_hand"])[2] == \
        "right_hand: restored (not in frame)"


def test_box_entirely_outside_the_frame_is_not_drawn():
    px = vl.to_pixels(fx.hand_points("right_hand", OUT_OF_FRAME) / [W, H], W, H, SCALE)
    assert vl.hand_box_in_frame(px, vl.BBOX_PAD_PX * SCALE, W * SCALE, H * SCALE) is None
    px = vl.to_pixels(fx.hand_points("right_hand", PARTLY_OUT) / [W, H], W, H, SCALE)
    assert vl.hand_box_in_frame(px, vl.BBOX_PAD_PX * SCALE, W * SCALE, H * SCALE)[0] == 0


def test_label_band_never_covers_the_image(cv2):
    kp, mask = one_row((5, 5), (8, 8))  # hands in the top-left corner
    img, _ = render(cv2, kp, mask)
    assert img.shape == (vl.BAND_HEIGHT + H * SCALE, W * SCALE, 3)
    band = img[:vl.BAND_HEIGHT]
    for colour in vl.HAND_COLORS.values():
        assert not np.all(np.abs(band.astype(int) - colour) <= 40, axis=2).any()


# --- fixture run: no stale drawing, correct resume ------------------------------

@pytest.mark.parametrize("draw", vl.DRAW_MODES)
def test_fixture_run_passes_every_check(fixture_dir, tmp_path, capsys, draw):
    out = tmp_path / "out"
    assert run_fixture(fixture_dir, out, "--verify-transitions", "--draw", draw) == 0
    f = run_files(out)
    assert len(f["csv"]) == fx.N_FRAMES * 2
    checks = f["transitions"]["checks"]
    assert checks["passed"] and checks["stale"]["stale_pixels_total"] == 0
    assert checks["stale"]["missing_frames_checked"] == 13
    assert checks["resume"] == {"events_checked": 8, "failures": []}
    assert len(f["transitions"]["events"]) == 16
    assert f["run"]["expected_vs_observed"] == {"rows": 40, "pass": 40, "fail": 0}
    for r in f["csv"]:  # label recorded separately; reason explains every undrawn hand
        assert r["label_drawn"] == r["drawn"]
        assert r["reason"] == ("" if r["drawn"] == "true" else "mask_0")
    printed = capsys.readouterr().out
    assert "missing_hand_fixture: 40 rows, 0 FAIL, 0 stale pixels, 8/8 resumes" in printed


def test_bbox_mode_checks_the_box_and_reports_no_wrist(fixture_dir, tmp_path):
    """bbox mode has no wrist marker: the wrist columns stay empty and the resume
    check compares the drawn box with the box of keypoints[i]."""
    out = tmp_path / "out"
    assert run_fixture(fixture_dir, out, "--draw", "bbox") == 0
    f = run_files(out)
    assert all(r["wrist_x"] == "" and r["wrist_y"] == "" for r in f["csv"])
    resumes = [e for e in f["transitions"]["events"] if e["event"] != "lost"]
    for e in resumes:
        c = e["check"]
        assert c["mode"] == "bbox" and c["wrist"].startswith("not_applicable")
        assert "wrist_drawn" not in c and "points_in_frame" not in c
        assert all(abs(a - b) <= c["box_tolerance_px"]
                   for a, b in zip(c["box_drawn"], c["box_expected_from_keypoints"]))


def test_landmarks_mode_checks_every_point_in_the_frame(fixture_dir, tmp_path):
    out = tmp_path / "out"
    assert run_fixture(fixture_dir, out, "--draw", "landmarks") == 0
    f = run_files(out)
    for e in (e for e in f["transitions"]["events"] if e["event"] != "lost"):
        c = e["check"]
        assert c["points_in_frame"] == c["points_drawn_at_keypoints"] == 21
        assert c["wrist_drawn"] == c["wrist_expected_from_keypoints"]
        assert "box_drawn" not in c


@pytest.mark.parametrize("draw", vl.DRAW_MODES)
@pytest.mark.parametrize("event,right,frame", [
    ("first_detection", [None, OUT_OF_FRAME, (50, 60)], 1),
    ("restored", [(50, 60), None, OUT_OF_FRAME, (90, 40)], 2),
])
def test_resume_fails_when_no_geometry_is_in_the_frame(tmp_path, cv2, capsys, draw, event,
                                                       right, frame):
    """Ege's case: mask 1 but all 21 right-hand points outside the frame on the
    event frame. Only a label could have appeared; it must not count."""
    video, npz, _, _ = small_clip(tmp_path, cv2, [None] * len(right), right)
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--run-id", RUN,
                   "--scale", SCALE, "--draw", draw) == vl.EXIT_CHECK_FAILED
    f = run_files(out, "clip")
    r = row(f["csv"], frame, "right_hand")
    assert (r["mask"], r["event"], r["drawn"], r["reason"], r["label_drawn"]) == \
        ("1", event, "false", "no_geometry_in_frame", "false")
    assert all(r[k] == "" for k in ("bbox_x0", "bbox_y0", "bbox_x1", "bbox_y1",
                                    "wrist_x", "wrist_y"))
    checks = f["transitions"]["checks"]
    failed = checks["resume"]["failures"]
    assert [(x["hand"], x["event"], x["frame"], x["reason"]) for x in failed] == \
        [("right_hand", event, frame, "no_geometry_in_frame")]
    assert checks["visible_not_drawn"] == [
        {"frame": frame, "hand": "right_hand", "reason": "no_geometry_in_frame"}]
    assert f["run"]["exit_code"] == vl.EXIT_CHECK_FAILED
    resumes = "0/1 resumes" if event == "first_detection" else "1/2 resumes"
    assert (f"clip: {2 * len(right)} rows, 0 stale pixels, {resumes} on the event frame"
            in capsys.readouterr().out)


@pytest.mark.parametrize("draw", vl.DRAW_MODES)
def test_partly_out_of_frame_hand_is_drawn_and_passes(tmp_path, cv2, draw):
    """Some points outside the frame (left edge, then right edge): the hand is
    drawn, only the points inside the frame are checked, the box is clipped."""
    right = [None, PARTLY_OUT, None, (156, 20)]
    video, npz, _, _ = small_clip(tmp_path, cv2, [None] * 4, right)
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--run-id", RUN,
                   "--scale", SCALE, "--draw", draw) == 0
    f = run_files(out, "clip")
    for i in (1, 3):
        assert row(f["csv"], i, "right_hand")["drawn"] == "true"
    checks = [e["check"] for e in f["transitions"]["events"] if e["event"] != "lost"]
    assert len(checks) == 2 and all(c["ok"] for c in checks)
    if draw != "bbox":
        assert all(0 < c["points_in_frame"] < 21 for c in checks)
        assert all(c["points_drawn_at_keypoints"] == c["points_in_frame"] for c in checks)
    if draw != "landmarks":
        assert checks[0]["box_expected_from_keypoints"][0] == 0             # clipped left
        assert checks[1]["box_expected_from_keypoints"][2] == W * SCALE - 1  # clipped right


@pytest.mark.parametrize("draw", vl.DRAW_MODES)
def test_resume_check_catches_a_drawing_at_the_last_seen_position(fixture_dir, tmp_path,
                                                                  monkeypatch, draw):
    """A renderer that draws a restored hand at its last-seen keypoints (mask 1,
    so drawn=true and no stale pixels) must fail the resume check in every mode:
    the box (bbox), the points (landmarks) or both do not match keypoints[i]."""
    original = vl.render_overlay
    last, prev = {}, {}

    def at_last_seen(frame, kp_row, mask_row, meta, slices, *a, **k):
        drawn_row = kp_row.copy()
        for hand in vl.HAND_GROUPS:
            col, (s0, s1, _, _) = vl.mask_column(meta, hand), slices[hand]
            m = int(mask_row[col])
            if m and prev.get(hand) == 0 and hand in last:
                drawn_row[s0:s1] = last[hand]
            if m:
                last[hand] = kp_row[s0:s1].copy()
            prev[hand] = m
        return original(frame, drawn_row, mask_row, meta, slices, *a, **k)

    monkeypatch.setattr(vl, "render_overlay", at_last_seen)
    out = tmp_path / "out"
    assert run_fixture(fixture_dir, out, "--draw", draw) == vl.EXIT_CHECK_FAILED
    f = run_files(out)
    failed = f["transitions"]["checks"]["resume"]["failures"]
    restored = [(e["hand"], e["frame"]) for e in f["transitions"]["events"]
                if e["event"] == "restored"]
    assert sorted((x["hand"], x["frame"]) for x in failed) == sorted(restored)
    assert len(restored) == 6
    assert all(x["drawn"] for x in failed)  # drawn, just in the wrong place
    if draw != "landmarks":  # the drawn box is far off the box of keypoints[i]
        assert all(max(abs(a - b) for a, b in zip(x["box_drawn"], x["box_expected_from_keypoints"]))
                   > 10 * x["box_tolerance_px"] for x in failed)
    if draw != "bbox":
        assert all(x["points_drawn_at_keypoints"] < x["points_in_frame"] for x in failed)
    assert f["run"]["expected_vs_observed"]["fail"] == 0  # only the geometry check sees it


def test_no_stale_pixels_when_the_other_hand_overlaps_the_lost_hands_box(fixture_dir, tmp_path):
    """Frame 14: the right hand is missing and the left hand is drawn inside the
    right hand's last drawn box (frame 12). Only the left hand's own pixels are
    excluded; everything else in that box must equal the raw frame."""
    out = tmp_path / "out"
    assert run_fixture(fixture_dir, out) == 0
    rows = run_files(out)["csv"]
    last = row(rows, 12, "right_hand")
    left14, right14 = row(rows, 14, "left_hand"), row(rows, 14, "right_hand")
    box = [int(last[k]) for k in ("bbox_x0", "bbox_y0", "bbox_x1", "bbox_y1")]
    lbox = [int(left14[k]) for k in ("bbox_x0", "bbox_y0", "bbox_x1", "bbox_y1")]
    overlap_w = min(box[2], lbox[2]) - max(box[0], lbox[0])
    overlap_h = min(box[3], lbox[3]) - max(box[1], lbox[1])
    assert overlap_w > 20 and overlap_h > 20  # the overlap really exists
    assert right14["drawn"] == "false" and right14["stale_pixels"] == "0"


def test_stale_check_detects_a_carried_forward_drawing(fixture_dir, tmp_path, monkeypatch, capsys):
    """A renderer that keeps drawing a lost hand at its last position must fail."""
    original = vl.render_overlay
    last = {}

    def carry_forward(frame, kp_row, mask_row, meta, slices, *a, **k):
        kp_row, mask_row = kp_row.copy(), mask_row.copy()
        for hand in vl.HAND_GROUPS:
            col, (s0, s1, _, _) = vl.mask_column(meta, hand), slices[hand]
            if mask_row[col]:
                last[hand] = kp_row[s0:s1].copy()
            elif hand in last:
                kp_row[s0:s1], mask_row[col] = last[hand], 1
        return original(frame, kp_row, mask_row, meta, slices, *a, **k)

    monkeypatch.setattr(vl, "render_overlay", carry_forward)
    out = tmp_path / "out"
    assert run_fixture(fixture_dir, out) == vl.EXIT_CHECK_FAILED
    checks = run_files(out)["transitions"]["checks"]
    assert checks["stale"]["stale_pixels_total"] > 0 and checks["drawn_while_missing"]
    assert "checks failed" in capsys.readouterr().err


def test_drawing_resumes_on_the_event_frame_at_that_frames_keypoints(fixture_dir, tmp_path):
    out = tmp_path / "out"
    assert run_fixture(fixture_dir, out) == 0
    f = run_files(out)
    kp, _, meta = el.read_npz(fixture_paths(fixture_dir)[1])
    slices = vl.group_slices(meta)
    resumes = [e for e in f["transitions"]["events"] if e["event"] != "lost"]
    assert len(resumes) == 8
    for e in resumes:
        i, hand = e["frame"], e["hand"]
        r = row(f["csv"], i, hand)
        want = vl.expected_wrist_px(kp[i], slices, hand, W, H, SCALE)
        assert r["drawn"] == "true" and (int(r["wrist_x"]), int(r["wrist_y"])) == want
        if i > 0:
            assert row(f["csv"], i - 1, hand)["drawn"] == "false"
        if e["event"] == "restored":
            seen = e["check"]["last_seen_wrist"]
            assert np.hypot(want[0] - seen[0], want[1] - seen[1]) >= 20 * SCALE


def test_resume_check_detects_a_late_resume(fixture_dir, tmp_path, monkeypatch):
    """A renderer that starts drawing one frame after the restore must fail."""
    original = vl.render_overlay
    prev = {}

    def late(frame, kp_row, mask_row, meta, slices, *a, **k):
        mask_row = mask_row.copy()
        for hand in vl.HAND_GROUPS:
            col = vl.mask_column(meta, hand)
            was = prev.get(hand, 1)
            prev[hand] = int(mask_row[col])
            if mask_row[col] and not was:
                mask_row[col] = 0
        return original(frame, kp_row, mask_row, meta, slices, *a, **k)

    monkeypatch.setattr(vl, "render_overlay", late)
    out = tmp_path / "out"
    assert run_fixture(fixture_dir, out) == vl.EXIT_CHECK_FAILED
    f = run_files(out)
    assert f["transitions"]["checks"]["resume"]["failures"]
    assert f["run"]["expected_vs_observed"]["fail"] > 0


def test_gaps_at_the_edges_single_frame_gaps_and_both_hands_missing(fixture_dir, tmp_path):
    out = tmp_path / "out"
    assert run_fixture(fixture_dir, out) == 0
    rows = run_files(out)["csv"]
    for i in (0, 1, 7, 8, 19):  # both missing (start, middle, last frame)
        for hand in vl.HAND_GROUPS:
            assert row(rows, i, hand)["drawn"] == "false"
            assert row(rows, i, hand)["bbox_x0"] == ""
    assert row(rows, 19, "left_hand")["event"] == "lost"
    assert row(rows, 19, "right_hand")["stale_pixels"] == "0"
    assert [row(rows, i, "right_hand")["drawn"] for i in (10, 11, 12)] == ["true", "false", "true"]
    assert [row(rows, i, "left_hand")["drawn"] for i in (16, 17, 18)] == ["true", "false", "true"]
    assert row(rows, 0, "left_hand")["stale_pixels"] == ""  # never drawn yet: nothing to check


def test_hand_states_csv_drawn_comes_from_the_renderer(fixture_dir, tmp_path, monkeypatch):
    """The renderer is made to skip the right hand on frame 3 (mask is 1 there).
    The CSV must say drawn=false; recomputing it from the mask would say true."""
    original = vl.render_overlay

    def skip(frame, kp_row, mask_row, meta, slices, scale, draw, index, fps, states=None):
        if index == 3:
            mask_row = mask_row.copy()
            mask_row[vl.mask_column(meta, "right_hand")] = 0
        return original(frame, kp_row, mask_row, meta, slices, scale, draw, index, fps, states)

    monkeypatch.setattr(vl, "render_overlay", skip)
    out = tmp_path / "out"
    assert run_fixture(fixture_dir, out) == vl.EXIT_CHECK_FAILED
    f = run_files(out)
    r = row(f["csv"], 3, "right_hand")
    assert (r["mask"], r["state"], r["drawn"]) == ("1", "visible", "false")
    assert f["transitions"]["checks"]["visible_not_drawn"] == [
        {"frame": 3, "hand": "right_hand", "reason": "mask_0"}]  # the renderer's own reason


# --- expected vs observed --------------------------------------------------------

def test_expect_passes_on_the_fixture_and_writes_both_reports(fixture_dir, tmp_path):
    out = tmp_path / "out"
    assert run_fixture(fixture_dir, out) == 0
    d = out / fx.STEM / RUN
    md = (d / f"{fx.STEM}_expected_vs_observed.md").read_text(encoding="utf-8")
    assert "Summary: 40 rows, 40 PASS, 0 FAIL" in md and "| FAIL |" not in md
    rep = json.loads((d / f"{fx.STEM}_expected_vs_observed.json").read_text(encoding="utf-8"))
    assert rep["summary"] == {"rows": 40, "pass": 40, "fail": 0}


def test_expect_fails_and_exits_non_zero_on_a_modified_file(fixture_dir, tmp_path, capsys):
    video, npz, expected = fixture_paths(fixture_dir)
    doc = json.loads(expected.read_text(encoding="utf-8"))
    target = next(r for r in doc["rows"] if r["frame"] == 12 and r["hand"] == "right_hand")
    target.update(state="missing", event="", drawn=False)  # claims frame 12 stays missing
    bad = tmp_path / "bad_expected.json"
    bad.write_text(json.dumps(doc), encoding="utf-8")
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--run-id", RUN,
                   "--expect", bad) == vl.EXIT_CHECK_FAILED
    d = out / fx.STEM / RUN
    rep = json.loads((d / f"{fx.STEM}_expected_vs_observed.json").read_text(encoding="utf-8"))
    assert rep["summary"]["fail"] == 1
    failed = [r for r in rep["rows"] if r["result"] == "FAIL"]
    assert (failed[0]["frame"], failed[0]["hand"]) == (12, "right_hand")
    assert "| 12 | right_hand |" in (d / f"{fx.STEM}_expected_vs_observed.md").read_text(
        encoding="utf-8")
    assert "expected vs observed: 40 rows, 39 PASS, 1 FAIL" in capsys.readouterr().out


def test_expect_file_for_another_length_is_an_input_error(fixture_dir, tmp_path, capsys):
    video, npz, expected = fixture_paths(fixture_dir)
    doc = json.loads(expected.read_text(encoding="utf-8"))
    doc["n_frames"] = 19
    doc["rows"] = [r for r in doc["rows"] if r["frame"] < 19]
    bad = tmp_path / "short.json"
    bad.write_text(json.dumps(doc), encoding="utf-8")
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--expect", bad) == 1
    assert "19 frames" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize("change", [
    {"drawn": "true"}, {"drawn": 1}, {"mask": True}, {"state": "gone"}, {"event": "back"},
    {"frame": 99}, {"hand": "pose"}, {"extra": 1},
])
def test_expected_file_is_strict(fixture_dir, tmp_path, change):
    doc = json.loads(fixture_paths(fixture_dir)[2].read_text(encoding="utf-8"))
    doc["rows"][0].update(change)
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(hs.StatesError, match="row 0"):
        hs.load_expected(bad)


def test_write_expected_from_npz_mask(fixture_dir, tmp_path, capsys):
    out = tmp_path / "exp" / "fixture_expected.json"
    assert hs.main(["--landmarks", str(fixture_paths(fixture_dir)[1]),
                    "--write-expected", str(out)]) == 0
    doc = hs.load_expected(out)
    spec = hs.load_expected(fixture_paths(fixture_dir)[2])
    assert doc["rows"] == spec["rows"]  # mask-derived equals the hand-written spec
    assert hs.main(["--landmarks", str(fixture_paths(fixture_dir)[1]),
                    "--write-expected", str(out)]) == 1  # never overwrites
    assert "already exists" in capsys.readouterr().err


@needs_git
def test_write_expected_refuses_a_checkout(fixture_dir, tmp_path):
    checkout = tmp_path / "checkout"
    subprocess.run(["git", "init", "-q", str(checkout)], check=True, capture_output=True)
    before = snapshot(tmp_path)
    assert hs.main(["--landmarks", str(fixture_paths(fixture_dir)[1]),
                    "--write-expected", str(checkout / "e" / "x.json")]) == 2
    assert snapshot(tmp_path) == before


# --- transition panels -------------------------------------------------------------

def test_transition_panels_are_bounded_and_listed(tmp_path, cv2, monkeypatch):
    """Right hand visible from frame 0 (no previous frame), 6 video frames and
    7 landmark rows: the row-6 change is not drawn, so it is not an event."""
    right = [(50, 60), (52, 60), None, (90, 40), (92, 40), (94, 40), None]
    left = [None] * 7
    video, npz, _, _ = small_clip(tmp_path, cv2, left, right, frames=6)
    shown = []
    original = vl.transition_panel

    def capture(event, panels, scale):
        shown.append((event["event"], event["frame"], [p[0] for p in panels]))
        return original(event, panels, scale)

    monkeypatch.setattr(vl, "transition_panel", capture)
    out = tmp_path / "out"
    assert run_cli("--video", video, "--landmarks", npz, "--out", out, "--run-id", RUN,
                   "--allow-frame-mismatch", "--verify-transitions") == 0
    assert shown == [("first_detection", 0, [0]), ("lost", 2, [1, 2]), ("restored", 3, [2, 3])]
    d = out / "clip" / RUN
    rec = json.loads((d / "clip_run.json").read_text(encoding="utf-8"))
    assert rec["n_drawn"] == 6 and rec["events"] == 3
    listed = []
    for value in rec["artifacts"].values():
        listed.extend(value if isinstance(value, list) else [value])
    on_disk = [p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()]
    assert sorted(listed) == sorted(on_disk)
    assert "transitions/clip_right_hand_restored_003.png" in listed


def test_planned_outputs_include_the_sb66_files(tmp_path):
    events = [{"hand": "right_hand", "event": "lost", "frame": 4}]
    run_dir, dirs, files = vl.plan_outputs(tmp_path / "out", "clip", "r1", [1], [], events, True)
    paths = [p for p, _ in vl.planned_destinations(dirs, files)]
    assert run_dir / "transitions" in dirs
    for name in ("clip_hand_states.csv", "clip_transitions.json",
                 "clip_expected_vs_observed.md", "clip_expected_vs_observed.json"):
        assert run_dir / name in paths
    assert run_dir / "transitions" / "clip_right_hand_lost_004.png" in paths
    assert all(p == run_dir or run_dir in p.parents for p in paths if p not in dirs[:2])


@needs_git
def test_sb66_outputs_are_guarded_like_sb61(fixture_dir, tmp_path, capsys):
    checkout = tmp_path / "checkout"
    subprocess.run(["git", "init", "-q", str(checkout)], check=True, capture_output=True)
    before = snapshot(tmp_path)
    assert run_fixture(fixture_dir, checkout / "out", "--verify-transitions") == 2
    assert snapshot(tmp_path) == before


# --- configuration -------------------------------------------------------------------

def write_config(tmp_path, data):
    path = tmp_path / "cfg" / "overlay.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.mark.parametrize("key,value", [
    ("verify_transitions", "true"), ("verify_transitions", "false"), ("verify_transitions", 1),
    ("verify_transitions", 0), ("verify_transitions", None), ("verify_transitions", []),
    ("expect", 5), ("expect", ""), ("expect", ["e.json"]), ("expect", None), ("expect", True),
])
def test_new_config_keys_reject_wrong_types(tmp_path, key, value):
    with pytest.raises(vl.OverlayError, match=f"config key '{key}'"):
        vl.load_config(write_config(tmp_path, {key: value}))


def test_new_config_keys_are_accepted_and_resolved(tmp_path):
    cfg_path = write_config(tmp_path, {"video": "v.mp4", "landmarks": "v.npz", "out": "out",
                                       "verify_transitions": True, "expect": "e/expected.json"})
    s = vl.merge_settings(vl.parse_args([]), vl.load_config(cfg_path))
    assert s["verify_transitions"] is True
    assert s["expect"] == (cfg_path.parent / "e" / "expected.json").resolve()
    cfg_path = write_config(tmp_path, {"video": "v.mp4", "landmarks": "v.npz", "out": "out",
                                       "verify_transitions": False})
    s = vl.merge_settings(vl.parse_args([]), vl.load_config(cfg_path))
    assert s["verify_transitions"] is False and s["expect"] is None
    s = vl.merge_settings(vl.parse_args(["--verify-transitions"]), vl.load_config(cfg_path))
    assert s["verify_transitions"] is True


# --- fixture generator -------------------------------------------------------------

def test_fixture_is_deterministic(tmp_path, cv2):
    a, b = tmp_path / "a", tmp_path / "b"
    assert fx.generate(a) == 0 and fx.generate(b) == 0
    ka, ma, meta_a = el.read_npz(a / f"{fx.STEM}.npz")
    kb, mb, meta_b = el.read_npz(b / f"{fx.STEM}.npz")
    assert np.array_equal(ka, kb) and np.array_equal(ma, mb) and meta_a == meta_b
    assert (a / f"{fx.STEM}_expected.json").read_bytes() == \
        (b / f"{fx.STEM}_expected.json").read_bytes()
    fa, *_ = vl.read_video(fx.load_manifest(a)["video"])
    fb, *_ = vl.read_video(fx.load_manifest(b)["video"])
    assert len(fa) == len(fb) == fx.N_FRAMES
    assert all(np.array_equal(x, y) for x, y in zip(fa, fb))


def test_fixture_has_the_sb50_layout_and_a_decodable_video(fixture_dir, cv2):
    kp, mask, meta = el.read_npz(fixture_dir / f"{fx.STEM}.npz")
    vl.check_layout(meta)
    assert kp.shape == (fx.N_FRAMES, el.VECTOR_SIZE) and kp.dtype == np.float32
    assert mask.shape == (fx.N_FRAMES, 4) and mask.dtype == np.uint8
    assert meta["mask_order"] == el.GROUP_NAMES and meta["concat_order"] == el.GROUP_NAMES
    ref = el.build_meta(video="x", sample_id="x", class_id=None, split="x", source_fps=1,
                        frame_count=1, frame_count_reported=1, width=1, height=1, versions={})
    assert set(meta) == set(ref) and meta["groups"] == ref["groups"]
    slices = vl.group_slices(meta)
    for hand in vl.HAND_GROUPS:
        col = el.GROUP_NAMES.index(hand)
        s0, s1, _, _ = slices[hand]
        assert np.all(kp[mask[:, col] == 0, s0:s1] == 0)       # missing = zeros
        assert np.all(kp[mask[:, col] == 1, s0:s1].any(axis=1))
    assert not mask[:, :2].any() and not kp[:, :slices["left_hand"][0]].any()
    m = fx.load_manifest(fixture_dir)
    frames, fps, w, h = vl.read_video(m["video"])
    assert len(frames) == fx.N_FRAMES and (w, h) == (fx.WIDTH, fx.HEIGHT)
    assert fps == pytest.approx(fx.FPS)
    assert m["frames_decoded"] == fx.N_FRAMES
    assert m["video"].suffix == fx.CODECS[m["codec"]]  # .mp4 for mp4v, .avi for MJPG
    assert meta["video"] == m["video"].name
    assert hs.load_expected(m["expected"])["video"] == m["video"].name
    # Only the files the manifest lists (no leftover from the other codec).
    assert sorted(p.name for p in fixture_dir.iterdir()) == sorted(
        [m["video"].name, m["npz"].name, m["expected"].name, f"{fx.STEM}_manifest.json"])


def test_fixture_falls_back_to_mjpg_avi_and_the_full_flow_passes(tmp_path, cv2, monkeypatch,
                                                                 capsys):
    """The mp4v read-back is made to fail: the generator must write the MJPG
    .avi, report it in its output and manifest, and the whole demo must pass
    on the .avi."""
    original = fx.write_and_check_video

    def mp4v_unreadable(path, frames, fourcc):
        count = original(path, frames, fourcc)
        return 0 if fourcc == "mp4v" else count

    monkeypatch.setattr(fx, "write_and_check_video", mp4v_unreadable)
    d = tmp_path / "fixture"
    assert fx.main(["--out", str(d)]) == 0
    printed = capsys.readouterr().out
    m = fx.load_manifest(d)
    assert m["codec"] == "MJPG" and m["video"] == d / f"{fx.STEM}.avi"
    assert not (d / f"{fx.STEM}.mp4").exists()
    assert f"Video (pass as --video): {m['video']}" in printed and "MJPG" in printed
    out = tmp_path / "out"
    assert run_fixture(d, out, "--verify-transitions") == 0
    f = run_files(out)
    assert f["run"]["video"] == f"{fx.STEM}.avi"
    assert f["run"]["expected_vs_observed"] == {"rows": 40, "pass": 40, "fail": 0}
    assert f["transitions"]["checks"]["passed"]
    assert f["transitions"]["checks"]["resume"] == {"events_checked": 8, "failures": []}


def test_manifest_is_strict(fixture_dir, tmp_path):
    doc = json.loads((fixture_dir / f"{fx.STEM}_manifest.json").read_text(encoding="utf-8"))
    for change in ({"codec": "MJPG"}, {"video": "../x.mp4"}, {"format": "x"}, {"extra": 1}):
        d = tmp_path / str(len(list(tmp_path.iterdir())))
        d.mkdir()
        (d / f"{fx.STEM}_manifest.json").write_text(json.dumps(dict(doc, **change)),
                                                    encoding="utf-8")
        with pytest.raises(vl.OverlayError):
            fx.load_manifest(d)
    with pytest.raises(vl.OverlayError, match="manifest not found"):
        fx.load_manifest(tmp_path / "nothing")


def test_fixture_restores_far_from_the_last_position():
    for col in (1, 2):
        last = None
        prev_missing = False
        for r in fx.FIXTURE:
            c = r[col]
            if c is None:
                prev_missing = True
                continue
            if prev_missing and last is not None:
                assert np.hypot(c[0] - last[0], c[1] - last[1]) >= 20, r
            last, prev_missing = c, False


@needs_git
def test_fixture_refuses_a_checkout_and_a_used_folder(tmp_path, cv2, capsys):
    checkout = tmp_path / "checkout"
    subprocess.run(["git", "init", "-q", str(checkout)], check=True, capture_output=True)
    before = snapshot(tmp_path)
    assert fx.main(["--out", str(checkout / "fixture")]) == 2
    assert snapshot(tmp_path) == before
    used = tmp_path / "used"
    used.mkdir()
    (used / "keep.txt").write_text("x", encoding="utf-8")
    assert fx.main(["--out", str(used)]) == 1
    assert "not an empty folder" in capsys.readouterr().err
    assert [p.name for p in used.iterdir()] == ["keep.txt"]
