# SB-64 — Three-Class AUTSL Sign Recognition Baseline

- **Jira:** [SB-64](https://el-dili.atlassian.net/browse/SB-64) (3 SP, SoW D15)
- **Owner:** KUTAY (Jira assignee)
- **Depends on:** [SB-62](https://el-dili.atlassian.net/browse/SB-62) (real AUTSL landmarks for the three pilot signs, PR #58), [SB-50](SB-50_Landmark_Pipeline.md) (`.npz` format), [SB-49](SB-49_Quality_Filter_and_Subset.md) (training subset manifest), [SB-60](SB-60_MVP_Vocabulary_and_Pilot_Proposal.md) (pilot classes)
- **Status:** Script, tests and this record prepared on 9 December 2026. Both experiments were run on 9 December 2026 by Ceren Bilgenoğlu in the authorised environment (commit `9f5476a`, Windows, Python 3.11.9, NumPy 2.4.6, scikit-learn 1.9.1); results in section 6.

## 1. Scope

A bounded first recognition experiment: choose one of three isolated signs from a clip's MediaPipe landmarks. It is not sentence translation, not real-time recognition and not a product model.

| Class ID | Gloss (SB-60) |
|---|---|
| 52 | DOKTOR |
| 83 | HASTANE |
| 211 | YARDIM |

**The model always answers with one of these three classes.** It has no "none of these" or "unknown sign" output, so any clip, including one of another sign, gets one of the three labels.

The test split is not used. The script stops if a clip is stored with split `test`.

## 2. Files

| File | Purpose |
|---|---|
| `ml/train/train_baseline.py` | `train` and `predict` commands |
| `ml/train/tests/test_train_baseline.py` | 8 pytest tests on fabricated clips (no AUTSL data) |
| `ml/train/requirements.txt`, `requirements-dev.txt` | numpy 2.4.6 (as in `ml/eval`), scikit-learn 1.9.1, pytest 8.3.4 for tests |
| `docs/datasets/SB-64_Three_Class_Baseline.md` | This record |

## 3. How to run it (AC-1, AC-4)

Install once (Python 3.11, same as SB-62):

```powershell
python -m venv .venv-train
.venv-train\Scripts\activate
pip install -r ml/train/requirements-dev.txt
python -m pytest ml/train/tests -v
```

`<private>` is the authorised local folder that holds the SB-62 outputs, as in the SB-62 record. The output folder must be outside the repository (or gitignored); otherwise the script exits with code 2 and writes nothing.

**Experiment A: SB-49 training subset (120 clips).** Uses only the training rows with `included=yes` in the private SB-49 `manifest.csv`. Matching is by sample ID, not by file order.

```powershell
python ml/train/train_baseline.py train `
  --train-dir "<private>\landmarks\train" `
  --val-dir   "<private>\landmarks\val" `
  --train-manifest "<private>\sb49-out\manifest.csv" `
  --out "<private>\sb64\subset120"
```

**Experiment B: all 365 training clips.** Same command without `--train-manifest`, `--out "<private>\sb64\all365"`.

Both experiments use the same 58 validation clips.

**Prediction on one clip excluded from training (AC-4).** Pick any validation clip:

```powershell
python ml/train/train_baseline.py predict `
  --model "<private>\sb64\subset120\model.json" `
  --npz   "<private>\landmarks\val\<clip>.npz"
```

The output shows the expected class (from the clip's metadata), the predicted class, the probability of each class and whether the clip was used for training. If the clip was in the training set, the command prints a warning and exits with code 3.

### Arguments

| Argument | Meaning | Default |
|---|---|---|
| `--train-dir`, `--val-dir` | SB-62 output folders. Every `.npz` is read; clips outside `--classes` are skipped | required |
| `--classes` | Class IDs | `52 83 211` |
| `--train-manifest` | SB-49 manifest; keep training rows with `included=yes` | not used |
| `--frame-mismatch` | Training clips whose decoded frame count differs from the reported count: `keep` or `drop` | `keep` |
| `--out` | Output folder outside the repository | required |

`keep` follows the SB-62 decision to retain the flagged DOKTOR clip. The number of such clips in the selected training set is written to `metrics.json` (`frame_mismatch_in_training_selection`), so it shows whether the flagged clip is in the 120 subset without listing its ID. The same policy should be used in both experiments.

## 4. Data checks before training (AC-2)

For every clip the script checks: `keypoints` shape `(T, 1662)`, `mask` shape `(T, 4)`, at least one frame, finite values, a stored split of `train` (training folder) or `val` (validation folder), a class ID present, and no duplicate sample ID. It also stops if a sample ID is in both folders. Files are read with `allow_pickle=False`.

The script reads the split, class and sample ID from each `.npz` metadata record written by SB-50, so the SB-62 private index is not needed to run it. It can still be used to cross-check the counts.

## 5. Method (AC-1, AC-2)

| Step | Choice |
|---|---|
| Landmarks used | Pose landmarks 11–16 (shoulders, elbows, wrists) and both hands (21 landmarks each), x and y only. Face and the other pose landmarks are not used. Layout: SB-50 `legacy_holistic_543` |
| Normalisation | Per clip: subtract the median mid-shoulder point and divide by the median shoulder width, over frames where pose was detected |
| Missing detections | MEDIAPIPE_EVAL.md section 6: hand gaps up to 5 frames between two detections are linearly interpolated; longer gaps and gaps at the start or end stay zero. Per-frame left/right hand presence flags are features. A frame without pose has zero arm values. Zero-filling happens before resampling, so linear resampling can give fractional presence values and non-zero coordinates at the edges of a missing-hand gap |
| Length | Each clip is resampled to 16 time steps by linear interpolation over the frame index |
| Feature vector | 16 × (12 arm + 42 left hand + 42 right hand + 2 presence) = 1,568 values |
| Learned preprocessing | `StandardScaler` (mean and standard deviation per feature) |
| Model | Multinomial logistic regression, L2, `C=1.0`, `lbfgs`, `max_iter=5000` |
| Fitting | Scaler and model are fitted on the training clips only. Validation clips are only transformed and predicted |

The rules are fixed in code and written to `model.json` and `metrics.json`, together with the library versions and the command line. There are no random elements, so a rerun with the same inputs gives the same model.

Why this model: with 120–365 training clips and three classes, a linear model on a fixed-length summary is a transparent first baseline. It sets a reference point for later sequence models; it is not expected to be the best choice.

## 6. Results (AC-2, AC-3, AC-4)

Both experiments were run by Ceren Bilgenoğlu in the authorised environment on 9 December 2026. Source: her comment on [PR #62](https://github.com/signBridge-FinalProject/signBridge/pull/62). Only the aggregate results below are recorded; outputs with sample IDs stay outside the repository (section 7).

| | Experiment A (SB-49 subset) | Experiment B (all training clips) |
|---|---|---|
| Command | Section 3 command with `--train-manifest` | Section 3 command without `--train-manifest` |
| Tested commit | `9f5476a` | `9f5476a` |
| Environment | Windows, Python 3.11.9, NumPy 2.4.6, scikit-learn 1.9.1 | Same |
| Validation clips | The same 58 original validation clips | The same 58 original validation clips |
| Test split | Not used | Not used |

| | Experiment A (SB-49 subset) | Experiment B (all training clips) |
|---|---:|---:|
| Training clips per class (52 / 83 / 211) | 40 / 40 / 40 | 112 / 126 / 127 |
| Frame-count mismatch clips in training | 0 | 1 (kept) |
| Validation clips per class (52 / 83 / 211) | 18 / 20 / 20 | 18 / 20 / 20 |
| Correct / total | 57 / 58 | 58 / 58 |
| Validation accuracy | 98.28% | 100% |
| Majority-class reference | 31.03% | 34.48% |

**Per class (validation).** Experiment A: 52 18/18 correct, 83 20/20, 211 19/20 (1 predicted as 52). Experiment B: 52 18/18, 83 20/20, 211 20/20.

**Confusion matrices** (rows true class, columns predicted class, order 52, 83, 211):

Experiment A (SB-49 subset):

| true \ predicted | 52 | 83 | 211 |
|---|---:|---:|---:|
| 52 | 18 | 0 | 0 |
| 83 | 0 | 20 | 0 |
| 211 | 1 | 0 | 19 |

Experiment B (all training clips):

| true \ predicted | 52 | 83 | 211 |
|---|---:|---:|---:|
| 52 | 18 | 0 | 0 |
| 83 | 0 | 20 | 0 |
| 211 | 0 | 0 | 20 |

**Prediction example (AC-4).** Subset model (Experiment A), one validation clip excluded from training: expected class 211, predicted class 211, probabilities 52 = 0.000, 83 = 0.000, 211 = 1.000.

The frame-mismatch clip was not in the SB-49 subset and was kept in Experiment B.

**Reading the results.** These are validation results on 58 clips from 6 signers and three classes; one clip is about 1.7 percentage points. 100% in Experiment B means every validation clip was classified correctly, not that the model recognises these signs in general. The test split is untouched and no hyperparameter was tuned on validation data.

## 7. Outputs and data handling

| File | Content | Commit or attach? |
|---|---|---|
| `metrics.json` | Counts, confusion matrix, accuracy, parameters, versions, SHA-256 of the sorted training ID list. The command is stored with paths replaced by `<path>`. | Yes, aggregate only |
| `per-class.csv`, `confusion.csv` | Aggregates | Yes |
| `predictions.csv` | One row per validation clip with sample ID | **No** |
| `model.json` | Weights, scaler and the training sample IDs | **No** – lists sample IDs and is derived from restricted data |

Landmark files, labels, manifests, `predictions.csv` and `model.json` stay outside Git and Jira (SB-16, SB-46, SB-47).

## 8. Limits

- Three classes and 58 validation clips from 6 signers: one clip is about 1.7 percentage points of accuracy. The number says little about other signs or other signers.
- A three-class model cannot reject other signs. The accuracy shows separation between these three signs only.
- One DOKTOR training clip has 46 of 61 frames (SB-62); which frames are missing is unknown.
- Hand detection reached 93.67% of frames in SB-62. Clips with long hand gaps have zero-filled positions; the model sees the presence flags but has no information on where the hand was.
- Landmark accuracy was not measured. The features rely on MediaPipe positions as given.
- The test split was not used, so these are validation results. No hyperparameter search was done on validation data.

## 9. Acceptance criteria

| Criterion | Status | Evidence |
|---|---|---|
| AC-1 commands and recorded choices | Prepared | Sections 3 and 5; `model.json` / `metrics.json` store the choices |
| AC-2 training-only fitting, original validation split, counts per class | Done, for review | Section 6 |
| AC-3 per-class results, confusion matrix, accuracy | Done, for review | Section 6 |
| AC-4 prediction on an excluded clip | Done, for review | Section 6 |
| AC-5 branch `SB-64`, commits, PR | Pending | GitHub |
| AC-6 approval, checks, merge | Pending | GitHub |
| AC-7 Confluence and Jira links | Pending | Confluence / Jira |
