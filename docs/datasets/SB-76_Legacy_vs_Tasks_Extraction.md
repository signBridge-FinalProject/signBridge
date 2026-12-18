# SB-76 — Legacy vs Tasks Landmark Extraction Comparison

- **Jira:** SB-76
- **Status:** Paired measurements recorded; interpretation and review pending
- **Target:** 17 December 2026 (Europe/Istanbul)
- **Planned reviewer:** Emir
- **Depends on:** SB-72, SB-83

## Scope

This issue measures compatibility between the legacy `mp.solutions.holistic` extractor and Python MediaPipe Tasks `HolisticLandmarker`. It does not change the SB-72 feature contract, retrain SB-64, or mandate a full Tasks migration.

The paired runner is [ml/eval/compare_extractors.py](../../ml/eval/compare_extractors.py). Synthetic tests are in [ml/eval/tests/test_compare_extractors.py](../../ml/eval/tests/test_compare_extractors.py).

## Commands

Run the comparison with the test environment as the coordinator and the two
SB-83 extractor environments as separate subprocesses. The coordinator never
imports either extractor's MediaPipe runtime. Each worker writes its own
environment/version record beside its private landmark artifact:

```powershell
.venv-test\Scripts\python.exe ml\eval\compare_extractors.py `
  --videos PRIVATE_CLIP_1.mp4 PRIVATE_CLIP_2.mp4 `
  --legacy-python .venv-legacy-fallback\Scripts\python.exe `
  --tasks-python .venv-tasks\Scripts\python.exe `
  --tasks-model PRIVATE_DIR\holistic_landmarker.task `
  --legacy-out PRIVATE_DIR\sb76\legacy `
  --tasks-out PRIVATE_DIR\sb76\tasks `
  --report-out PRIVATE_DIR\sb76\report `
  --model PRIVATE_DIR\runtime-model-sb64-all365-v1.json `
  --anonymise
```

A matched native 1280×720 clip is supplied separately:

```powershell
.venv-test\Scripts\python.exe ml\eval\compare_extractors.py `
  --videos PRIVATE_CLIP.mp4 `
  --matched-1280x720 PRIVATE_1280X720_CLIP.mp4 `
  --legacy-python .venv-legacy-fallback\Scripts\python.exe `
  --tasks-python .venv-tasks\Scripts\python.exe `
  --tasks-model PRIVATE_DIR\holistic_landmarker.task `
  --legacy-out PRIVATE_DIR\sb76\legacy `
  --tasks-out PRIVATE_DIR\sb76\tasks `
  --report-out PRIVATE_DIR\sb76\report `
  --model PRIVATE_DIR\runtime-model-sb64-all365-v1.json `
  --anonymise
