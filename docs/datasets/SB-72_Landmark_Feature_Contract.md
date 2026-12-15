# SB-72: Landmark-to-Feature Contract

**Jira:** [SB-72](https://el-dili.atlassian.net/browse/SB-72)  
**Status:** Documentation complete; independent review pending  
**Target:** 15 December 2026 (Europe/Istanbul)  
**Planned reviewer:** Emir  
**Dependencies:** None  
**Scope:** Shared model-input contract for training and browser implementation

## Objective

Define the shared model-input contract for training and browser implementation.

## Sprint 6 Context

Sprint 6 targets an on-device demo that recognises HASTANE, DOKTOR or YARDIM, displays editable Turkish text and uses local Piper speech only after explicit confirmation. The working-flow target is 18 December, verification, slides and rehearsal are targeted for 20 December, and the presentation is targeted for 25 December.

This contract does not add an avatar, STT, LLM, general classification backend or new database. It supports the browser feature-extraction and on-device recognition path without expanding the demo scope.

This document records the preprocessing contract used by the existing three-class training baseline. It does not change the baseline implementation. Training and browser extraction must implement this document exactly unless the contract is revised and both implementations are updated together.

## 1. Raw Landmark Layout

The current training baseline consumes `.npz` clips produced in the legacy layout:

| Group | Landmark count | Fields stored per landmark | Flattened size |
|---|---:|---|---:|
| Pose | 33 | x, y, z, visibility | 132 |
| Face | 468 | x, y, z | 1404 |
| Left hand | 21 | x, y, z | 63 |
| Right hand | 21 | x, y, z | 63 |

The fixed flattened order for each frame is:

```text
pose[33] | face[468] | left_hand[21] | right_hand[21]
132      | 1404       | 63             | 63
```

This is **1662 values per frame** and has layout name `legacy_holistic_543`:

```text
33 + 468 + 21 + 21 = 543 landmarks
132 + 1404 + 63 + 63 = 1662 values
```

The raw `.npz` contract also stores a `(T, 4)` mask whose columns are pose, face, left hand and right hand. Mask value `1` means MediaPipe detected that group in that frame. For SB-72, face values are not model features.

## 2. Shared 98-Value Frame Contract

For every frame, the model feature block has this exact order:

| Block | Source | Values |
|---|---|---:|
| Arm pose | Legacy pose indices 11, 12, 13, 14, 15, 16, x/y | 12 |
| Left hand | Left-hand indices 0–20, x/y | 42 |
| Right hand | Right-hand indices 0–20, x/y | 42 |
| Presence flags | Left hand, right hand | 2 |
| **Total** |  | **98** |

The pose indices are the six upper-body landmarks commonly described as:

- 11: left shoulder
- 12: right shoulder
- 13: left elbow
- 14: right elbow
- 15: left wrist
- 16: right wrist

The frame output is concatenated as:

```text
[arm 12][left_hand 42][right_hand 42][left_presence 1][right_presence 1]
```

A clip of 16 time steps therefore has:

```text
16 * 98 = 1568 float32 values
```

The flattened model input is in that fixed order. It is not a generic 1662-value frame vector and must not include face landmarks.

## 3. Pose Normalisation

Normalisation is performed per clip over the detected pose frames:

$$
\text{centre}_t = \frac{p_{11,t}+p_{12,t}}{2}
$$

$$
\text{scale} = \operatorname{median}_{t:\,pose\text{ detected}}
\left(\lVert p_{11,t}-p_{12,t}\rVert_2\right)
$$

The clip centre is:

$$
\text{centre}=\operatorname{median}_{t:\,pose\text{ detected}}(\text{centre}_t)
$$

For every used pose or hand coordinate:

$$
p' = \frac{p-\text{centre}}{\text{scale}}
$$

The existing training implementation has these exact fallbacks:

- If no pose frame is detected, use centre `(0.5, 0.5)` and scale `1.0`.
- If the median scale is non-finite or less than `1e-6`, use scale `1.0` and retain the computed centre.
- A frame with missing pose contributes zero arm coordinates. It must not invent arm positions.
- Missing hands are normally zero-filled, with a separate presence flag.

Near-zero shoulder scale is defined as `scale < 1e-6`. Browser implementation must not silently replace a non-finite value or change this threshold. Invalid or non-finite input requires explicit rejection or an agreed, versioned error state.

## 4. Missing-Hand and Gap Handling

Raw extraction is already gap-aware in two places:

- Raw `.npz` mask `1` means detected. It does not mean interpolated.
- Preprocessing may mark a previously missing frame present if an eligible gap is interpolated.

For one hand, the existing training rule is:

1. Zero-fill frames where the hand is missing.
2. Find consecutive detected coordinates separated by an interior gap.
3. Interpolate a gap of at most five frames linearly:

$$
w = \frac{k}{gap+1}
$$

$$
v_k = (1-w)v_a + wv_b
$$

4. Mark interpolated frames present.
5. Keep gaps longer than five frames, and leading or trailing gaps, zero-filled and absent.

Interpolation uses **normalised hand coordinates**. It happens after normalisation and before temporal resampling.

This rule must be applied separately to left and right hands. It must not copy a detected left-hand trajectory into the right hand, or vice versa.

When `T > 1`, temporal resampling also linearly mixes coordinates and presence flags. A frame in a missing-hand region can therefore have fractional presence and non-zero blended coordinates after resampling. That is valid existing behavior and must be distinguished from raw extraction presence.

## 5. Temporal Resampling

Every clip is converted to exactly 16 time steps.

For `T > 1`, create source positions:

$$
s_i=i\frac{T-1}{15},\qquad i=0,\ldots,15
$$

Then:

$$
l_i=\lfloor s_i\rfloor
$$

$$
h_i=\min(l_i+1,T-1)
$$

$$
w_i=s_i-l_i
$$

$$
x_i=(1-w_i)x_{l_i}+w_ix_{h_i}
$$

Apply the operation to the complete 98-value frame block, including coordinates and presence flags.

For `T = 1`, repeat the one frame 16 times. A clip with no frames is invalid.

Browser input must collect or buffer the same frame block and apply the same resampling formula. The browser must not use a different sampling density or silently discard frames.

## 6. Mirroring and Hand Semantics

The existing training baseline does not mirror coordinates, flip horizontal or vertical axes, or swap left and right hands.

Hands retain MediaPipe's semantic labels:

- `left_hand` is the landmarker's left hand
- `right_hand` is the landmarker's right hand

The browser must preserve these labels unless a separately approved contract change defines a conversion. It must not infer handedness from wrist position or handedness metadata.

There is no current transformation that makes pose, hand or camera conventions self-calibrating. Camera mirroring in the UI must remain separate from landmark semantics unless the browser applies one consistent, documented transform before feature extraction and parity testing is updated accordingly.

## 7. Legacy 543 to Tasks 553 Mapping

The legacy training configuration returns 543 landmarks, including 468 face landmarks. The MediaPipe Tasks Holistic Landmarker returns 553 landmarks, including 478 face landmarks. The extra face landmarks are excluded from this model's input, but their presence does not by itself establish equivalence between the two representations.

### Legacy layout

Legacy `mp.solutions.holistic` has:

- Pose: 33 landmarks in index order 0–32
- Face: 468 landmarks in index order 0–467
- Left hand: 21 landmarks in index order 0–20
- Right hand: 21 landmarks in index order 0–20
- Pose fields: x, y, z, visibility
- Hand fields: x, y, z

### Tasks layout

The browser benchmark uses `@mediapipe/tasks-vision` `HolisticLandmarker`. It reports:

- 33 pose landmarks
- 478 face landmarks
- 21 left-hand landmarks
- 21 right-hand landmarks
- Separate API result lists rather than one concatenated 1662-value array

The total is **553 landmarks**, but this is not evidence that Tasks field indices, API data, model behavior or coordinates are equivalent to legacy extraction.

### SB-72 field mapping

For browser parity, map only explicitly identified fields:

| Contract field | Legacy source | Tasks source | Used fields |
|---|---|---|---|
| Left/right shoulder | Pose 11 and 12 | Tasks pose 11 and 12 | x, y |
| Arms | Pose 11–16 | Tasks pose 11–16 | x, y |
| Left hand | Legacy left-hand 0–20 | Tasks left-hand 0–20 | x, y |
| Right hand | Legacy right-hand 0–20 | Tasks right-hand 0–20 | x, y |
| Face | Legacy indices 0–467 | Tasks face 0–477 | Excluded |

A future implementation may also extract world landmarks or iris data, but those fields do not replace or alter the x/y contract above. Face count alone must never decide layout equivalence.

A Tasks integration must preserve:

- Result-list-to-left/right-hand label mapping
- Zero/absent hand output behavior
- 33 pose indices and 11–16 pose mapping
- 21 index mapping for each hand
- Normalised coordinate conventions after verification
- Its library/model/configuration versions

Tasks 553 support is not completed until SB-76 independently measures extraction equivalence and SB-84 verifies Python/browser parity. Total landmark count is not equivalent evidence.

## 8. Non-Finite and Invalid Input

The existing `load_clip()` validation rejects:

- Any keypoint array that is not two-dimensional
- Any shape other than `(T, 1662)`
- Any mask shape other than `(T, 4)`
- Zero frames
- Any non-finite keypoint value

Training does not silently replace non-finite coordinates. Browser implementation must use the same strict rule or expose a clearly named fallback contract revision. A browser may display an error and stop inference for invalid input; it must not return a best-effort 98-value vector that has not been approved by the feature contract.

Mask values must be normalised to explicit `0`/`1` presence. Resampled presence values are derived fractions, not raw mask values.

## 9. Trained Model Preprocessing Boundary

The following preprocessing is fixed and must happen before model inference:

1. Validate raw layout and masks.
2. Select pose indices 11–16.
3. Select both hands as indices 0–20.
4. Compute per-clip shoulder centre and width.
5. Normalise x/y coordinates.
6. Zero-fill missing pose/hands.
7. Interpolate eligible hand gaps of at most five frames.
8. Build the 98-value frame block.
9. Resample to exactly 16 steps.
10. Flatten to 1568 values.

Do not combine this contract with model fitting. `StandardScaler` remains a learned training artifact and is outside this landmark feature contract. The browser must use the same scaler artifact and feature order if and when SB-74 implements inference.

## 10. Acceptance Criteria

### AC-1

The contract specifies pose indices 11–16, both 21-point hands, x/y fields and left/right presence flags as 98 values per step and 1568 values across 16 steps.

### AC-2

The document specifies median shoulder normalisation, five-frame hand-gap interpolation, zero-filling of longer/edge gaps and linear 16-step temporal resampling. Existing training behavior is described without replacement or silent preprocessing changes.

### AC-3

The document maps legacy 543 and Tasks 553 by pose, face, left-hand and right-hand fields and indices. It states that the 553/543 total count or a shared Tasks label does not prove equivalence.

### AC-4

The document defines no-mirroring behavior, left/right hand semantics, missing pose/hands, near-zero shoulder scale and non-finite input. It also makes invalid training input rejectable rather than silently repaired.

## 11. Implementation and Review Evidence

Existing public evidence for this contract is:

- [SB-50: Landmark Pipeline](SB-50_Landmark_Pipeline.md)
- [SB-64: Three-Class Baseline](SB-64_Three_Class_Baseline.md)
- [SB-66: Missing-Hand Demo](SB-66_Missing_Hand_Demo.md)
- [MediaPipe Holistic Evaluation](../MEDIAPIPE_EVAL.md)
- [SB-57: Browser Landmark Benchmark](../benchmark/SB-57_Browser_Landmark_Benchmark.md)
- [Three-class training implementation](../../ml/train/train_baseline.py)
- [Three-class training tests](../../ml/train/tests/test_train_baseline.py)

Restricted datasets, private `.npz` files, model assets, sample identifiers and personal data must not be added to this public record.

### Completion Evidence

The implementation revision is documentation-only until browser or training code is changed. Record completion evidence in English with these fields:

- Tested Git revision and branch
- Operating system and architecture
- Python version and relevant package versions
- Browser name and version, browser version details and device information when browser parity is tested
- Exact commands run
- Passed, failed and skipped test counts
- Any measured timing or parity outcome
- Independent reviewer and review date

Do not include AUTSL restricted material, private model assets, private sample identifiers or personal data in this public record.

### Recorded Validation

- **Record date:** 15 December 2026
- **Base Git revision:** `1c4ed0a699b3` on branch `main`
- **Working state:** documentation-only changes to `docs/datasets/SB-72_Landmark_Feature_Contract.md` and `docs/datasets/README.md`
- **Environment:** Microsoft Windows 11 Pro 10.0.26300, 64-bit; original shell Python 3.15.1; test environment Python 3.11.9
- **Test tooling:** `.venv` with NumPy 2.4.6, scikit-learn 1.9.1 and pytest 8.3.4
- **Static result:** VS Code Markdown diagnostics report no errors in the SB-72 contract or dataset index
- **Executable Python result:** 9 passed in 12.72 seconds
- **Command:** `.\.venv\Scripts\python.exe -m pytest ml/train/tests/test_train_baseline.py -v`
- **Environment update:** Python 3.11.9 was installed and used in a repository-local `.venv`
- **Independent review:** pending from Emir

Independent review by Emir is required before merging implementation changes associated with this contract.
