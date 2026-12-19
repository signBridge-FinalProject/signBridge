"""Summarise pseudonymous SB-75 attempts from an anonymised SB-83 results JSON."""

import argparse
import csv
import datetime as dt
import json
import re
import sys
from pathlib import Path

CLASSES = {52: "DOKTOR", 83: "HASTANE", 211: "YARDIM"}
MANIFEST_FIELDS = ("attempt_index", "participant_code", "true_class", "condition_code")
CONDITION_FIELDS = {"camera", "resolution", "frame_rate_fps", "lighting", "background", "distance_cm", "camera_position"}
ALLOWED_CONDITIONS = {
    "camera": {"built_in", "external", "unknown"},
    "lighting": {"normal", "dim", "bright", "mixed", "unknown"},
    "background": {"plain", "cluttered", "unknown"},
    "camera_position": {"eye_level", "above", "below", "unknown"},
}
CSV_FIELDS = ("participant_code", "class_id", "sign", "attempts", "correct", "incorrect", "failed",
              "incorrect_predictions", "accuracy", "pose_never_detected", "hand_never_detected",
              "warning_attempts", "mean_pose_detection_pct", "mean_hand_detection_pct",
              "minimum_three_attempts_per_sign_met", "target_7_of_10_evaluable", "target_7_of_10_met")