```

The runner refuses to write private outputs inside a repository location that is not ignored. `--anonymise` replaces report labels with `clip_01`, `clip_02`, and `matched_1280x720`.

## Metrics

For each identical permitted clip, the private report records:

- source resolution and frame counts;
- legacy/Tasks pose and hand presence coverage;
- pose indices 11–16 normalized x/y absolute differences;
- left-hand and right-hand normalized x/y absolute differences for frames detected by both extractors;
- raw matched pose-arm (x/y/z/visibility) and hand (x/y/z) vector differences, excluding face because SB-72 does not define a face-index mapping;
- unchanged SB-72 1568-value `clip_features` absolute differences;
- SB-64 LR scores, predicted classes, and prediction agreement;
- mean, median, p95, maximum and count for coordinate/feature differences;
- actual per-worker Python `sys.prefix`, Python, MediaPipe, OpenCV and NumPy versions, tested git revision, Tasks model SHA-256 and model size;
- native 1280×720 status. A clip at another resolution is explicitly reported as `not_matched_1280x720` and is not mislabeled as an aspect-ratio match.

## Measurement Status

### Initial findings (16 December 2026)

No SB-76 paired extraction evidence was present in the repository or the supplied SB-83 handover archive. The archive has the private SB-64 runtime model and parity vectors, but no validation video or Tasks model bundle. The workspace has no Tasks interpreter or model bundle. The workspace's SB-83 legacy fallback reports Python 3.11.9, MediaPipe 0.10.21, OpenCV 4.11.0 and NumPy 1.26.4.

An available handover smoke video is 512×512 and has no documented permission basis in the project records. It was not used. No initial coordinate, feature, coverage or LR-agreement values are claimed.

### Findings and measurement status (17–18 December 2026)

**Initial single-clip result (18 December 2026).** With Emir's permission confirmed for the Desktop validation color clip, one 512×512 video was processed successfully by both workers: 54 paired frames. A first attempt exposed that Tasks may return `visibility=None`; the converter now uses the documented fallback value 1.0 in that case, and the rerun completed. The private SB-64 LR runtime model was recovered from the Desktop handover archive, schema-validated, and kept outside the repository. The SB-57 Tasks model checksum matched. Results below are scoped to this single clip. The later Downloads handover run below supplies the multi-clip and native 1280×720 measurements.

| Metric (single 512×512 clip) | Count | Mean | Median | P95 | Maximum |
|---|---:|---:|---:|---:|---:|
| Pose indices 11–16 x/y absolute difference | 648 | 0.005638 | 0.003580 | 0.021155 | 0.084967 |
| Left hand x/y, frames detected by both | 1,848 | 0.002115 | 0.000082 | 0.008620 | 0.090030 |
| Right hand x/y, frames detected by both | 2,268 | 0.000039 | 0.000022 | 0.000108 | 0.002081 |
| Raw matched pose/hand vector absolute difference | 7,470 | 0.005129 | 0.000063 | 0.023344 | 0.403880 |
| SB-72 feature vector absolute difference | 1,568 | 0.018418 | 0.009444 | 0.057928 | 0.221521 |

Pose and face presence agreement were 100%. Left-hand agreement was 96.30% (legacy coverage 85.19%, Tasks 81.48%); right-hand agreement and both coverage values were 100%. LR predicted class agreement was 1/1 (100%); the maximum absolute score difference was 0.041845. These figures are one-clip observations and do not establish general compatibility.

**Single-clip provenance:** that initial JSON recorded HEAD `d67b35ce` with a dirty working tree because the `visibility=None` fix was still local; the same implementation was subsequently committed as `030f3b5`. Worker versions and Tasks model checksum are recorded in the later run provenance below.

**Multi-clip aggregate (18 December 2026).** The same approved Desktop example package supplied three color clips from its train, validation and test folders. All three processed successfully at 512×512, for 152 paired frames total. The metrics below are unweighted means of per-clip means; maxima are the largest per-clip maxima. Coverage is the mean of per-clip percentages.

| Metric | Clips with values | Total values | Mean of clip means | Maximum clip maximum |
|---|---:|---:|---:|---:|
| Pose indices 11–16 x/y absolute difference | 3 | 1,824 | 0.005891 | 0.084967 |
| Left hand x/y, frames detected by both | 3 | 5,544 | 0.004400 | 0.107718 |
| Right hand x/y, frames detected by both | 3 | 5,880 | 0.000373 | 0.020707 |
| Raw matched pose/hand vector absolute difference | 3 | 20,784 | 0.006489 | 0.441684 |
| SB-72 feature vector absolute difference | 3 | 4,704 | 0.032260 | 0.741557 |

| Landmark group | Presence agreement | Legacy coverage | Tasks coverage |
|---|---:|---:|---:|
| Pose | 100.00% | 100.00% | 100.00% |
| Face | 100.00% | 100.00% | 100.00% |
| Left hand | 95.66% | 89.64% | 86.85% |
| Right hand | 92.73% | 99.39% | 93.33% |

LR predicted class agreement was 3/3 (100%); the maximum absolute score difference across clips was 0.041845. This is prediction agreement on these clips, not an accuracy result. The three-clip aggregate includes the separately reported single validation-clip result above, which remains scoped to that clip.

**Run provenance:** tested commit `030f3b5f621aed91921b5c4b65c0dd5a3fc4201f`; working tree clean. The coordinator used Python 3.11.9/NumPy 2.4.6. Legacy used Python 3.11.9, MediaPipe 0.10.21, OpenCV 4.11.0 and NumPy 1.26.4. Tasks used Python 3.11.9, MediaPipe 1.3.0, OpenCV 5.0.0 and NumPy 2.4.6. Tasks model SHA-256 was `e2dab61191e2dcd0a15f943d8e3ed1dce13c82dfa597b9dd39f562975a50c3f8` (13,683,609 bytes). The anonymised JSON report and per-frame artifacts remain in a temporary directory outside the repository. All checked Desktop color clips were 512×512; no native 1280×720 clip was available.

**Implementation revision:** commit `27e1c3e` contains the reviewed environment-identity fix. The comparison runner checks that worker processes expose the expected APIs, records each worker's own `sys.prefix`, Python/MediaPipe/OpenCV/NumPy versions and revision, and validates that the worker prefixes identify separate environments. Executable symlinks may resolve to a shared base Python binary, so resolved executable paths are not used as environment identity. Commit `030f3b5` handles Tasks `visibility=None`; the follow-up review independently ran all 13 synthetic SB-76 tests on that commit, including both regressions, and all passed.

**Known context, not SB-76 evidence:** SB-83 measured legacy-only differences across MediaPipe 0.10.9/0.10.21 and operating systems on three validation clips. It found hand-mask agreement as low as 81.8%, coordinate differences up to 0.098 normalized units, and maximum score differences up to 3.3e-4 for the 0.10.21-vs-rebuilt-0.10.9 comparison. Those results do not compare Tasks and must not be used as Tasks compatibility estimates.

**Downloads handover run (18 December 2026).** The six user-provided videos were processed successfully, for 729 paired frames. Three were native 1280×720; one was supplied through `--matched-1280x720`. The other three were 802×922, 814×860 and 782×994. Metrics are unweighted means of per-clip means; maxima are the largest per-clip maxima. Coverage is the mean of per-clip percentages.

| Metric | Clips with values | Total values | Mean of clip means | Maximum clip maximum |
|---|---:|---:|---:|---:|
| Pose indices 11–16 x/y absolute difference | 6 | 8,748 | 0.013619 | 0.301904 |
| Left hand x/y, frames detected by both | 4 | 10,626 | 0.003504 | 0.282488 |
| Right hand x/y, frames detected by both | 6 | 15,498 | 0.001847 | 0.104227 |
| Raw matched pose/hand vector absolute difference | 6 | 56,682 | 0.018828 | 1.052816 |
| SB-72 feature vector absolute difference | 6 | 9,408 | 0.032154 | 1.625870 |

| Landmark group | Presence agreement | Legacy coverage | Tasks coverage |
|---|---:|---:|---:|
| Pose | 100.00% | 100.00% | 100.00% |
| Face | 100.00% | 100.00% | 100.00% |
| Left hand | 96.99% | 40.15% | 39.49% |
| Right hand | 98.36% | 54.24% | 55.58% |

LR predicted class agreement was 5/6 (83.33%); maximum absolute score difference was 0.056289. All three native 1280×720 clips agreed (3/3); the sole disagreement was among the non-1280 clips. This is prediction agreement, not classification accuracy. These six clips and the separate 512×512 example package are small samples and do not establish compatibility across the full dataset or other capture conditions.

**Run provenance:** tested commit `030f3b5f621aed91921b5c4b65c0dd5a3fc4201f`; the working tree was dirty only because the measurement documentation was being updated (implementation and tests match the commit). The coordinator used Python 3.11.9/NumPy 2.4.6. Legacy used Python 3.11.9, MediaPipe 0.10.21, OpenCV 4.11.0 and NumPy 1.26.4. Tasks used Python 3.11.9, MediaPipe 1.3.0, OpenCV 5.0.0 and NumPy 2.4.6. Tasks model SHA-256 was `e2dab61191e2dcd0a15f943d8e3ed1dce13c82dfa597b9dd39f562975a50c3f8` (13,683,609 bytes). The anonymised JSON report and per-frame artifacts remain in a temporary directory outside the repository.

**Integration implications:** retain the current legacy extractor for the demo and treat Tasks as experimental pending interpretation of the observed coordinate, coverage, feature and LR differences. The six-clip Downloads set includes the required native 1280×720 case; its three native clips agreed on LR predictions, while one non-native clip disagreed. Options include keeping legacy for this demo, adding only an explicitly measured compatibility mapping without changing SB-72 preprocessing, or separately revalidating Tasks before deciding whether migration is justified. Retraining and full migration are not automatic outcomes.

Initial findings were not shareable on 16 December because no paired evidence was available. The blocker record was supplemented on 18 December with one scoped single-clip result, a three-clip 512×512 aggregate and a six-clip Downloads aggregate including three native 1280×720 cases. AC-3 findings are recorded for review.

| Acceptance criterion | Status | Evidence |
|---|---|---|
| AC-1: paired permitted clips, coordinates, coverage, features and LR agreement | **Measured** | Three paired 512×512 clips and six user-provided Downloads clips measured. Aggregate coordinates, coverage, features and LR agreement are reported above. The initial single-clip finding remains scoped to that clip. |
| AC-2: matched 1280×720 test | **Measured** | Three native 1280×720 clips processed in the Downloads run; one was designated the matched case. |
| AC-3: initial/final findings and escalation | **Recorded; review pending** | Single-clip result, both aggregate sets, tested revision, worker environments, limitations and integration implications are recorded above. |
| AC-4: SB-83 working environments | **Implementation addressed; measurement exercised** | Runner records and compares worker `sys.prefix`, retains role/API and version checks, and pins legacy MediaPipe to 0.10.9/0.10.21, Tasks to 1.3.0, and the SB-57 model checksum. The symlink regression covers distinct venvs sharing one base binary. Both local worker environments, matching SB-57 model and schema-valid private SB-64 LR model were used in the run above. |

**Local validation:** the follow-up review independently ran all 13 synthetic SB-76 tests on `030f3b5`; all passed. These are code checks, not extraction-equivalence findings.

## Privacy and Review

Restricted AUTSL material, private runtime/model assets, source filenames, sample identifiers, personal data and frame-level landmarks must not be copied into public Jira, Confluence or Git evidence. Private frame-level artifacts remain outside the repository; public records contain aggregate metrics only.

Implementation and public findings require independent review by Emir before merge. Integration-blocking differences should be escalated with options, including compatibility-layer, fallback, revalidation and migration options. The final decision must not automatically mandate retraining or a full Tasks migration.
