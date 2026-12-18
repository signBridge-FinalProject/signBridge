# SB-84: Python-Browser Feature Parity

- **Jira:** [SB-84](https://el-dili.atlassian.net/browse/SB-84)
- **Owner:** Emir
- **Planned reviewer:** Ege
- **Depends on:** [SB-72](../datasets/SB-72_Landmark_Feature_Contract.md) (contract), [SB-73](SB-73_Browser_Features.md) (browser features), [SB-74](SB-74_Browser_Inference.md) (browser LR), [SB-83](../datasets/SB-83_Model_Environment_Handover.md) (model and environments); capture limits from [SB-85](SB-85_Capture.md)
- **Status:** Measured on 18 December 2026; review pending.

## 1. Scope

This issue checks that the Python training code and the browser code compute the same numbers from the same numbers. It starts from numeric landmark and mask sequences, not from video.

In scope:

- Dimensions, ordering, pose normalisation, gap interpolation and 16-step resampling (SB-72).
- Logistic regression scaled values, logits, scores and class on identical feature vectors.
- The whole chain on each side: landmarks → features → scores.
- Input validation on both sides, and the browser capture limits (reported as browser policy).

Out of scope, kept in [SB-76](https://el-dili.atlassian.net/browse/SB-76): comparing landmark extractors on the same video (legacy MediaPipe in Python against Tasks in the browser). No video and no MediaPipe were used here. No model was retrained, no threshold was changed and no recognition accuracy is claimed.

No application code, model, contract or requirements file was changed.

## 2. Method

| Side | Path |
|---|---|
| Python (reference) | temporary `.npz` → `train_baseline.load_clip` → `clip_features` → `handover.model_scores` |
| JavaScript (under test) | [parity-runner.mjs](../../frontend/scripts/parity-runner.mjs) → `features.js` `extractFeatures` → `inference.js` `predict`; `captureSession.js` for the capture limits |

[check_browser_parity.py](../../ml/eval/check_browser_parity.py) builds the cases, runs both sides and compares them. The runner imports the app modules and contains no formula of its own; it only converts the transport format into the HolisticLandmarker frame format.

How the same numbers reach both sides:

- Every case is built as float32 `(T, 1662)` keypoints and a `(T, 4)` uint8 mask. Python reads them from a temporary `.npz` through `load_clip`, as training does, so validation is part of the test. `clip_features` alone validates nothing.
- The same float32 values are widened exactly to float64 for JSON.
- JSON has no NaN or Infinity, and `JSON.stringify` turns them into `null`, which `features.js` would also reject. A test would then pass for the wrong reason. Non-finite values are therefore sent as the strings `"NaN"`, `"Infinity"` and `"-Infinity"` and turned back into numbers in the runner. The check confirms this at start-up, and a pytest test confirms that a NaN reaches `extractFeatures` as NaN.
- Every landmark has a different value (seed 84), so swapped hands, swapped x/y or a shifted index cannot pass.
- Features are compared block by block (arm, left hand, right hand, left flag, right flag) and per time step. A failure message names the case, block, step and value index.
- Cases are sent in batches of 40. If the runner crashes, returns unreadable output, returns fewer results than cases or returns a vector of the wrong length, the check fails. This never counts as a pass.
- The runner reports the path and git blob hash of the `features.js` it loaded. The check refuses to run if that is not the real file of the checkout, and exits with 2 if `PARITY_FEATURES_MODULE` is set. Only the pytest mutation tests use that variable. The blob hash is computed with CRLF normalised to LF, so a Windows checkout with `core.autocrlf` gives the committed hash.

Each case has an expected outcome, fixed in the code before the run:

| Category | Passes only if |
|---|---|
| equivalent | both sides accept; features, scores and class within the limits below |
| both reject | both sides reject |
| known difference | exactly the expected outcome (for example Python rejects, JavaScript accepts); anything else fails. Counted in its own row, never as equivalent |
| browser policy | the capture session gives exactly the expected phase, reason and frame count |
| informational | recorded and listed; does not affect the exit code |

Exit code: 0 every required case passed, 1 a mismatch or a failed side, 2 a setup problem (no node, wrong checksum, refused path, `PARITY_FEATURES_MODULE` set).

## 3. Cases

| Group | Content | Cases |
|---|---|---:|
| A | Lengths 1, 2, 7, 8, 9, 15, 16, 17, 30, 60, 239, 240, 241 | 13 |
| B | Left and right hand separately: interior gaps 1, 4, 5 (filled), 6, 8 (not filled), gap at start, gap at end, two gaps, never detected; two cases with different gaps in both hands | 20 |
| C | Pose missing in some frames, in frames with hands, in all frames (centre 0.5, 0.5, scale 1); 10 and 11 pose frames (even and odd median); 1 and 2 pose frames | 8 |
| D | Shoulder width 0, just below 1e-6, just above 1e-6, 2e-6, 1e-4, 1e-2; widths 2e-6, 1e-4, 1e-2 with a 3-frame left-hand gap | 9 |
| E | Nothing detected, 1 and 20 frames | 2 |
| F | Empty clip; NaN, +Infinity, -Infinity in x/y of a used pose point, an unused pose point, the left hand and the right hand; wrong point count (32 pose, 20 hand points); non-finite z, visibility, face and values stored for an undetected group; two extreme-coordinate cases | 15 + 6 + 2 |
| G | Random clips, length 1-240, random missing runs of pose and hands | 320 |
| H | Identical vectors into `predict()` and `model_scores`: the features of every equivalent case in A-G, 5 fabricated vectors (zeros, ones, normal, normal × 1e5, uniform up to 3e7), 6 invalid vectors (NaN, +Infinity, -Infinity, lengths 0, 1567, 1569) and, with `--handover`, the 9 SB-83 vectors | 377 + 6 + 9 |
| I | Whole chain on each side for every equivalent case in A-G (and K) | 372 (+ 58) |
| J | `createCaptureSession` with the real `extractFeatures` and `hasEnoughRecognitionInput`: 7, 8, 239, 240, 241 frames; 7, 8, 9 of 16 frames with pose and a hand | 8 |
| K | SB-62 validation landmark files (private, read-only, aggregates only) | 58 |

The shoulder-width cases check in float32 that the measured width is on the intended side of 1e-6.

## 4. Tolerances

The limits were chosen before the measurements.

**Features:** `|JS − Python| ≤ 1e-6 + 1e-6 · |Python|`, the rule SB-73 already uses. A float32 value has a relative spacing of about 1.2e-7 (unit roundoff 6e-8). The calculation has a few rounding steps: subtraction of the centre, division by the scale, gap interpolation, resampling and the final float32 store. A difference of a few float32 roundings stays well below 1e-6 relative. The absolute part covers values near zero, where a relative limit has no meaning. An absolute-only limit does not work: with a tiny shoulder width the features grow to about 1e5 and one float32 rounding is then larger than 1e-6.

**LR on identical vectors:** scaled values, logits and scores within 1e-9 absolute and the same class, as in SB-83 and SB-74. For vectors with very large values the limit is `1e-9 + 1e-12 · Σ_j |coef_kj · scaled_j|`. A float64 sum of 1,568 products can differ with summation order by up to about `1568 · 1.1e-16 · Σ|terms| ≈ 1.7e-13 · Σ|terms|`, and 1e-12 leaves a margin. For realistic vectors the sum is small and the 1e-9 term decides.

**Whole chain:** a feature difference within the feature tolerance changes the logits by at most

`B = Σ_j max_k |coef_kj / scale_j| · (1e-6 + 1e-6 · |f_j|)`

computed per case from the model and the Python features. The logit limit is `B + 1e-9`. The softmax Jacobian has row sums of absolute values of at most 1/2, so the score change is at most about B/2; the score limit is `B + 1e-9`, which leaves a factor of two for higher-order terms. B grows with the feature size. If B > 1e-2 the score check is labelled *not informative* and is not counted as score evidence; the feature and class checks still apply. A different class is always a failure. A case whose top-2 logit margin is smaller than 2B is labelled *near tie*.

## 5. Results

Tested on 18 December 2026 with the SB-83 runtime model (SHA-256 verified) and the 58 real clips. "max |ΔF|" is the largest absolute feature difference; "max |ΔS|" is the largest absolute score difference over all cases of the group, without the bound.

| Group | Cases | NumPy 2.4.6: max \|ΔF\| | max \|ΔS\| | NumPy 1.26.4: max \|ΔF\| (ratio to limit) | max \|ΔS\| | Same class | Result |
|---|---:|---:|---:|---:|---:|---|---|
| A length | 13 | 0 | 2.7e-15 | 0 | 9.2e-16 | 13/13 | equivalent within tolerance |
| B hand gaps | 20 | 0 | 3.1e-15 | 1.2e-7 (0.066) | 6.5e-9 | 20/20 | equivalent within tolerance |
| C pose | 8 | 0 | 2.8e-15 | 0 | 3.4e-15 | 8/8 | equivalent within tolerance |
| D shoulder scale | 9 | 0 | 6.7e-16 | 0.031 (0.15) | 6.7e-16 | 9/9 | equivalent within tolerance; scores weak evidence (see below) |
| E nothing detected | 2 | 0 | 4.2e-15 | 0 | 4.2e-15 | 2/2 | equivalent within tolerance |
| F both reject | 15 | – | – | – | – | – | pass |
| F known difference | 6 | – | – | – | – | – | pass (expected outcome); open for Ege, see section 6 |
| F informational | 2 | – | – | – | – | – | recorded, see section 6 |
| G random | 320 | 0 | 5.7e-15 | 2.4e-7 (0.079) | 1.7e-8 | 320/320 | equivalent within tolerance |
| H identical vectors | 377 | – | 5.7e-15 | – | 5.0e-15 | 377/377 | equivalent within tolerance |
| H invalid vectors | 3 + 3 | – | – | – | – | – | pass (3 known differences, 3 both reject) |
| H SB-83 vectors | 9 | – | 4.2e-15 | – | 4.2e-15 | 9/9 | equivalent within tolerance |
| J capture | 8 | – | – | – | – | – | browser policy as expected |
| K real landmarks | 58 | 0 | 8.7e-16 | 1.2e-7 (0.062) | 4.9e-9 | 58/58 | equivalent within tolerance |

Required cases: 851 of 851 passed in both environments, plus 2 informational. Without `--handover`, with the fabricated model: 784 of 784 in both environments. Exit code 0 in all four runs.

More measurements:

- **H, identical vectors.** Scaled values were exactly equal. Logit differences above 1e-9 (up to 3.6e-7) occurred only in the 9 vectors with values up to about 3e7, where the relative rule applies. For the SB-83 vectors the differences were 0 (scaled), at most 1.8e-14 (logits) and 4.2e-15 (scores), with the same class in 9/9.
- **I, whole chain (synthetic, 372 cases, without K).** No near tie. The closest case had a top-2 score margin of 0.0046; the score difference there was 1.6e-15 (NumPy 2.4.6) and 1.4e-15 (NumPy 1.26.4), with B = 2.3e-4. B was at most 2.7e-4 except in group D.
- **K, real clips.** The chain bound and the near-tie check were applied to all 58 clips: B at most 2.4e-4, no near tie, smallest top-2 score margin 0.75, same class in 58/58. Fifty-six of the 58 clips contain an interior hand gap of 1-5 frames that both sides interpolate. All 58 were accepted by `load_clip` and had between 8 and 240 frames.
- **D, shoulder scale.** The softmax is saturated in 7 of the 9 cases (top score above 1 − 1e-9), because tiny shoulder widths produce features up to about 1e5. B was above 1e-2 in 5 cases. The tiny score differences in group D are therefore weak evidence; the real evidence there is the feature check (largest ratio to the limit 0.15).
- **Chain score difference without the bound, by NumPy version.** With the SB-83 model: synthetic clips at most 5.7e-15 (NumPy 2.4.6) and 1.7e-8 (NumPy 1.26.4, group G); real clips at most 8.7e-16 and 4.9e-9. With the fabricated model: synthetic clips at most 1.4e-15 and 1.1e-8.

### Chrome run

A subset of the synthetic cases was also run once in desktop Chrome on the same Mac: Google Chrome 159.0.8154.108 (Official Build, arm64), V8 15.9.128.73, macOS 15.6.1. The page was the Vite dev server of a copy of `frontend/` outside the repository; a DevTools console snippet imported the real `features.js` and `inference.js` from it. No app code was added.

| Item | Value |
|---|---|
| Cases | 133 synthetic: all of groups A-F except the 2 informational cases, and 60 random clips of group G |
| Compared by value | 112 (features with the feature tolerance, chain scores with the bound B, class) |
| Checked for accept/reject only | 21 (15 both reject, 6 known differences) |
| Failed | 0 |
| Max \|ΔF\| | 0 (ratio to the limit 0) |
| Max \|ΔS\| | 1.4e-15 |
| Same class | 112/112 |
| Reference | Python results exported with NumPy 2.4.6 (`--export-browser-cases`), fabricated model |

The console user agent reported "Android 16; Pixel 10" because DevTools device emulation was switched on. The run itself was in desktop Chrome on macOS; it was not tested on Android or on a phone. Not run in Chrome: the real clips (K), the SB-83 model and vectors, the separate vector tests of group H and the capture session (J).

## 6. Differences and their status

For the subsequent Windows rerun and the four validation changes, see
[SB-77](SB-77_Sign_to_Speech.md). The table records the original SB-84 run.

| # | Difference | Material? | Reason | Status |
|---|---|---|---|---|
| 1 | NumPy 1.26.4 interpolates hand gaps in float32 | No | Relative difference at most 1.2e-7, ratio to the limit at most 0.15; same class everywhere | Explained, see section 7 |
| 2 | Python rejects, JavaScript accepts: non-finite z of a pose point, non-finite visibility, non-finite z of a hand point, non-finite face value, non-finite value stored for a pose that is not detected, non-finite value stored for a hand that is not detected (6 cases) | No numeric effect | `features.js` reads only x/y of detected pose and hand points, so these values cannot change a feature. The browser frame format cannot express values for an undetected group. But SB-72 section 8 asks the browser to use the same strict rule as `load_clip`, which rejects any non-finite keypoint value | **Open for Ege:** change `features.js` or clarify the contract text. Not closed here |
| 3 | Python LR does not reject non-finite vectors: `predict_proba` and `model_scores` return non-finite scores for NaN or ±Infinity, while `predict()` throws | No | Python's guard is `load_clip`, which rejects non-finite input before features are built. Wrong lengths are rejected on both sides | Validation difference, recorded |
| 4 | Extreme finite coordinates (informational). Both shoulder x = 3e38: `clip_features` returns non-finite features without an error, `extractFeatures` throws `RangeError`. Shoulders at +3e38 and -3e38: both sides give finite features with difference 0 | No | Python sums the shoulders in float32 and overflows; JavaScript sums in float64 and checks its output. Real coordinates are normalised image units near 0-1 | Recorded; a Python-side weakness, not a parity failure |
| 5 | Capture limits exist only in the browser: retry below 8 frames (`too_short`), retry when fewer than half of the frames have pose and a hand (`invalid`), automatic stop at 240 frames (a 241st frame is ignored) | No | This is browser capture policy, not a numeric difference. Python predicts for all of these clips. In every accepted case the session features were bit-identical to a direct `extractFeatures` call | Browser policy, recorded |

Empty clips, non-finite x/y of any detected pose or hand point and wrong point counts are rejected by both sides.

## 7. NumPy 1.26.4

`ml/train/predict_video.py` runs with NumPy 1.26.4 in the mediapipe 0.10.21 legacy fallback environment (`ml/eval/requirements-legacy-fallback.txt`, SB-83), so this version matters for SB-75.

Cause, confirmed: in `fill_gaps`, `gap` is a NumPy integer, so `w = k / (gap + 1)` is an `np.float64` scalar. NumPy 2 (NEP 50) computes `(1 - w) * values[a] + w * values[b]` in float64 and stores the result in float32 once. NumPy 1.26.4 uses value-based casting and computes the same expression in float32. JavaScript always computes it in float64. A temporary patch that made `fill_gaps` compute in float64 reduced the NumPy 1.26.4 difference to exactly 0 in all 349 cases of groups B, D and G (fabricated model), so no other cause remains.

Effect: only clips with an interpolated gap differ. The relative difference is at most 1.2e-7 (one float32 rounding). With tiny shoulder widths the features are large, so the absolute difference reaches 0.031 (shoulder width 2e-6), while the ratio to the limit stays at 0.15. The score difference with the SB-83 model was at most 1.7e-8 on the synthetic clips and 4.9e-9 on the 58 real clips, with the same class in every case (58/58 on the real clips). This is not a material difference.

## 8. Can the check fail?

Each of these temporary faults was detected. The real files were not changed: the JavaScript faults are copies of `features.js` in a pytest temporary folder, the Python fault is a monkeypatch.

| Fault | Detected by |
|---|---|
| Left and right hands swapped | feature mismatch |
| x and y swapped | feature mismatch |
| Maximum interpolated gap 4 instead of 5 | feature mismatch |
| Mean instead of median for the shoulder centre and width | feature mismatch |
| Floor-only resampling without interpolation (JavaScript) | feature mismatch |
| Floor-only resampling (Python, monkeypatch) | feature mismatch |
| Class order swapped (coefficient rows reversed on the JavaScript side) | different class |
| Runner crashes, returns unreadable output, returns fewer results, returns 1,567 values | failure, never a pass |
| A known difference that does not happen (valid clip declared as "Python rejects") | failure |

A normal run also refuses a replaced `features.js` and `PARITY_FEATURES_MODULE`.

## 9. Change after the first results

Two changes were made after the first full results had been seen.

- **H-SB83 criterion.** The first version required Python to reproduce the stored SB-83 scaled values, logits and scores bit for bit. With NumPy 1.26.4 this failed in 9 of 9 cases: logits differed by up to 1.7e-14 and scores by up to 3.7e-15 from the values stored with NumPy 2.4.6, with the same class in 9/9. That is a summation-order difference between two NumPy versions, not a Python-browser difference. The criterion was changed to the LR tolerance chosen before the runs (1e-9) plus the same class, and the difference from the stored values is now reported (at most 2e-14 for logits, 4.6e-15 for scores). The JavaScript-Python limits were not changed.
- **Group D.** Three cases (shoulder widths 2e-6, 1e-4 and 1e-2 with a 3-frame left-hand gap) were added after the first run, to show the large-absolute, small-relative NumPy 1.26.4 difference.

## 10. Tested revision and environment

| Item | Value |
|---|---|
| Base revision | `0ab49d3` (`main`), branch `SB-84` |
| Working tree during the runs | the four SB-84 files below, uncommitted; no other change |
| `frontend/src/recognition/features.js` | blob `f399bce0c7b34f92687097918653cc39c72fd9f2` (same as `0ab49d3`) |
| `frontend/src/recognition/inference.js` | blob `794702e19022785aedf5f750ef5bd1e3d0e6f31e` (same as `0ab49d3`) |
| `ml/train/train_baseline.py` | blob `6d899d250bf2f7ce3fb9e2ad3237e981ebe55261` (same as `0ab49d3`) |
| OS | macOS 15.6.1 (Darwin 24.6.0), arm64 |
| Python | 3.11.4 |
| NumPy | 2.4.6 (SB-83 test environment) and 1.26.4 (SB-83 legacy fallback environment) |
| Node.js / npm | 24.14.0 / 11.9.0 |
| Browser | full run in Node; a synthetic subset also in Google Chrome 159.0.8154.108 (arm64, V8 15.9.128.73) on macOS 15.6.1 (section 5) |
| Model | SB-83 runtime model `sb64-all365-v1`, SHA-256 `75e76978…bff19`; parity vectors SHA-256 `f0ac2b92…8343f`; and a fabricated model (seed 84) |

Regression checks, run separately in the test environment (NumPy 2.4.6):

| Command | Result |
|---|---|
| `python -m pytest ml/eval/tests` | 203 passed (27 of them new in `test_check_browser_parity.py`) |
| `python -m pytest ml/train/tests` | 52 passed |
| `python -B frontend/scripts/check-features.py` | 5 lengths, maximum absolute error 0 |
| `npm --prefix frontend test` | 62 tests: 61 passed, 1 skipped (the private SB-83 vector test) |
| `SB74_HANDOVER_DIR=<private>/handover npm --prefix frontend test` | 62 passed |

The repository is in a cloud-synced folder, so `npm ci` and the two `npm test` runs used a copy of `frontend/` outside the repository, made from the final files. `package.json` and `package-lock.json` were not changed. The legacy fallback environment has no pytest, so the pytest suites ran with NumPy 2.4.6 only.

## 11. Commands

`<private>` is a folder outside the repository. Run from the repository root. Node.js must be installed; no npm packages are needed for the check.

macOS:

```bash
# synthetic cases, fabricated model: anyone can run this
.venv-test/bin/python -B ml/eval/check_browser_parity.py
# SB-83 model and vectors, plus real landmark files (aggregates only)
.venv-test/bin/python -B ml/eval/check_browser_parity.py \
    --handover <private>/handover --npz-dir <private>/landmarks/val
.venv-legacy-fallback/bin/python -B ml/eval/check_browser_parity.py \
    --handover <private>/handover --npz-dir <private>/landmarks/val
.venv-test/bin/python -m pytest ml/eval/tests
```

Windows PowerShell:

```powershell
.\.venv-test\Scripts\python.exe -B ml\eval\check_browser_parity.py
.\.venv-test\Scripts\python.exe -B ml\eval\check_browser_parity.py `
    --handover <private>\handover --npz-dir <private>\landmarks\val
.\.venv-legacy-fallback\Scripts\python.exe -B ml\eval\check_browser_parity.py `
    --handover <private>\handover --npz-dir <private>\landmarks\val
.\.venv-test\Scripts\python.exe -m pytest ml\eval\tests
```

The Windows commands were not run in this issue. The code reads and writes files as UTF-8, closes each temporary `.npz` before it is deleted, imports modules through file URLs and hashes `features.js` with CRLF normalised to LF. A test covers the CRLF case.

Chrome run (macOS): copy `frontend/` to a folder outside the repository, run `npm ci`, export the cases into its `public/` folder with `--export-browser-cases <copy>/public/sb84-browser-cases.json --random-clips 60`, start `npm run dev`, open the page in Chrome and paste the comparison snippet into the DevTools console. The snippet is kept with the private run notes, not in the repository.

`--out <private>/summary.json` writes an aggregate summary (no landmarks, features or file names) and refuses paths inside the repository that are not gitignored. `--export-browser-cases <private>/cases.json` writes synthetic cases with the Python results for a one-off Chrome run and exits.

## 12. Limits

- The full run was in Node. A subset of 133 synthetic cases was also run in desktop Chrome on macOS. The real clips, the SB-83 model and the capture session were not run in Chrome. Other browsers and mobile devices were not tested.
- Synthetic data, plus 58 real validation clips. The real clips cover only what the SB-62 extraction produced.
- Numeric parity only. Detector and extractor differences (SB-76) are not covered: in the app, the browser landmarks come from MediaPipe Tasks, not from the legacy extractor.
- Three-class closed-set model. No accuracy claim, no unknown-sign claim.
- Tested on macOS arm64 only. Windows, Linux and other NumPy versions were not tested.
- The chain bound B is a first-order bound; it is used as a test limit, not as a proof.

## 13. Acceptance criteria

| AC | Status | Evidence |
|---|---|---|
| AC-1: identical numeric sequences into Python and JavaScript; dimensions, ordering, normalisation, gap interpolation and resampling compared with a documented tolerance | Done | Sections 2-5; block and step comparison; mutation checks in section 8 |
| AC-2: normal input, short and long gaps, missing pose, capture-length boundaries, non-finite values; LR scores and classes on identical vectors | Done | Groups A-J and K; section 5 |
| AC-3: initial findings on 17 December, final findings by 18 December; no equivalence claim while material differences remain | Partly | Initial findings were shared on 18 December, not on 17 December. Final findings on 18 December. No material difference is open. The 6 validation-scope differences in section 6 have no numeric effect but remain open for Ege |
| AC-4: same-video / different-extractor comparison stays in SB-76 | Done | No video and no extractor used; section 1 |

**Conclusion.** For the tested inputs, the browser feature extraction and LR inference are equivalent to the Python training code within the tolerances in section 4, with NumPy 2.4.6 and 1.26.4. The validation-scope difference against SB-72 section 8 is open.

Restricted AUTSL material, the private model, the parity vectors, landmark files, feature vectors, sample identifiers and personal data are not part of this record.
