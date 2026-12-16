# SB-75: Measure Early Recognition on a New Person

- **Jira:** [SB-75](https://el-dili.atlassian.net/browse/SB-75)
- **Target date:** 16 December 2026 (Europe/Istanbul)
- **Planned reviewer:** Barış
- **Depends on:** [SB-83](https://el-dili.atlassian.net/browse/SB-83) (model and environment handover)
- **Status:** Six-attempt Python pilot run completed; pseudonymous aggregate is private. Team-reported training exclusion remains to be verified; 7/10 discussion, browser follow-up and fallback recording remain outstanding as applicable.

## 1. Objective and Scope

Measure whether the existing SB-64 three-class logistic-regression model transfers to at least two team members who are absent from its training set. This is an early, bounded evaluation, not a claim about live performance or generalisation to signers outside this small team sample.

The evaluation covers HASTANE (class 83), DOKTOR (class 52) and YARDIM (class 211). The model is closed-set and always predicts one of those classes; a wrong-class output is not an abstention.

The SB-83 `ml/train/predict_video.py` command performs the existing Python extraction-to-score path. `ml/train/summarize_new_person_eval.py` joins its anonymised results to a separate private attempt manifest and reports per-person/per-sign correct, incorrect and failed counts, along with coded test conditions. Neither tool changes the trained model or its feature preprocessing.

## 2. Participant and Privacy Gate

The repository's ethics record says that ethics approval is not recorded and the English and Turkish participant documents remain drafts. Therefore, **do not recruit, record, or run participant attempts for this issue until the advisor confirms the applicable approval requirements, approval is obtained where required, and final participant information and consent are ready and completed**. This rule includes team-member pilot attempts.

Before a session:

1. Confirm with the advisor/institution that the evaluation activity and recording method are covered by the applicable approval and consent.
2. Obtain informed consent before recording or testing. Do not treat this technical ticket as approval.
3. Verify privately that each participant was absent from the model's training signers. Keep the identity-to-pseudonym mapping and the source model/training identifiers restricted.
4. Assign codes such as `P01` and `P02`; do not put names, emails, filenames containing names, or other identifying details in the manifest or report.
5. Keep source recordings, per-video results, the manifest, extracted `.npz` files and the model outside the repository in a restricted local folder. Never attach these items to a public repository or page.
6. Publish only aggregate results in the team-restricted Jira/Confluence location, after confirming that the aggregate and condition descriptions do not identify a participant.

## 3. Protocol

The revised pilot scope supplied by the team is two eligible participants, each performing HASTANE, DOKTOR and YARDIM once: three attempts per participant and six separate videos total. This is an exploratory minimum, not the former ten-attempt-per-sign protocol. Each participant/sign cell therefore has `n=1`; report correct/total separately for all six cells and make no generalisation claim. Following the team's source attribution, the three clips previously processed in the technical check are reused once for P01; P02's three newly recorded clips are also included. Their source results were reused without rerunning the files. Do not count the technical executions separately from these six pilot attempts.

Keep the attempt order in the private manifest aligned exactly with the `--videos` input order to the SB-83 scorer. Assign one distinct file to each participant/sign cell. If an attempt fails extraction, retain it as a failed attempt in that cell; do not silently replace it or reuse the technical clips.

Use the same agreed camera framing, approximate signer distance, background and lighting for the primary comparison. Record those conditions using the coded condition schema below. Do not coach or repeat an attempt after seeing its prediction; any retake must be recorded as a new attempt under a pre-agreed rule. Include extraction failures in the attempt denominator and report them separately from wrong-class predictions.

The training-separation check must be performed privately before inference. The public report records only that the check was completed, not participant identity or training sample identifiers.

## 4. Python Run

Use the authorised SB-83 legacy extraction environment and its private runtime model. The checked-in SB-83 handover documents the supported versions and the distinction between the original MediaPipe 0.10.9 environment and the 0.10.21 fallback; report the actual runtime used. Do not claim those versions are equivalent.

Keep `<private>` outside the repository and restrict access. Input paths below are local only:

```powershell
python ml/train/predict_video.py --videos `
  "<private>\P01\doktor.mp4" `
  "<private>\P01\hastane.mp4" `
  "<private>\P01\yardim.mp4" `
  "<private>\P02\doktor.mp4" `
  "<private>\P02\hastane.mp4" `
  "<private>\P02\yardim.mp4" `
  --model "<private>\handover\runtime-model-sb64-all365-v1.json" `
  --out "<private>\sb75-run-01" --anonymise --results-json
```

Create a separate private `attempts.csv` with exactly these columns:

```csv
attempt_index,participant_code,true_class,condition_code
1,P01,52,C01
2,P01,83,C01
3,P01,211,C01
4,P02,52,C01
5,P02,83,C01
6,P02,211,C01
```

`attempt_index` starts at 1 and must match the order of the input videos and `videos[].index` in the anonymised `results.json`. Use only pseudonymous participant codes (`P01`, `P02`, ...) and class IDs 52, 83 or 211. The six-row manifest is an example of the revised pilot shape, not completed participant data.

Create private `conditions.json` keyed by every condition code used in the manifest. The values must describe only the capture setup, not participants:

```json
{
  "C01": {
    "camera": "built_in",
    "resolution": "1280x720",
    "frame_rate_fps": 30,
    "lighting": "normal",
    "background": "plain",
    "distance_cm": 100,
    "camera_position": "eye_level"
  }
}
```

Generate the aggregate report to a new private output folder outside the repository:

```powershell
python ml/train/summarize_new_person_eval.py `
  --manifest "<private>\attempts.csv" `
  --conditions "<private>\conditions.json" `
  --results "<private>\sb75-run-01\results.json" `
  --out "<private>\sb75-summary-01"
```

The summary refuses non-anonymised prediction results, mismatched attempt indexes, unknown condition fields and output paths inside the repository. It reports whether at least two participants are represented, whether each has at least three attempts, and whether every participant has at least one attempt for each sign. It counts failed extraction/scoring attempts in `attempts` and `failed`; failures are not dropped from the denominator. The private output contains `aggregate.json` and `per-person-sign.csv`, including pseudonymous per-person rows; treat both as restricted until reviewed for sharing.

## 5. Reporting and Target

Report each participant/sign cell as `correct / attempts`, plus incorrect predictions, failed attempts, accuracy and capture condition. Explicitly show cells below ten attempts; do not imply the minimum was reached if it was not. Report the actual model version, OS, Python, MediaPipe, OpenCV, NumPy, camera/resolution and other controlled capture conditions.

The proposed per-person, per-sign target is **at least 7 correct out of 10 attempts (70%)**. It is an evaluation discussion target, not guaranteed performance or a live-accuracy claim. The team must discuss and record whether it accepts this threshold. Under the revised six-video pilot, each cell has one attempt, so 7/10 is **not evaluable**; a single correct result must not be labelled as meeting the target. If the team wants to measure 7/10, it requires additional attempts or an explicit Jira scope revision. Retain the raw numerator and denominator either way.

If a cell is below the proposed target, discuss causes without overclaiming: landmark coverage, hand presence, lighting/framing, execution failures, class confusion, small sample size, signer variation and the closed-set model. Consider options such as improving capture conditions, collecting more authorised evaluation attempts, revisiting the feature/model approach, or narrowing the demo claim. Do not tune on this evaluation set and then report it as an untouched transfer measurement.

## 6. Browser Follow-up and Fallback Recording

Repeat the measurement through the browser camera path when SB-85, SB-73 and SB-74 are available, no later than 18 December 2026, subject to the same participant approval and consent gates. Report browser results separately from Python results and attach only reviewed aggregate evidence.

If UI integration is unavailable, the fallback is an honestly labelled terminal/code-level recording of the authorised Python run. The opening slate/caption should say **“SB-75 Python pipeline fallback; not browser/UI integration”**. Show the environment/version lines, the command, aggregate output and failures. Do not show participant names, source video, identifiable recordings, raw per-video paths, private model contents, sample identifiers or the private manifest. The recording itself must follow the approved recording and storage conditions. A fallback recording is not browser-path evidence.

## 7. Acceptance Criteria Status

| Criterion | Status | Evidence / remaining work |
|---|---|---|
| AC-1 (revised per team update): two people, at least three attempts per person covering all three signs; six videos total | **Attempts collected; eligibility team-attested** | Six source-attributed attempts cover both participants and all signs. Training-set exclusion was asserted by the team; independent private overlap verification remains outstanding. |
| AC-2: Python/LR correct totals by person/sign, failures and conditions | **Python measurement complete; aggregate private** | Six attempts are aggregated by participant/sign with wrong classes, failures, detection coverage and coded conditions. Some capture conditions are unknown. |
| AC-3: discuss proposed 7/10 target; explain below-target outcomes | **Pending; target not evaluable** | Each person/sign cell has `n=1`, so the proposed 7/10 target cannot be evaluated. Team discussion and any scope change must be recorded separately. |
| AC-4: repeat through browser by 18 December after SB-85/SB-73/SB-74 | **Pending** | Browser dependencies/integration and approved sessions required; report separately from Python. |
| AC-5: terminal/code-level fallback recording | **Procedure prepared; recording pending** | Capture only an authorised real run if UI is unavailable; label it as Python fallback, not UI integration. |

## 8. Validation and Completion Evidence

The aggregate summarizer is covered by fabricated-input tests only. These tests validate attempt-index matching, per-person/per-sign counts, revised six-attempt AC-1 coverage, inclusion of failures in the denominator, zero-attempt reporting, rejection of non-anonymised results and refusal to write inside the repository. They are not participant measurements or evidence of recognition accuracy on new people.

**Pilot execution (17 December 2026):** Six attempts were scored with the existing SB-83 path and model `sb64-all365-v1`, Python 3.11.9, MediaPipe 0.10.21, OpenCV 4.11.0 and NumPy 1.26.4. The earlier technical execution results for P01 were reused once after the team confirmed their source attribution; P02's clips were scored once. No source videos, file names, paths or participant identities are included in this repository. A pseudonymous aggregate is held separately in a restricted local folder. The team reports that applicable approval and consent are complete; the dated ethics record in this repository has not yet been updated with the approval reference. Training-set exclusion was asserted by the team but not independently verified from the stripped runtime model.

**Local tooling validation (16 December 2026):** Windows 11 Pro 10.0.26300, 64-bit; Python 3.11.9; NumPy 2.4.6; scikit-learn 1.9.1; pytest 8.3.4. Base revision `32cc71048542` on `main`; SB-75 changes are working-tree edits on top of it.

```powershell
.\.venv\Scripts\python.exe -m pytest ml/train/tests/test_summarize_new_person_eval.py -v
```

Result: **9 passed**. Training regression tests excluding the existing stale SB-83 repository-guard assertion:

```powershell
.\.venv\Scripts\python.exe -m pytest ml/train/tests -v -k 'not test_repo_guard_refuses_unignored_path'
```

Result: **54 passed, 1 deselected**. The deselected test targets `ml/train/sb83_guard_probe/`, which is explicitly ignored by the current `.gitignore`; it therefore no longer represents an unignored path. No participant recordings or real-person measurements were used in these tests.

**Private outcome summary:** Six attempts total; 3/6 correct, 3 incorrect, 0 processing failures. Pose was detected in every clip; hand detection was partial. The 7/10 target is not evaluable at `n=1` per person/sign. Detailed per-person/sign values and coded conditions are in the restricted aggregate, not this public record. The team confirmed approval and consent on 17 December; record the approval reference and training-separation verification in the restricted issue record. No browser-path result or generalisation claim is made.

Record the tested revision and environment, exact command, attempts/correct/incorrect/failed for each pseudonymous participant/sign cell, test conditions, target discussion outcome, limitations, and reviewer in the restricted issue record. Keep source recordings, filenames, sample identifiers, identity mappings and private model assets out of public evidence.

## References

- [SB-64: Three-Class Baseline](SB-64_Three_Class_Baseline.md)
- [SB-72: Landmark-to-Feature Contract](SB-72_Landmark_Feature_Contract.md)
- [SB-83: Model and Python Environment Handover](SB-83_Model_Environment_Handover.md)
- [Ethics and data privacy status](../ETHICS.md)
- [English consent draft](../consent/consent-form-EN.md)
- [Turkish consent draft](../consent/onam-formu-TR.md)