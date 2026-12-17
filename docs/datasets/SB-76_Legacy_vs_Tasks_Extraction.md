# SB-76 — Legacy vs Tasks Landmark Extraction Comparison

- **Jira:** SB-76
- **Status:** Implementation in progress; private measurement pending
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

### Final findings (17 December 2026)

**Partial paired result (18 December 2026).** With Emir's permission confirmed for the Desktop validation color clip, one 512×512 video was processed successfully by both workers: 54 paired frames. A first attempt exposed that Tasks may return `visibility=None`; the converter now uses the documented fallback value 1.0 in that case, and the rerun completed. The private SB-64 LR runtime model was recovered from the Desktop handover archive, schema-validated, and kept outside the repository. The SB-57 Tasks model checksum matched. Results below are for this single clip only; no 1280×720 clip was found among the Desktop `datasetExample` color videos, so AC-2 remains blocked and this is not the requested multi-clip aggregate.

| Metric (single 512×512 clip) | Count | Mean | Median | P95 | Maximum |
|---|---:|---:|---:|---:|---:|
| Pose indices 11–16 x/y absolute difference | 648 | 0.005638 | 0.003580 | 0.021155 | 0.084967 |
| Left hand x/y, frames detected by both | 1,848 | 0.002115 | 0.000082 | 0.008620 | 0.090030 |
| Right hand x/y, frames detected by both | 2,268 | 0.000039 | 0.000022 | 0.000108 | 0.002081 |
| Raw matched pose/hand vector absolute difference | 7,470 | 0.005129 | 0.000063 | 0.023344 | 0.403880 |
| SB-72 feature vector absolute difference | 1,568 | 0.018418 | 0.009444 | 0.057928 | 0.221521 |

Pose and face presence agreement were 100%. Left-hand agreement was 96.30% (legacy coverage 85.19%, Tasks 81.48%); right-hand agreement and both coverage values were 100%. LR predicted class agreement was 1/1 (100%); the maximum absolute score difference was 0.041845. These figures are one-clip observations and do not establish general compatibility.

**Run provenance:** tested HEAD `d67b35ce`; the working tree was dirty because the `visibility=None` fix and this report update were uncommitted. The coordinator used Python 3.11.9/NumPy 2.4.6. Legacy used Python 3.11.9, MediaPipe 0.10.21, OpenCV 4.11.0 and NumPy 1.26.4. Tasks used Python 3.11.9, MediaPipe 1.3.0, OpenCV 5.0.0 and NumPy 2.4.6. Tasks model SHA-256 was `e2dab61191e2dcd0a15f943d8e3ed1dce13c82dfa597b9dd39f562975a50c3f8` (13,683,609 bytes). The anonymised JSON report and per-frame artifacts remain in a temporary directory outside the repository.

**Implementation revision:** commit `27e1c3e` contains the reviewed environment-identity fix. The comparison runner checks that worker processes expose the expected APIs, records each worker's own `sys.prefix`, Python/MediaPipe/OpenCV/NumPy versions and revision, and validates that the worker prefixes identify separate environments. Executable symlinks may resolve to a shared base Python binary, so resolved executable paths are not used as environment identity. The review reported all 13 synthetic SB-76 tests passing on `27e1c3e`, including the separate-venv symlink regression. A later local change handles `visibility=None` from Tasks and was exercised by the successful paired run above; the synthetic suite has not been rerun on that local change.

**Known context, not SB-76 evidence:** SB-83 measured legacy-only differences across MediaPipe 0.10.9/0.10.21 and operating systems on three validation clips. It found hand-mask agreement as low as 81.8%, coordinate differences up to 0.098 normalized units, and maximum score differences up to 3.3e-4 for the 0.10.21-vs-rebuilt-0.10.9 comparison. Those results do not compare Tasks and must not be used as Tasks compatibility estimates.

**Integration implications:** retain the current legacy extractor for the demo and treat Tasks as experimental pending more permitted clips and the matched 1280×720 measurement. The one-clip coordinate, coverage, feature and LR results above are preliminary and do not establish general compatibility. If a broader paired run reveals an integration blocker, options are to keep legacy for this demo, add only an explicitly measured compatibility mapping without changing SB-72 preprocessing, or separately revalidate Tasks and then decide whether migration is justified. Retraining and full migration are not automatic outcomes.

Initial findings were not shareable on 16 December because no paired evidence was available. The 17 December blocker record was supplemented with the one-clip partial result on 18 December; AC-3 remains incomplete until the multi-clip and 1280×720 measurements are recorded.

| Acceptance criterion | Status | Evidence |
|---|---|---|
| AC-1: paired permitted clips, coordinates, coverage, features and LR agreement | **Partial** | One permitted 512×512 clip measured; one-clip metrics are in the partial paired result above. More permitted clips are needed for the requested aggregate. |
| AC-2: matched 1280×720 test | **Blocked** | No permitted native 1280×720 clip was found among the available Desktop color videos; supply an approved clip to complete this criterion. |
| AC-3: initial/final findings and escalation | **Incomplete** | One-clip findings and limits are recorded above; requested 1280×720 and multi-clip results remain outstanding. |
| AC-4: SB-83 working environments | **Implementation addressed; measurement exercised** | Runner records and compares worker `sys.prefix`, retains role/API and version checks, and pins legacy MediaPipe to 0.10.9/0.10.21, Tasks to 1.3.0, and the SB-57 model checksum. The symlink regression covers distinct venvs sharing one base binary. Both local worker environments, matching SB-57 model and schema-valid private SB-64 LR model were used in the run above. |

**Local validation:** 13 synthetic SB-76 tests pass, as reported in the review of `27e1c3e`. These are code checks, not extraction-equivalence findings.

## Privacy and Review

Restricted AUTSL material, private runtime/model assets, source filenames, sample identifiers, personal data and frame-level landmarks must not be copied into public Jira, Confluence or Git evidence. Private frame-level artifacts remain outside the repository; public records contain aggregate metrics only.

Implementation and public findings require independent review by Emir before merge. Integration-blocking differences should be escalated with options, including compatibility-layer, fallback, revalidation and migration options. The final decision must not automatically mandate retraining or a full Tasks migration.
