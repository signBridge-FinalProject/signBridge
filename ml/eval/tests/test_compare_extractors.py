"""SB-76 synthetic tests: no real media, models or sample IDs."""

import os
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


def test_pose_coordinate_differences_exclude_missing_detections():
    a = np.zeros((2, 1662), dtype=np.float32)
    b = np.zeros((2, 1662), dtype=np.float32)
    a[:, :132].reshape(2, 33, 4)[:, 11:17, :2] = [0.2, 0.3]
    b[:, :132].reshape(2, 33, 4)[:, 11:17, :2] = [0.4, 0.5]
    mask_a = np.array([[1, 0, 0, 0], [0, 0, 0, 0]], dtype=np.uint8)
    mask_b = np.array([[1, 0, 0, 0], [0, 0, 0, 0]], dtype=np.uint8)

    result = ce.compare_raw_clip(a, mask_a, b, mask_b)

    assert result["pose_11_16_xy"]["count"] == 12
    assert np.isclose(result["pose_11_16_xy"]["mean"], 0.2)
    assert result["raw_matched_pose_hand_vector"]["count"] == 24


def test_worker_pair_requires_distinct_sb83_environments():
    legacy = {
        "role": "legacy",
        "python_executable": "C:/venvs/legacy/python.exe",
        "sys_prefix": "C:/venvs/legacy",
        "has_legacy_solutions": True,
        "versions": {"python": "3.11.9", "mediapipe": "0.10.21"},
    }
    tasks = {
        "role": "tasks",
        "python_executable": "C:/venvs/tasks/python.exe",
        "sys_prefix": "C:/venvs/tasks",
        "has_legacy_solutions": False,
        "versions": {"python": "3.11.4", "mediapipe": "1.3.0"},
    }
    ce.validate_worker_pair(legacy, tasks)

    tasks["sys_prefix"] = legacy["sys_prefix"]
    try:
        ce.validate_worker_pair(legacy, tasks)
        assert False, "expected ValueError for shared environment"
    except ValueError as exc:
        assert "same Python environment" in str(exc)


def test_worker_pair_accepts_distinct_venvs_with_symlinked_base_interpreter(tmp_path):
    if os.name != "posix":
        import pytest
        pytest.skip("POSIX interpreter symlink behavior")

    base_python = tmp_path / "base-python"
    base_python.write_text("", encoding="utf-8")
    legacy_python = tmp_path / "legacy" / "bin" / "python"
    tasks_python = tmp_path / "tasks" / "bin" / "python"
    legacy_python.parent.mkdir(parents=True)
    tasks_python.parent.mkdir(parents=True)
    legacy_python.symlink_to(base_python)
    tasks_python.symlink_to(base_python)
    assert legacy_python.resolve() == tasks_python.resolve()

    legacy = {
        "role": "legacy", "python_executable": str(legacy_python),
        "sys_prefix": str(tmp_path / "legacy"),
        "has_legacy_solutions": True,
        "versions": {"python": "3.11.9", "mediapipe": "0.10.21"},
    }
    tasks = {
        "role": "tasks", "python_executable": str(tasks_python),
        "sys_prefix": str(tmp_path / "tasks"),
        "has_legacy_solutions": False,
        "versions": {"python": "3.11.4", "mediapipe": "1.3.0"},
    }

    ce.validate_worker_pair(legacy, tasks)


def test_worker_pair_rejects_non_sb83_mediapipe_versions():
    legacy = {
        "role": "legacy", "python_executable": "legacy-python", "sys_prefix": "/venvs/legacy",
        "has_legacy_solutions": True,
        "versions": {"python": "3.11.9", "mediapipe": "0.10.21"},
    }
    tasks = {
        "role": "tasks", "python_executable": "tasks-python", "sys_prefix": "/venvs/tasks",
        "has_legacy_solutions": False,
        "versions": {"python": "3.11.4", "mediapipe": "1.3.0"},
    }
    tasks["versions"]["mediapipe"] = "1.3.1"
    try:
        ce.validate_worker_pair(legacy, tasks)
        assert False, "expected ValueError for unpinned Tasks runtime"
    except ValueError as exc:
        assert "mediapipe 1.3.0" in str(exc)


def test_tasks_model_validator_rejects_unpinned_bundle(tmp_path):
    model = tmp_path / "not-sb57.task"
    model.write_bytes(b"not a model")
    try:
        ce.validate_tasks_model(model)
        assert False, "expected ValueError for unpinned model"
    except ValueError as exc:
        assert "does not match" in str(exc)


def test_aggregate_results_counts_agreement_and_1280x720():
    presence = {
        name: {"agreement_pct": 100.0, "a_coverage_pct": 75.0, "b_coverage_pct": 50.0}
        for name in ("pose", "face", "left_hand", "right_hand")
    }
    clip = {
        "status": "ok",
        "aspect_ratio_test": "native_1280x720",
        "raw": {
            "presence": presence,
            "pose_11_16_xy": {"count": 12, "mean": 0.1, "max": 0.2},
            "left_hand_xy_detected_in_both": {"count": 42, "mean": 0.2, "max": 0.4},
            "right_hand_xy_detected_in_both": {"count": 0, "mean": None, "max": None},
            "raw_matched_pose_hand_vector": {"count": 24, "mean": 0.3, "max": 0.6},
        },
        "feature_vector": {"count": 1568, "mean": 0.01, "max": 0.1},
        "lr": {"agreement": True, "max_score_abs_difference": 0.02},
    }

    result = ce.aggregate_results([clip])

    assert result["successful_clips"] == 1
    assert result["native_1280x720_clips"] == 1
    assert result["lr"]["agreements"] == 1
    assert result["lr"]["agreement_pct"] == 100.0
    assert result["coordinate_and_raw_vector_metrics"]["pose_11_16_xy"]["total_values"] == 12


def test_tasks_presence_and_layout_fabricated_result():
    class Landmark:
        def __init__(self, x, y, z, visibility=None):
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
    assert np.all(vector[:132].reshape(33, 4)[:, 3] == 1.0)


def test_matched_resolution_rule_is_explicit():
    assert ce.aspect_ratio_status(1280, 720) == "native_1280x720"
    assert ce.aspect_ratio_status(1920, 1080) == "not_matched_1280x720"
