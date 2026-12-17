import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import summarize_new_person_eval as sb75  # noqa: E402


CONDITIONS = {"C01": {
<<<<<<< Updated upstream
    "camera": "built_in", "resolution": "1280x720", "lighting": "normal",
    "background": "plain", "distance_cm": 100, "camera_position": "eye_level", "frame_rate_fps": 30,
}}


def make_inputs(tmp_path, failed_indices=()):
    manifest_path = tmp_path / "attempts.csv"
    results_path = tmp_path / "results.json"
    condition_path = tmp_path / "conditions.json"
    rows = []
    videos = []
    for index in range(1, 11):
        rows.append({"attempt_index": index, "participant_code": "P01", "true_class": 52,
                     "condition_code": "C01"})
        if index in failed_indices:
            videos.append({"index": index, "video": f"video_{index:02d}", "status": "failed"})
        else:
            predicted = 52 if index <= 7 else 83
            videos.append({"index": index, "video": f"video_{index:02d}", "status": "ok",
                           "predicted_class": predicted, "pose_pct": 100, "hand_pct": 65,
                           "warnings": []})
    with open(manifest_path, "w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=sb75.MANIFEST_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    condition_path.write_text(json.dumps(CONDITIONS), encoding="utf-8")
    results_path.write_text(json.dumps({"model_version": "test-model", "versions": {"mediapipe": "test"},
                                        "videos": videos}), encoding="utf-8")
    return manifest_path, condition_path, results_path


def test_summary_counts_incorrect_and_failed_attempts_in_denominator(tmp_path):
    manifest_path, condition_path, results_path = make_inputs(tmp_path, failed_indices={9, 10})
    manifest = sb75.load_manifest(manifest_path)
    conditions = sb75.load_conditions(condition_path, {"C01"})
    doc, results = sb75.load_anonymised_results(results_path, range(1, 11))

    summary = sb75.build_summary(manifest, conditions, doc, results)

    row = next(item for item in summary["per_person_sign"]
               if item["participant_code"] == "P01" and item["class_id"] == 52)
    assert (row["attempts"], row["correct"], row["incorrect"], row["failed"]) == (10, 7, 1, 2)
    assert row["accuracy"] == 0.7
    assert row["mean_pose_detection_pct"] == 100
    assert row["mean_hand_detection_pct"] == 65
    assert row["warning_attempts"] == 0
    assert row["incorrect_predictions"] == [
        {"class_id": 83, "sign": "HASTANE", "attempts": 1}
    ]
    assert row["minimum_one_attempt_per_sign_met"] is True
    assert row["proposed_7_of_10_target_evaluable"] is True
    assert row["proposed_7_of_10_target_met"] is True
    assert summary["attempt_count"] == 10
    assert summary["failure_count"] == 2
    assert summary["participant_count"] == 1
    assert summary["minimum_two_participants_met"] is False
    assert summary["minimum_attempt_plan_met"] is False
    assert "test_conditions" in summary


def test_zero_attempt_signs_are_explicitly_reported(tmp_path):
    manifest_path, condition_path, results_path = make_inputs(tmp_path)
    manifest = sb75.load_manifest(manifest_path)
    conditions = sb75.load_conditions(condition_path, {"C01"})
    doc, results = sb75.load_anonymised_results(results_path, range(1, 11))

    summary = sb75.build_summary(manifest, conditions, doc, results)

    empty = next(item for item in summary["per_person_sign"] if item["class_id"] == 83)
    assert empty["attempts"] == 0
    assert empty["accuracy"] is None
    assert empty["minimum_one_attempt_per_sign_met"] is False
    assert empty["proposed_7_of_10_target_evaluable"] is False
    assert empty["proposed_7_of_10_target_met"] is None


def test_six_attempts_cover_two_people_and_three_signs_without_claiming_7_of_10(tmp_path):
    manifest_path = tmp_path / "attempts.csv"
    results_path = tmp_path / "results.json"
    condition_path = tmp_path / "conditions.json"
    attempts, videos = [], []
    index = 0
    for participant in ("P01", "P02"):
        for class_id in sb75.CLASSES:
            index += 1
            attempts.append({"attempt_index": index, "participant_code": participant,
                             "true_class": class_id, "condition_code": "C01"})
            videos.append({"index": index, "video": f"video_{index:02d}", "status": "ok",
                           "predicted_class": class_id})
    with open(manifest_path, "w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=sb75.MANIFEST_FIELDS)
        writer.writeheader()
        writer.writerows(attempts)
    condition_path.write_text(json.dumps(CONDITIONS), encoding="utf-8")
    results_path.write_text(json.dumps({"model_version": "test-model", "versions": {}, "videos": videos}),
                             encoding="utf-8")

    manifest = sb75.load_manifest(manifest_path)
    conditions = sb75.load_conditions(condition_path, {"C01"})
    doc, results = sb75.load_anonymised_results(results_path, range(1, 7))
    summary = sb75.build_summary(manifest, conditions, doc, results)

    assert summary["attempt_count"] == 6
    assert summary["minimum_two_participants_met"] is True
    assert summary["minimum_three_attempts_per_participant_met"] is True
    assert summary["all_three_signs_attempted_by_each_participant"] is True
    assert summary["minimum_attempt_plan_met"] is True
    assert all(person["attempts"] == 3 for person in summary["per_person"])
    assert all(row["attempts"] == 1 for row in summary["per_person_sign"])
    assert all(not row["proposed_7_of_10_target_evaluable"] for row in summary["per_person_sign"])
    assert all(row["proposed_7_of_10_target_met"] is None for row in summary["per_person_sign"])


def test_rejects_non_anonymised_prediction_paths(tmp_path):
    manifest_path, condition_path, results_path = make_inputs(tmp_path)
    doc = json.loads(results_path.read_text(encoding="utf-8"))
    doc["videos"][0]["input"] = "C:/private/participant.mp4"
    results_path.write_text(json.dumps(doc), encoding="utf-8")
    manifest = sb75.load_manifest(manifest_path)

=======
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


def test_six_attempt_scope_is_reported_without_7_of_10(tmp_path):
    manifest_path, conditions_path, results_path = write_inputs(tmp_path)
    manifest = sb75.load_manifest(manifest_path)
    conditions = sb75.load_conditions(conditions_path, {"C01"})
    doc, results = sb75.load_anonymised_results(results_path, range(1, 7))
    summary = sb75.build_summary(manifest, conditions, doc, results)
    assert summary["attempt_count"] == 6
    assert summary["minimum_two_participants_met"] is True
    assert summary["minimum_attempt_plan_met"] is True
    assert all(person["attempts"] == 3 for person in summary["per_person"])
    assert all(row["attempts"] == 1 for row in summary["per_person_sign"])
    assert all(row["minimum_one_attempt_per_sign_met"] is True for row in summary["per_person_sign"])
    assert all(row["target_7_of_10_evaluable"] is False for row in summary["per_person_sign"])


def test_wrong_predictions_and_failures_are_counted(tmp_path):
    manifest_path, conditions_path, results_path = write_inputs(tmp_path, failed_indices={6})
    manifest = sb75.load_manifest(manifest_path)
    conditions = sb75.load_conditions(conditions_path, {"C01"})
    doc, results = sb75.load_anonymised_results(results_path, range(1, 7))
    summary = sb75.build_summary(manifest, conditions, doc, results)
    assert summary["failure_count"] == 1
    row = next(row for row in summary["per_person_sign"]
               if row["participant_code"] == "P02" and row["class_id"] == 211)
    assert row["failed"] == 1
    assert row["accuracy"] == 0.0


def test_rejects_non_anonymized_results(tmp_path):
    manifest_path, _, results_path = write_inputs(tmp_path)
    doc = json.loads(results_path.read_text(encoding="utf-8"))
    doc["videos"][0]["input"] = "C:/private/P01.mp4"
    results_path.write_text(json.dumps(doc), encoding="utf-8")
    manifest = sb75.load_manifest(manifest_path)
>>>>>>> Stashed changes
    with pytest.raises(ValueError, match="--anonymise"):
        sb75.load_anonymised_results(results_path, {row["index"] for row in manifest})


<<<<<<< Updated upstream
def test_rejects_attempt_mapping_mismatch(tmp_path):
    manifest_path, _, results_path = make_inputs(tmp_path)
    manifest = sb75.load_manifest(manifest_path)

=======
def test_rejects_mismatched_attempt_indexes(tmp_path):
    manifest_path, _, results_path = write_inputs(tmp_path)
    manifest = sb75.load_manifest(manifest_path)
>>>>>>> Stashed changes
    with pytest.raises(ValueError, match="do not exactly match"):
        sb75.load_anonymised_results(results_path, {row["index"] for row in manifest[:-1]})


<<<<<<< Updated upstream
def test_rejects_non_pseudonymous_participant_code(tmp_path):
    manifest_path, _, _ = make_inputs(tmp_path)
    text = manifest_path.read_text(encoding="utf-8").replace("P01", "Alice", 1)
    manifest_path.write_text(text, encoding="utf-8")

    with pytest.raises(ValueError, match="pseudonymous"):
        sb75.load_manifest(manifest_path)


def test_unknown_capture_conditions_are_explicitly_allowed(tmp_path):
    conditions_path = tmp_path / "conditions.json"
    conditions_path.write_text(json.dumps({"C01": {
        "camera": "unknown", "resolution": "unknown", "lighting": "unknown",
        "background": "unknown", "distance_cm": "unknown", "camera_position": "unknown",
        "frame_rate_fps": "unknown",
    }}), encoding="utf-8")

    conditions = sb75.load_conditions(conditions_path, {"C01"})

    assert conditions["C01"]["camera"] == "unknown"
    assert conditions["C01"]["resolution"] == "unknown"


def test_refuses_output_inside_repository_even_if_gitignored(tmp_path):
    private_out = Path(__file__).resolve().parents[3] / "ml" / "train" / "sb83_guard_probe"

=======
def test_rejects_private_output_in_checkout(tmp_path):
    private_out = Path(__file__).resolve().parents[3] / "ml" / "train" / "sb75_output_probe"
>>>>>>> Stashed changes
    with pytest.raises(ValueError, match="inside the repository"):
        sb75.write_summary({"per_person_sign": []}, private_out)


<<<<<<< Updated upstream
def test_writes_aggregate_json_and_csv_without_input_paths(tmp_path):
    manifest_path, condition_path, results_path = make_inputs(tmp_path, failed_indices={9, 10})
    manifest = sb75.load_manifest(manifest_path)
    conditions = sb75.load_conditions(condition_path, {"C01"})
    results_doc, results = sb75.load_anonymised_results(results_path, range(1, 11))
    summary = sb75.build_summary(manifest, conditions, results_doc, results)
    output = tmp_path / "aggregate"

    sb75.write_summary(summary, output)

    aggregate_json = (output / "aggregate.json").read_text(encoding="utf-8")
    aggregate_csv = (output / "per-person-sign.csv").read_text(encoding="utf-8")
    assert '"participant_code": "P01"' in aggregate_json
    assert '"minimum_two_participants_met": false' in aggregate_json
    assert 'P01,52,DOKTOR,10,7,1,2,"[{""class_id"": 83, ""sign"": ""HASTANE"", ""attempts"": 1}]",0.7,0,0,0,100.0,65.0,True,True,True' in aggregate_csv
    assert str(tmp_path) not in aggregate_json + aggregate_csv
    assert "video_01" not in aggregate_json + aggregate_csv
    with pytest.raises(ValueError, match="non-empty"):
        sb75.write_summary(summary, output)
=======
def test_writes_anonymized_aggregate(tmp_path):
    manifest_path, conditions_path, results_path = write_inputs(tmp_path)
    manifest = sb75.load_manifest(manifest_path)
    conditions = sb75.load_conditions(conditions_path, {"C01"})
    doc, results = sb75.load_anonymised_results(results_path, range(1, 7))
    summary = sb75.build_summary(manifest, conditions, doc, results)
    out = tmp_path / "aggregate"
    sb75.write_summary(summary, out)
    text = (out / "aggregate.json").read_text(encoding="utf-8")
    assert 'participant_code' in text
    assert 'P01' in text
    assert 'P02' in text
    assert str(tmp_path) not in text
>>>>>>> Stashed changes
