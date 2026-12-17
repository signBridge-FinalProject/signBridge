"""SB-76 synthetic tests: no real media, models or sample IDs."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import compare_extractors as ce


def test_coordinate_stats():
    s = ce.coordinate_stats([0, 1, 3, np.inf])
    assert s["count"] == 3
    assert np.isclose(s["mean"], 4 / 3)
    assert s["median"] == 1.0
    assert s["p95"] == 2.8
    assert s["max"] == 3.0


def test_presence_summary_and_coverage():
    a = np.array([[1, 1, 1, 0], [1, 0, 0, 0]], dtype=np.uint8)
    b = np.array([[1, 1, 0, 0], [1, 0, 0, 1]], dtype=np.uint8)
    s = ce.summarize_presence(a, b)
    assert s["pose"] == {"agreement_pct": 100.0, "a_coverage_pct": 100.0, "b_coverage_pct": 100.0}
    assert s["left_hand"] == {"agreement_pct": 50.0, "a_coverage_pct": 50.0, "b_coverage_pct": 0.0}


def test_shape_mismatches_are_rejected():
    try:
        ce.summarize_presence(np.zeros((2, 4)), np.zeros((3, 4)))
        assert False, "expected ValueError"
    except ValueError:
        pass
    try:
        ce.feature_vector_difference(np.zeros(98), np.zeros(97))
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_feature_difference_is_absolute_and_finite():
    differences, stats = ce.feature_vector_difference([0, 1, np.inf], [0, 3, np.inf])
    assert differences.tolist() == [0.0, 2.0]
    assert stats["count"] == 2
    assert stats["max"] == 2.0


def test_compare_raw_clip_diffs_and_pose_indices():
    T = 2
    a = np.zeros((T, 1662), dtype=np.float32)
    b = np.zeros((T, 1662), dtype=np.float32)
    for t in range(T):
        pose = a[t, :132].reshape(33, 4)
        pose[:, 0] = 0.1
        pose[:, 1] = 0.2
        pose[11, 0] = 0.5
        pose_b = b[t, :132].reshape(33, 4)
        pose_b[:, 0] = 0.1
        pose_b[:, 1] = 0.2
        pose_b[11, 0] = 0.7
    mask_a = np.array([[1, 1, 1, 0], [1, 1, 0, 1]], dtype=np.uint8)
    mask_b = np.array([[1, 1, 1, 0], [1, 1, 1, 0]], dtype=np.uint8)
    r = ce.compare_raw_clip(a, mask_a, b, mask_b)
    assert np.isclose(r["pose_11_16_xy"]["max"], 0.2)
    assert r["presence"]["left_hand"]["agreement_pct"] == 50.0


def test_tasks_presence_and_layout_fabricated_result():
    class Landmark:
        def __init__(self, x, y, z, visibility=1):
            self.x, self.y, self.z, self.visibility = x, y, z, visibility

    class Group:
        def __init__(self, count):
            self.landmark = [Landmark(0.1, 0.2, 0.3) for _ in range(count)]

    class Result:
        pose_landmarks = Group(33)
        face_landmarks = Group(478)
        left_hand_landmarks = Group(21)
        right_hand_landmarks = Group(21)

    result = Result()
    mask = ce.tasks_presence_mask(result)
    assert mask.tolist() == [1, 1, 1, 1]
    vector = ce.tasks_frame_to_legacy_layout(result)
    assert vector.shape == (1662,)
    assert vector.dtype == np.float32


def test_matched_resolution_rule_is_explicit():
    assert ce.aspect_ratio_status(1280, 720) == "native_1280x720"
    assert ce.aspect_ratio_status(1920, 1080) == "not_matched_1280x720"