def load_manifest(path):
    attempts = []
    seen = set()
    with open(path, newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != MANIFEST_FIELDS:
            raise ValueError(f"manifest columns must be exactly {', '.join(MANIFEST_FIELDS)}")
        for line, row in enumerate(reader, start=2):
            try:
                index = int(row["attempt_index"])
                class_id = int(row["true_class"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"manifest row {line}: attempt_index and true_class must be integers") from exc
            participant = row["participant_code"].strip()
            condition = row["condition_code"].strip()
            if index < 1 or index in seen:
                raise ValueError(f"manifest row {line}: attempt_index must be unique and positive")
            if not re.fullmatch(r"P\d{2,}", participant):
                raise ValueError(f"manifest row {line}: use a pseudonymous participant code such as P01")
            if class_id not in CLASSES:
                raise ValueError(f"manifest row {line}: unsupported class ID {class_id}")
            if not re.fullmatch(r"C\d{2,}", condition):
                raise ValueError(f"manifest row {line}: use a condition code such as C01")
            seen.add(index)
            attempts.append({"index": index, "participant_code": participant,
                             "true_class": class_id, "condition_code": condition})
    if not attempts:
        raise ValueError("manifest contains no attempts")
    return attempts


def validate_condition(code, values):
    if not isinstance(values, dict) or set(values) != CONDITION_FIELDS:
        raise ValueError(f"{code}: condition fields must be exactly {sorted(CONDITION_FIELDS)}")
    for field, allowed in ALLOWED_CONDITIONS.items():
        if values[field] not in allowed:
            raise ValueError(f"{code}: invalid {field} value")
    resolution = values["resolution"]
    if resolution != "unknown" and (not isinstance(resolution, str) or not re.fullmatch(r"\d{3,5}x\d{3,5}", resolution)):
        raise ValueError(f"{code}: resolution must look like 1280x720 or unknown")
    for field, minimum, maximum in (("frame_rate_fps", 1, 120), ("distance_cm", 20, 400)):
        value = values[field]
        if value == "unknown":
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not minimum <= value <= maximum:
            raise ValueError(f"{code}: {field} must be between {minimum} and {maximum}, or unknown")


def load_conditions(path, condition_codes):
    conditions = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(conditions, dict) or set(conditions) != set(condition_codes):
        raise ValueError("conditions JSON keys must exactly match the manifest condition codes")
    for code, values in conditions.items():
        validate_condition(code, values)
    return conditions


def load_anonymised_results(path, expected_indices):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    entries = doc.get("videos")
    if not isinstance(entries, list):
        raise ValueError("results JSON has no videos list")
    by_index = {}
    for entry in entries:
        index = entry.get("index")
        if not isinstance(index, int) or index < 1 or index in by_index:
            raise ValueError("results contain an invalid or duplicate attempt index")
        if "input" in entry or "npz" in entry or not re.fullmatch(r"video_\d+", str(entry.get("video", ""))):
            raise ValueError("results must come from predict_video.py --anonymise --results-json")
        by_index[index] = entry
    if set(by_index) != set(expected_indices):
        raise ValueError("manifest attempt indices do not exactly match the prediction results")
    return doc, by_index


def empty_counts():
    return {"attempts": 0, "correct": 0, "incorrect": 0, "failed": 0,
            "pose_never_detected": 0, "hand_never_detected": 0, "warning_attempts": 0,
            "pose_sum": 0.0, "hand_sum": 0.0, "coverage_attempts": 0,
            "incorrect_predictions": {}}


def wrong_prediction_breakdown(counts):
    return [{"class_id": int(class_id), "sign": CLASSES[int(class_id)], "attempts": count}
            for class_id, count in sorted(counts.items(), key=lambda item: int(item[0]))]


def initialize_cells(participants, condition_codes):
    return {(person, class_id, condition): empty_counts()
            for person in participants for class_id in CLASSES for condition in condition_codes}


def record_attempt(cells, row, entry):
    counts = cells[(row["participant_code"], row["true_class"], row["condition_code"])]
    counts["attempts"] += 1
    predicted = entry.get("predicted_class") if entry.get("status") == "ok" else None
    if predicted not in CLASSES:
        counts["failed"] += 1
    elif predicted == row["true_class"]:
        counts["correct"] += 1
    else:
        counts["incorrect"] += 1
        key = str(predicted)
        counts["incorrect_predictions"][key] = counts["incorrect_predictions"].get(key, 0) + 1
    if entry.get("status") == "ok":
        pose_pct, hand_pct = entry.get("pose_pct"), entry.get("hand_pct")
        if isinstance(pose_pct, (int, float)) and isinstance(hand_pct, (int, float)):
            counts["pose_sum"] += float(pose_pct)
            counts["hand_sum"] += float(hand_pct)
            counts["coverage_attempts"] += 1
            counts["pose_never_detected"] += pose_pct == 0
            counts["hand_never_detected"] += hand_pct == 0
        counts["warning_attempts"] += bool(entry.get("warnings"))


def combine_condition_counts(cells, person, class_id, condition_codes):
    total = empty_counts()
    by_condition = []
    for condition in condition_codes:
        counts = cells[(person, class_id, condition)]
        for key in ("attempts", "correct", "incorrect", "failed", "pose_never_detected",
                    "hand_never_detected", "warning_attempts", "pose_sum", "hand_sum", "coverage_attempts"):
            total[key] += counts[key]
        for key, count in counts["incorrect_predictions"].items():
            total["incorrect_predictions"][key] = total["incorrect_predictions"].get(key, 0) + count
        by_condition.append({"condition_code": condition,
                             "attempts": counts["attempts"], "correct": counts["correct"],
                             "incorrect": counts["incorrect"], "failed": counts["failed"]})
    return total, by_condition


def person_sign_row(cells, person, class_id, label, condition_codes):
    total, by_condition = combine_condition_counts(cells, person, class_id, condition_codes)
    attempts = total["attempts"]
    accuracy = total["correct"] / attempts if attempts else None
    target_evaluable = attempts >= 10
    return {"participant_code": person, "class_id": class_id, "sign": label,
            "attempts": attempts, "correct": total["correct"],
            "incorrect": total["incorrect"], "failed": total["failed"],
            "incorrect_predictions": wrong_prediction_breakdown(total["incorrect_predictions"]),
            "accuracy": round(accuracy, 4) if accuracy is not None else None,
            "pose_never_detected": total["pose_never_detected"],
            "hand_never_detected": total["hand_never_detected"],
            "warning_attempts": total["warning_attempts"],
            "mean_pose_detection_pct": round(total["pose_sum"] / total["coverage_attempts"], 2)
            if total["coverage_attempts"] else None,
            "mean_hand_detection_pct": round(total["hand_sum"] / total["coverage_attempts"], 2)
            if total["coverage_attempts"] else None,
            "minimum_three_attempts_per_sign_met": attempts >= 3,
            "target_7_of_10_evaluable": target_evaluable,
            "target_7_of_10_met": accuracy >= 0.7 if target_evaluable else None,
            "by_condition": by_condition}


def build_summary(manifest, conditions, results_doc, results_by_index):
    participants = sorted({row["participant_code"] for row in manifest})
    condition_codes = sorted(conditions)
    cells = initialize_cells(participants, condition_codes)
    for row in manifest:
        record_attempt(cells, row, results_by_index[row["index"]])

    groups = []
    person_totals = []
    for person in participants:
        sign_attempts = {}
        person_attempts = 0
        for class_id, label in CLASSES.items():
            row = person_sign_row(cells, person, class_id, label, condition_codes)
            groups.append(row)
            sign_attempts[str(class_id)] = row["attempts"]
            person_attempts += row["attempts"]
        person_totals.append({"participant_code": person, "attempts": person_attempts,
                              "minimum_three_attempts_met": person_attempts >= 9,
                              "sign_attempts": sign_attempts,
                              "all_three_signs_attempted": all(count >= 3 for count in sign_attempts.values())})

    ac1_shape = len(participants) >= 2 and all(
        person["minimum_three_attempts_met"] and person["all_three_signs_attempted"]
        for person in person_totals)
    return {"schema": "signbridge-sb75-new-person-evaluation/2",
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "model_version": results_doc.get("model_version"),
            "versions": results_doc.get("versions", {}),
            "classes": [{"class_id": class_id, "sign": label} for class_id, label in CLASSES.items()],
            "test_conditions": conditions, "participant_count": len(participants),
            "minimum_two_participants_met": len(participants) >= 2,
            "per_person": person_totals, "minimum_attempt_plan_met": ac1_shape,
            "attempt_count": sum(row["attempts"] for row in cells.values()),
            "failure_count": sum(row["failed"] for row in cells.values()),
            "per_person_sign": groups,
            "target_note": "7/10 is proposed and not evaluable for person/sign cells with fewer than 10 attempts."}


def write_summary(summary, out):
    out = Path(out)
    repo_root = Path(__file__).resolve().parents[2]
    try:
        out.resolve().relative_to(repo_root)
    except ValueError:
        pass
    else:
        raise ValueError("refusing to write evaluation output inside the repository")
    if out.exists() and not out.is_dir():
        raise ValueError("output path exists and is not a directory")
    if out.exists() and any(out.iterdir()):
        raise ValueError("refusing to write into a non-empty output directory")
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "aggregate.json"
    csv_path = out / "per-person-sign.csv"
    json_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    with open(csv_path, "w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in summary["per_person_sign"]:
            csv_row = {key: row[key] for key in CSV_FIELDS if key != "incorrect_predictions"}
            csv_row["incorrect_predictions"] = json.dumps(row["incorrect_predictions"], ensure_ascii=False)
            writer.writerow(csv_row)


def run(args):
    try:
        manifest = load_manifest(args.manifest)
        condition_codes = {row["condition_code"] for row in manifest}
        conditions = load_conditions(args.conditions, condition_codes)
        results_doc, by_index = load_anonymised_results(args.results, {row["index"] for row in manifest})
        summary = build_summary(manifest, conditions, results_doc, by_index)
        write_summary(summary, args.out)
    except (OSError, ValueError) as exc:
        print(f"SB-75 summary failed: {exc}", file=sys.stderr)
        return 2
    print(f"SB-75 aggregate written privately: {summary['attempt_count']} attempts, "
          f"{summary['failure_count']} failures, {len(summary['per_person_sign'])} person/sign rows")
    return 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--conditions", required=True)
    parser.add_argument("--results", required=True)
    parser.add_argument("--out", required=True)
    return parser.parse_args(argv)


def main(argv=None):
    return run(parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
