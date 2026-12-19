# SB-83 — Model and Python Environment Handover

- **Jira:** [SB-83](https://el-dili.atlassian.net/browse/SB-83)
- **Planned reviewer:** Kutay
- **Blocks:** [SB-74](https://el-dili.atlassian.net/browse/SB-74), [SB-75](https://el-dili.atlassian.net/browse/SB-75), [SB-76](https://el-dili.atlassian.net/browse/SB-76), [SB-84](https://el-dili.atlassian.net/browse/SB-84)
- **Depends on:** [SB-64](SB-64_Three_Class_Baseline.md) (model), [SB-62](SB-62_Pilot_Landmarks.md) (validation landmarks), [SB-50](SB-50_Landmark_Pipeline.md) (extraction), [SB-72](SB-72_Landmark_Feature_Contract.md) (feature contract), [SB-57](../benchmark/SB-57_Browser_Landmark_Benchmark.md) (Tasks model bundle)
- **Status:** Code, tests, private handover package and measurements done on 15 December 2026; review pending.

## 1. Scope

Included:

- A runtime model JSON for the SB-64 model without training sample IDs, with a version and a SHA-256 checksum.
- Private parity vectors for SB-74: feature vectors in, scaled values, logits and scores out.
- One command for SB-75: local video → SB-50 legacy extraction → SB-64 features → logistic regression scores.
- A setup check for the Python MediaPipe Tasks HolisticLandmarker (SB-76).
- Pinned requirements for a test environment, a legacy fallback and a Tasks environment, and a record of the mediapipe 0.10.9 availability problem.

Not included: the landmark-to-feature contract and 543/553 mapping (SB-72), browser code (SB-73, SB-74), measurement on a new person (SB-75), the legacy-vs-Tasks extraction comparison (SB-76) and landmark-sequence parity (SB-84). No model was retrained. Feature computation, normalisation, gap filling, resampling, model parameters and class order are unchanged.

### Files

| File | Purpose |
|---|---|
| `ml/train/handover.py` | `export-model`, `verify-baseline`, `export-vectors` |
| `ml/train/predict_video.py` | Video(s) → landmarks → features → scores (SB-75) |
| `ml/eval/check_tasks_setup.py` | Tasks HolisticLandmarker setup check (SB-76); prints counts only |
| `ml/train/train_baseline.py` | `predict` accepts a model without training IDs (minimal change) |
| `ml/train/tests/test_handover.py`, `test_predict_video.py` | 37 tests on fabricated data, no mediapipe (17 in the first commit, 7 added after the first PR #73 review, 13 after the second) |
| `ml/requirements-test.txt` | Test environment |
| `ml/eval/requirements-legacy-fallback.txt` | mediapipe 0.10.21 fallback |
| `ml/eval/requirements-tasks.txt` | mediapipe 1.3.0 Tasks environment |
| `ml/eval/requirements.txt` | Pins unchanged; comment added on 0.10.9 availability |
| `.gitignore` | Adds `.venv-*/`, `handover_out/`, `*.task` |

## 2. Environments

| Name | Purpose | Requirements file | Versions reported at runtime | OS | Status |
|---|---|---|---|---|---|
| SB-62 extraction (Ceren) | Original SB-62 landmark extraction | `ml/eval/requirements.txt` + local mediapipe wheel | Python 3.11.9, mediapipe 0.10.9, numpy 2.4.6, protobuf 3.20.3, opencv-python 5.0.0.93 and opencv-contrib-python 5.1.0.95 (both installed) | Windows | Original. Must be kept |
| SB-64 training (Ceren) | Original SB-64 training | `ml/train/requirements.txt` | Python 3.11.9, numpy 2.4.6, scikit-learn 1.9.1, scipy 1.17.1 | Windows | Original. Must be kept |
| Repo-root `.venv` (macOS) | SB-15/SB-50/SB-61 extraction | `ml/eval/requirements.txt` | From folder names only: mediapipe 0.10.9, numpy 2.4.6, protobuf 3.20.3, opencv-python 5.0.0.93, opencv-contrib-python 5.1.0.95 | macOS 15.6.1, arm64 | Preserved, not run: 426 of 7,599 files are offloaded to iCloud and did not download |
| test | MediaPipe-independent tests, `handover.py` | `ml/requirements-test.txt` | Python 3.11.4, numpy 2.4.6, opencv-python 5.0.0.93, scikit-learn 1.9.1, pytest 8.3.4 | macOS 15.6.1, arm64 | New, `pip check` clean |
| legacy fallback | Legacy extraction without 0.10.9 | `ml/eval/requirements-legacy-fallback.txt` | Python 3.11.4, mediapipe 0.10.21, numpy 1.26.4, OpenCV 4.11.0, protobuf 4.25.9, jax/jaxlib 0.7.1 | macOS 15.6.1, arm64 | New, works; see the `pip check` note below |
| rebuilt 0.10.9 | Same package set as the repo-root `.venv` | `ml/eval/requirements.txt` + cached wheel | Python 3.11.4, mediapipe 0.10.9, numpy 2.4.6, OpenCV 5.1.0, protobuf 3.20.3 | macOS 15.6.1, arm64 | New, rebuilt; not the original environment |
| tasks | Tasks HolisticLandmarker | `ml/eval/requirements-tasks.txt` | Python 3.11.4, mediapipe 1.3.0, numpy 2.4.6, OpenCV 5.0.0 | macOS 15.6.1, arm64 | New, `pip check` clean |

The original SB-62/SB-64 environments are on Ceren's Windows computer and must be kept: they are the only Windows environments with mediapipe 0.10.9. Their versions come from the two `pip freeze` files she supplied. The extraction environment has both `opencv-python` and `opencv-contrib-python` installed; both provide the `cv2` module, and the reported OpenCV version is 5.1.0.

**`pip check` note.** The mediapipe 0.10.21 and 0.10.9 wheels for macOS carry an `x86_64` tag in their `WHEEL` metadata, but their main native libraries are universal (x86_64 and arm64), and both import and run on arm64. pip 26.3.1 reports "mediapipe 0.10.21 is not supported on this platform" in the fallback environment. This is a metadata warning; the extraction runs.

## 3. mediapipe 0.10.9 availability

mediapipe 0.10.9 is no longer on PyPI, so `ml/eval/requirements.txt` cannot be installed in a clean environment. Existing environments that have it must be kept and must not be upgraded or recreated.

**Fallback: 0.10.21.** This is the newest release found with `mp.solutions.holistic`. It needs numpy < 2. `extract_landmarks.py` runs unchanged with it. It is a fallback, not an equivalent of 0.10.9.

**Rebuilt 0.10.9 (macOS only).** The pip HTTP cache on the macOS machine still held a mediapipe 0.10.9 wheel. Its contents (file list and CRCs) match the files installed in the repo-root `.venv`. pip rejects its `macosx_13_0_x86_64` file name on arm64. Workaround: copy the same bytes under the file name `mediapipe-0.10.9-cp311-cp311-macosx_11_0_universal2.whl` and install that file into the new environment only, with the remaining packages pinned to the `.venv` versions. The resulting package set equals that of `.venv`, and `from mediapipe.python.solutions import holistic` works. This is a rebuilt environment, not the original. The wheel is kept privately with its SHA-256; it is not a public download.

**Measured differences (3 clips).** Measured on the three AUTSL validation videos available on the macOS machine, one per class (DOKTOR, HASTANE, YARDIM), using x/y of pose 11–16 and of hands on frames where both runs detected them.

| Comparison | Frame count | Pose mask agreement | Hand mask agreement | Mean \|Δxy\| | Max \|Δxy\| | Max feature \|Δ\| | Same class | Max score \|Δ\| |
|---|---|---|---|---|---|---|---|---|
| 0.10.9 Windows (SB-62 `.npz`) vs rebuilt 0.10.9 macOS | same, 3/3 | 100% | 81.8–100% | 1.5e-4 – 4.2e-3 | 9.8e-2 | 1.04 | 3/3 | 4.0e-5 |
| rebuilt 0.10.9 macOS vs 0.10.21 macOS | same, 3/3 | 100% | 81.8–100% | 1.6e-4 – 2.8e-3 | 6.3e-2 | 0.53 | 3/3 | 3.3e-4 |
| 0.10.9 Windows vs 0.10.21 macOS | same, 3/3 | 100% | 90.9–100% | 1.8e-4 – 6.1e-3 | 8.6e-2 | 1.04 | 3/3 | 2.9e-4 |

Coordinates are normalised image units. The feature difference of about 1 comes from hand presence flags: a hand detected in one run and not in the other. Even the same mediapipe 0.10.9 differs between Windows and macOS by about as much as 0.10.21 differs from 0.10.9. Three clips do not establish equivalence. SB-75 must record which mediapipe version and OS produced its numbers.

## 4. Setup and commands

Run from the repository root. Each environment is separate. On this machine the environments were created outside the repository; teammates may use repo-root `.venv-*` folders, which are now gitignored.

macOS:

```bash
python3.11 -m venv .venv-test
.venv-test/bin/python -m pip install -r ml/requirements-test.txt
python3.11 -m venv .venv-legacy-fallback
.venv-legacy-fallback/bin/python -m pip install -r ml/eval/requirements-legacy-fallback.txt
python3.11 -m venv .venv-tasks
.venv-tasks/bin/python -m pip install -r ml/eval/requirements-tasks.txt
```

Windows (PowerShell):

```powershell
py -3.11 -m venv .venv-test
.\.venv-test\Scripts\python.exe -m pip install -r ml\requirements-test.txt
py -3.11 -m venv .venv-legacy-fallback
.\.venv-legacy-fallback\Scripts\python.exe -m pip install -r ml\eval\requirements-legacy-fallback.txt
py -3.11 -m venv .venv-tasks
.\.venv-tasks\Scripts\python.exe -m pip install -r ml\eval\requirements-tasks.txt
```

The Windows commands were not run in this issue.

**Tests: three separate commands** (in the test environment), plus the backend database tests:

```bash
python -m pytest ml/eval/tests
python -m pytest ml/train/tests
python -m pytest ml/data
cd backend/db && python -m unittest discover -s tests
```

They are separate because `test_pure_module_does_not_import_mediapipe_or_cv2` checks that importing `extract_landmarks` loads no `cv2`. In a single `pytest ml` process another test module has already imported `cv2`, so that test fails (1 failed, 221 passed). This is a test-isolation effect, not a code fault. The backend tests import their modules relative to `backend/db` and must be run from there.

**Handover commands** (`<private>` is a folder outside the repository):

```bash
python ml/train/handover.py verify-baseline --model <private>/sb64/all365/model.json \
    --val-dir <private>/landmarks/val --predictions <private>/sb64/all365/predictions.csv \
    --source-model <private>/sb64/all365/model.json
python ml/train/handover.py export-model --model <private>/sb64/all365/model.json \
    --version sb64-all365-v1 --out <private>/handover
python ml/train/handover.py export-vectors --model <private>/handover/runtime-model-sb64-all365-v1.json \
    --val-dir <private>/landmarks/val --out <private>/handover --per-class 2
```

`verify-baseline` runs every requested check, prints counts only, and exits with 1 if any check failed or could not be verified:

- `--predictions`: the sample ID sets of the local clips and of the CSV are compared in both directions. It prints the number of clips without a CSV row and of CSV rows without a local clip. Any difference, a duplicate `sample_id` row, a different predicted class, a non-finite stored or computed probability, or a difference above the 5e-5 rounding is a `FAILED` line.
- `--source-model`: separation has three outcomes. *Verified* means at least one training and one validation ID, every ID parsed as `signer<N>_sample<M>` (full match), and no shared signer or sample ID. *FAILED* means an overlap. *NOT VERIFIED* means an empty training list, no validation clip, a missing `train_sample_ids` field or an unparsed ID. An overlap and an unparsed ID are both reported. Only *verified* allows exit code 0.

**SB-75 command** (legacy environment; scikit-learn is not needed):

```bash
python ml/train/predict_video.py --videos VIDEO1.mp4 VIDEO2.mp4 \
    --model <private>/handover/runtime-model-sb64-all365-v1.json \
    --out <private>/sb75-out --results-json
```

Per video it prints status, frames, the percentage of frames with pose and with at least one hand, the three scores, the predicted label and its output folder. It warns if pose or both hands were never detected. A failed video is reported, the rest still run, and the exit code is then 1.

Output layout: each input gets its own numbered folder, in input order, so inputs with the same file name (for example `p1/1.mp4` and `p2/1.mp4`) never overwrite each other:

```text
<out>/video_01/<stem>.npz
<out>/video_02/<stem>.npz
<out>/results.json        (with --results-json)
```

Each `results.json` entry keeps the mapping: `index`, `output_dir` (for example `video_02`) and, without `--anonymise`, `input` (the path as given) and `npz` (relative to `--out`). `video` is the file name, or `video_NN` with `--anonymise`. A failed video keeps its index and folder, has status `failed` and no `npz`.

`--anonymise` prints `video_01`, `video_02`, … instead of file names. Neither the console nor `results.json` then contains an input path, file name or stem; an error message that names the input is replaced by a generic text. The `.npz` files on disk still have the original stem and metadata, so the output folder stays private.

A run never overwrites an earlier one. If `--out` already holds a `video_*` entry or `results.json`, the script prints a message, writes nothing and exits with code 2; choose a new `--out`. Other files in `--out` are left alone.

**SB-76 setup check** (Tasks environment). Get the model with `npm run fetch-model` in `benchmark/browser-landmarks` or with curl from the URL in `scripts/fetch-model.mjs`:

```bash
python ml/eval/check_tasks_setup.py --model holistic_landmarker.task --video VIDEO.mp4
```

## 5. Runtime model

| Item | Value |
|---|---|
| File | `runtime-model-sb64-all365-v1.json` (private) |
| Schema | `signbridge-lr-runtime/1` |
| Model version | `sb64-all365-v1` (SB-64 Experiment B, 365 training clips) |
| SHA-256 | `75e769786b3b853e3259b6e2ba7800cb6803f2bbb484970005a5a7f39e2bff19` |
| Source `model.json` SHA-256 | `77af2150b05ba906f23c2ca2a30923c05d1754d7d95dc455732da62e9995083e` |
| Classes (stored order) | `[52, 83, 211]` = DOKTOR, HASTANE, YARDIM |
| Features | 1,568 = 16 × 98 (SB-72) |

The file is built from an allow-list: schema, version, classes, labels, feature count, feature configuration, vector layout, dtype note, inference formula, training clip count, training Python/numpy/scikit-learn versions, source SHA-256, a closed-set note, `scaler_mean`, `scaler_scale`, `coef` and `intercept`. Left out of the source: `train_sample_ids`, `created_at`, the platform string, and any other key. Before writing, the export checks shapes (3 × 1568, 3, 1568, 1568), finite values, `scaler_scale` > 0 and the exact class order. It also refuses to write if the text contains an ID-like token, a training ID or a user path. After writing it reloads the file and checks that the parameters are exactly equal to the source (float64, full precision). The output is byte-identical for the same input and version.

The secondary model (Experiment A, `sb64-subset120-v1`, SHA-256 `96a52516b2b4eab4c13767a1960daca47b8d322b5da7ba86e2d8d2f7b9e0c339`) was exported and verified the same way but is not part of the handover package.

`train_baseline.py predict` now accepts a model without training IDs and prints `excluded from training: unknown (runtime model has no training IDs)` with exit code 0. With the full model its behaviour is unchanged, including exit code 3 for a training clip.

## 6. Parity vectors (SB-74)

| Item | Value |
|---|---|
| File | `parity-vectors-sb64-all365-v1.json` (private) |
| Schema | `signbridge-lr-parity/1` |
| SHA-256 | `f0ac2b92ba7c52ab5cdec74c4d90c86a773af303abd38632b72dd0ff0128343f` |
| Cases | 9: `case_01`–`case_06` from validation clips (2 per class), `case_07`–`case_09` fabricated (all zeros, all ones, standard normal with `default_rng(83)`) |

The header has schema, model version, runtime model SHA-256, class order, labels, the vector layout and the dtype note. The layout is 16 steps × 98: 12 arm (pose 11–16, x then y), 42 left hand, 42 right hand, 2 presence flags, time-major. Each case stores `features` (1,568), `scaled`, `logits`, `scores`, `predicted_class`, `source` (`validation-derived` or `fabricated`) and, for real cases, `true_class`. Real cases are chosen by a fixed rule: per class in stored order, sorted by sample ID, the first two. No sample ID or file name is in the file.

Features are float32 (as `clip_features` returns them). Each is written as the exact decimal of that float32 and converted to float64 before scaling. All other values are float64. Checked with Node v24.14.0: all 14,112 feature values parse to the same numbers (`Math.fround(x) === x`). A plain JavaScript float64 recomputation gives maximum differences of 0 (scaled), 3.6e-15 (logits) and 2.2e-16 (scores), with the same class in 9/9 cases.

**Handover confirmation.** Recipient: Kutay. Channel: private. Kutay confirmed receipt and both SHA-256 values. The files themselves are not attached to GitHub, Jira or Confluence.

**Suggested tolerance:** an absolute difference of 1e-9 on logits and scores, and an identical predicted class. Reason: float64 differences from summation order were about 1e-15 here, so 1e-9 leaves a wide margin. At the same time it is far below the 4-decimal display and would catch any wrong coefficient, scaler or class order. The final choice belongs to SB-74.

## 7. Results

All runs: 15 December 2026, branch `SB-83`, uncommitted working tree on top of `eb120a4`, macOS 15.6.1 on Apple M1 (arm64), Python 3.11.4.

**Tests** (test environment):

| Command | Result | Earlier reference |
|---|---|---|
| `pytest ml/eval/tests` | 176 passed | 176 |
| `pytest ml/train/tests` | 26 passed | 9; this issue adds 17 |
| `pytest ml/data` | 20 passed | 20 |
| `pytest ml` (one process, for comparison) | 1 failed, 221 passed | Same known isolation failure |
| `backend/db`: `python -m unittest discover -s tests` | 53 tests OK | – |

To check that the tests catch errors, the export was broken on purpose twice: once by keeping `train_sample_ids` and once by swapping two classes. Each time 5 tests failed. The code was then restored, and 26 tests passed again.

**Baseline** (`verify-baseline` on the 58 SB-62 validation clips, test environment):

| | Experiment B (all365) | Experiment A (subset120) |
|---|---|---|
| Correct / total | 58/58 | 57/58 |
| Confusion (52 / 83 / 211 rows) | 18,0,0 / 0,20,0 / 0,0,20 | 18,0,0 / 0,20,0 / 1,0,19 |
| Same class as `predictions.csv` | 58/58 | 58/58 |
| Max \|probability Δ\| vs `predictions.csv` (rounded to 4 decimals) | 4.65e-5 | 4.95e-5 |
| Runtime model gives the same results | Yes | Yes |

Both match SB-64. The differences are within the 5e-5 rounding of the stored values.

**Video run** (`predict_video.py`, the three AUTSL validation videos, one per class):

| Environment | Status | Predicted (true) | Frames with pose / with a hand |
|---|---|---|---|
| rebuilt 0.10.9 | 3/3 ok | DOKTOR (DOKTOR), HASTANE (HASTANE), YARDIM (YARDIM) | 100% / 86.7–100% |
| 0.10.21 fallback | 3/3 ok | DOKTOR (DOKTOR), HASTANE (HASTANE), YARDIM (YARDIM) | 100% / 85.0–100% |

Top scores were 0.9990–1.0000 in both environments. These clips are validation clips, so this shows that the command works end to end. It is not new-person evidence. The repo-root `.venv` was not run (section 2).

**Tasks setup check** (Tasks environment, one of the same videos): the model SHA-256 matches SB-57 (`e2dab611…c3f8`, 13,683,609 bytes). mediapipe 1.3.0 has no `mp.solutions`. In VIDEO mode with strictly increasing timestamps, all 47 frames were processed. Per detection: pose 33, face 478, left hand 21, right hand 21 landmarks (553 in total). Groups were found in 47, 47, 44 and 47 frames respectively. In the Python package each group is a flat list of landmarks, and an empty list means not detected. The JavaScript result nests each group in an outer list. This is a setup check only; extraction equivalence is SB-76's work.

### 7.1 After the PR #73 review

Review finding (reproduced): with the code of `227c877`, two inputs with the same file name in different folders wrote to the same `<stem>.npz`. The run exited with 0 and only one `.npz` remained. The fix gives every input its own `video_NN` folder (section 4).

All runs in this subsection: 15 December 2026, branch `SB-83`, uncommitted working tree on top of `227c877`, same machine and environments as above.

**Tests** (test environment):

| Command | Result |
|---|---|
| `pytest ml/eval/tests` | 176 passed |
| `pytest ml/train/tests` | 33 passed (26 before; 5 new `predict_video` tests, 2 new `verify-baseline` cases) |
| `pytest ml/data` | 20 passed |
| `backend/db`: `python -m unittest discover -s tests` | 53 tests OK |

The new `predict_video` tests use a mocked extractor that gives different landmarks to same-named inputs. They cover these cases:

- the same stem in two folders
- stems that differ only in case
- a failed video between two same-named videos
- a second run into the same `--out`, after which all existing files are byte-identical
- `--anonymise` with duplicate names and a failed video whose error names its path

Each test that writes `.npz` files checks that the scores of each entry are recomputed exactly from the `.npz` that entry lists. The same-stem test fails on the code of `227c877` (1 `.npz` instead of 2). When the fix was broken on purpose (every video written to the same folder), 4 tests failed. After the code was restored, all 33 passed.

`verify-baseline --source-model` now exits with 1 and prints a `FAILED: training and validation overlap` line if any signer or sample ID is shared. It is tested with fabricated overlapping IDs.

**Real runs:**

- `verify-baseline` for both models: unchanged. Experiment B 58/58, Experiment A 57/58, same class as `predictions.csv` 58/58, 0 shared signers and 0 shared sample IDs. Both exited with 0.
- The model and the vectors were not re-exported. Their SHA-256 values are still those in sections 5 and 6.
- `predict_video.py --anonymise` on the three validation videos, new output folders, rebuilt 0.10.9 and 0.10.21: 3/3 ok and the correct class in both, scores as in the table above. Exit code 0.
- Collision check: two different validation videos (DOKTOR and YARDIM) were copied under the same file name into two folders and run in one command, in both legacy environments. Exit code 0, two `.npz` files, predicted DOKTOR and YARDIM. Each entry's scores were recomputed exactly from its own `.npz` in the same environment; compared with the other `.npz`, the maximum difference was 1.00.
- A second run into an existing output folder: refused with exit code 2, nothing written.

### 7.2 After the second PR #73 review

Review findings (reproduced with the code of `becc4f2`, fabricated data): `verify-baseline` exited with 0 in each of these cases:

- one validation clip missing locally while the CSV was intact
- a duplicate CSV row
- a NaN probability in the CSV
- an empty training ID list
- an unparseable training or validation ID

The fix is described in section 4. The JSON formatting, the privacy check and the checksum writing are now shared by the model export and the vector export; the output bytes are unchanged.

All runs in this subsection: 15 December 2026, branch `SB-83`, uncommitted working tree on top of `becc4f2`, same machine and environments as above.

**Tests** (test environment):

| Command | Result |
|---|---|
| `pytest ml/eval/tests` | 176 passed |
| `pytest ml/train/tests` | 46 passed (33 before; 13 new) |
| `pytest ml/data` | 20 passed |
| `backend/db`: `python -m unittest discover -s tests` | 53 tests OK |

The 13 new tests cover these cases:

- a clip removed while the CSV stays intact
- a CSV row removed
- one ID only in the clips and another only in the CSV (equal set sizes)
- a duplicate CSV row
- a NaN probability
- an empty training list
- an unparseable training ID
- an unparseable validation ID
- an overlap together with an unparsed ID
- two failing checks in one run
- a full match (exit 0)
- full-match signer parsing
- the shared writer refusing an ID-like token for both exports

Each `verify-baseline` test asserts that no sample ID is printed. Each of the two fixes was broken on purpose once: comparing the ID sets in one direction only made 2 tests fail, and never reporting *NOT VERIFIED* made 5 tests fail. After the code was restored, all 46 passed.

**Real runs:**

- Every real training ID (365 and 120) and validation ID (58) parses with the full match.
- `verify-baseline` for both models: Experiment B 58/58, Experiment A 57/58. ID sets were equal in both directions (58 clips, 58 CSV rows), with the same class as `predictions.csv` for 58/58 clips. Signers: 31 training and 6 validation, 0 shared signers, 0 shared sample IDs, 0 unparsed IDs, separation verified. Both exited with 0.
- The same check on a temporary copy of the validation folder with one clip removed reported 1 CSV row without a local clip and exited with 1.
- The runtime model and the parity vectors were exported again into a new temporary folder. Both files and their `.sha256` files are byte-identical to the handover package, with the SHA-256 values in sections 5 and 6. The package was not changed.

## 8. Train/validation separation

Recomputed here from the source `model.json` files and the 58 validation `.npz` files:

| | all365 | subset120 |
|---|---|---|
| Training IDs | 365 | 120 |
| Hash of training IDs equals `train_ids_sha256` in SB-64 `metrics.json` | Yes | Yes |
| Distinct training signers | 31 | 31 |
| Distinct validation signers | 6 | 6 |
| Shared signers | 0 | 0 |
| Shared sample IDs | 0 | 0 |

Signer numbers are parsed from the AUTSL sample IDs (`signerX_sampleY`). SB-46 records that the provided splits have 31/6/6 non-overlapping signer IDs, and SB-60 records 31 training and 6 validation signers for the pilot classes. Signer IDs are dataset identifiers, not an independent identity check: the same person under two IDs would not be detected.

## 9. Data handling

- The runtime model, the parity vectors, the `.npz` files, the videos, `model.json`, `predictions.csv` and `metrics.json` stay outside Git, Jira and Confluence. The handover package is sent privately to Kutay, the SB-74 owner.
- The supplied `metrics.json` files contain an unredacted command line from before the path redaction was merged. They are not copied anywhere.
- All three scripts refuse to write inside the repository unless the path is gitignored. Their output to the terminal is aggregates only. `predict_video.py --anonymise` keeps input paths, file names and stems out of the console and `results.json`, including error messages. The `.npz` files it writes still carry the original stem and metadata, so its output folder is private. It never overwrites an earlier run.
- The handover folder was searched for `signer`, `sample` + digits, `_color`, user names, `/Users/` and `C:\`: 0 hits.
- The cached 0.10.9 wheel and its SHA-256 list are kept privately.

## 10. Limits

- Closed set of three classes: the model always returns DOKTOR, HASTANE or YARDIM and cannot say "none of these". Scores are softmax outputs, not calibrated confidence.
- Results cover 58 validation clips from 6 signers. They are validation results only; the test split was not used.
- The video run and version comparison cover 3 clips. They are not live-camera evidence and not new-person evidence.
- Clips with a different resolution or aspect ratio were not evaluated here.
- The repo-root `.venv` could not be run because files are offloaded to iCloud. The 0.10.9 results come from a rebuilt environment.
- Only the macOS commands were run; the Windows setup commands are untested here.

## 11. Acceptance criteria

| Criterion | Status | Evidence |
|---|---|---|
| AC-1 Python 3.11 requirements; MediaPipe-independent tests run separately; compare with the recorded baseline | Done, for review | Sections 2, 4, 7 |
| AC-2 Model/scaler coefficients as JSON with version and checksum; no dataset files | Done, for review | Section 5 |
| AC-3 Private example input/output vectors for SB-74 | Done: delivered privately to Kutay. Kutay confirmed receipt and both SHA-256 values. | Section 6 |
| AC-4 Preserve the original training environment; separate pinned legacy/Tasks environments | Done with a caveat: originals untouched (Windows) and repo-root `.venv` not modified but not runnable (iCloud); separate environments created | Sections 2, 3 |
| AC-5 Video → landmarks → features → LR command for SB-75; both extractor setups for SB-76 | Done on macOS (3 clips, legacy 0.10.9 rebuilt and 0.10.21; Tasks 1.3.0 setup check); not run on Windows | Sections 3, 7 |
| AC-6 Train/validation and signer separation evidence; model/vectors private; no training IDs in the runtime model | Done, for review | Sections 5, 8, 9 |
