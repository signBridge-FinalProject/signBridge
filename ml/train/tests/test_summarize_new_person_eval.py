import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import summarize_new_person_eval as sb75  # noqa: E402


CONDITIONS = {"C01": {
    "camera": "unknown", "resolution": "1280x720", "frame_rate_fps": 30,
    "lighting": "unknown", "background": "unknown", "distance_cm": "unknown",
    "camera_position": "unknown",
}}


def write_inputs(tmp_path, failed_indices=()):
    manifest_path = tmp_path / "attempts.csv"
    conditions_path = tmp_path / "conditions.json"
    results_path = tmp_path / "results.json"
    manifest, videos = [], []
    index = 0
    for person in ("P01", "P02"):
        for class_id in sb75.CLASSES:
            for repetition in range(3):
                index += 1
                manifest.append({"attempt_index": index, "participant_code": person,
                                 "true_class": class_id, "condition_code": "C01"})
                if index in failed_indices:
                    videos.append({"index": index, "video": f"video_{index:02d}", "status": "failed"})
                else:
                    predicted = class_id
                    videos.append({"index": index, "video": f"video_{index:02d}", "status": "ok",
                                   "predicted_class": predicted, "pose_pct": 100,
                                   "hand_pct": 60, "warnings": []})
    with open(manifest_path, "w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=sb75.MANIFEST_FIELDS)
        writer.writeheader()
        writer.writerows(manifest)
    conditions_path.write_text(json.dumps(CONDITIONS), encoding="utf-8")
    results_path.write_text(json.dumps({"model_version": "test-model", "versions": {}, "videos": videos}), encoding="utf-8")
    return manifest_path, conditions_path, results_path


def test_three_attempt_scope_is_reported_without_7_of_10(tmp_path):
    manifest_path, conditions_path, results_path = write_inputs(tmp_path)
    manifest = sb75.load_manifest(manifest_path)
    conditions = sb75.load_conditions(conditions_path, {"C01"})
    doc, results = sb75.load_anonymised_results(results_path, range(1, 19))
    summary = sb75.build_summary(manifest, conditions, doc, results)
    assert summary["attempt_count"] == 18
    assert summary["minimum_two_participants_met"] is True
    assert summary["minimum_attempt_plan_met"] is True
    assert all(person["attempts"] == 9 for person in summary["per_person"])
    assert all(row["attempts"] == 3 for row in summary["per_person_sign"])
    assert all(row["minimum_three_attempts_per_sign_met"] is True for row in summary["per_person_sign"])
    assert all(row["target_7_of_10_evaluable"] is False for row in summary["per_person_sign"])


def test_wrong_predictions_and_failures_are_counted(tmp_path):
    manifest_path, conditions_path, results_path = write_inputs(tmp_path, failed_indices={18})
    manifest = sb75.load_manifest(manifest_path)
    conditions = sb75.load_conditions(conditions_path, {"C01"})
    doc, results = sb75.load_anonymised_results(results_path, range(1, 19))
    summary = sb75.build_summary(manifest, conditions, doc, results)
    assert summary["failure_count"] == 1
    row = next(row for row in summary["per_person_sign"]
               if row["participant_code"] == "P02" and row["class_id"] == 211)
    assert row["failed"] == 1
    assert row["accuracy"] == 0.6667


def test_rejects_non_anonymized_results(tmp_path):
    manifest_path, _, results_path = write_inputs(tmp_path)
    doc = json.loads(results_path.read_text(encoding="utf-8"))
    doc["videos"][0]["input"] = "C:/private/P01.mp4"
    results_path.write_text(json.dumps(doc), encoding="utf-8")
    manifest = sb75.load_manifest(manifest_path)
    with pytest.raises(ValueError, match="--anonymise"):
        sb75.load_anonymised_results(results_path, {row["index"] for row in manifest})


def test_rejects_mismatched_attempt_indexes(tmp_path):
    manifest_path, _, results_path = write_inputs(tmp_path)
    manifest = sb75.load_manifest(manifest_path)
    with pytest.raises(ValueError, match="do not exactly match"):
        sb75.load_anonymised_results(results_path, {row["index"] for row in manifest[:-1]})


def test_rejects_private_output_in_checkout(tmp_path):
    private_out = Path(__file__).resolve().parents[3] / "ml" / "train" / "sb75_output_probe"
    with pytest.raises(ValueError, match="inside the repository"):
        sb75.write_summary({"per_person_sign": []}, private_out)


def test_writes_anonymized_aggregate(tmp_path):
    manifest_path, conditions_path, results_path = write_inputs(tmp_path)
    manifest = sb75.load_manifest(manifest_path)
    conditions = sb75.load_conditions(conditions_path, {"C01"})
    doc, results = sb75.load_anonymised_results(results_path, range(1, 19))
    summary = sb75.build_summary(manifest, conditions, doc, results)
    out = tmp_path / "aggregate"
    sb75.write_summary(summary, out)
    text = (out / "aggregate.json").read_text(encoding="utf-8")
    assert 'participant_code' in text
    assert 'P01' in text
    assert 'P02' in text
    assert str(tmp_path) not in text
