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

**Blocked, not measured (workspace check, 18 December 2026).** The workspace now contains the SB-83 legacy fallback and Tasks environments, and `benchmark/browser-landmarks/public/models/holistic_landmarker.task` matches the pinned SB-57 SHA-256. No permitted validation clips or private SB-64 LR runtime model were found in the workspace. Without permitted clips AC-1/AC-2 paired extraction cannot run; without the LR runtime model, prediction agreement cannot be measured. The available 512×512 handover smoke video still has no documented permission basis and was not used. No paired aggregate or LR-agreement values are claimed.

**Implementation revision:** commit `27e1c3e` contains the reviewed environment-identity fix. The comparison runner checks that worker processes expose the expected APIs, records each worker's own `sys.prefix`, Python/MediaPipe/OpenCV/NumPy versions and revision, and validates that the worker prefixes identify separate environments. Executable symlinks may resolve to a shared base Python binary, so resolved executable paths are not used as environment identity. Per the follow-up review, all 13 synthetic SB-76 tests pass, including the regression for separate venv interpreter symlinks to one base binary. No real-media measurement has been run.

**Known context, not SB-76 evidence:** SB-83 measured legacy-only differences across MediaPipe 0.10.9/0.10.21 and operating systems on three validation clips. It found hand-mask agreement as low as 81.8%, coordinate differences up to 0.098 normalized units, and maximum score differences up to 3.3e-4 for the 0.10.21-vs-rebuilt-0.10.9 comparison. Those results do not compare Tasks and must not be used as Tasks compatibility estimates.

**Integration implications:** retain the current legacy extractor for the demo and treat Tasks as experimental until paired permitted clips and the private SB-64 LR runtime model are available for measurement. If a future paired run reveals an integration blocker, options are to keep legacy for this demo, add only an explicitly measured compatibility mapping without changing SB-72 preprocessing, or separately revalidate Tasks and then decide whether migration is justified. Retraining and full migration are not automatic outcomes. Current uncertainty is complete for legacy-versus-Tasks compatibility: coordinates, hand coverage, feature vectors, LR agreement and 1280×720 behavior remain unmeasured.

Initial findings were not shareable on 16 December because no paired evidence was available; final findings on 17 December are this blocker record, not a measured result. AC-3 measurement delivery is therefore incomplete.

| Acceptance criterion | Status | Evidence |
|---|---|---|
| AC-1: paired permitted clips, coordinates, coverage, features and LR agreement | **Blocked** | No permitted validation source clips were found in the repository or supplied handover; no paired run was made. |
| AC-2: matched 1280×720 test | **Blocked** | No documented permitted 1280×720 source clip was found in the repository or supplied handover. |
| AC-3: initial/final findings and escalation | **Incomplete** | The blocker and non-mandatory integration options are recorded here; no initial measurement was shared on 16 December. |
| AC-4: SB-83 working environments | **Implementation addressed; measurement blocked** | Runner records and compares worker `sys.prefix`, retains the role/API and version checks, and pins legacy MediaPipe to 0.10.9/0.10.21, Tasks to 1.3.0, and the SB-57 model checksum. A regression covers separate POSIX venv interpreter symlinks to one base binary. On 18 December 2026 the local legacy fallback (Python 3.11.9, MediaPipe 0.10.21, OpenCV 4.11.0, NumPy 1.26.4), Tasks environment (Python 3.11.9, MediaPipe 1.3.0, OpenCV 5.0.0, NumPy 2.4.6), and matching SB-57 model were present. Permitted source clips are still missing. |

**Local validation:** 13 synthetic SB-76 tests pass, as reported in the review of `27e1c3e`. These are code checks, not extraction-equivalence findings.

## Privacy and Review

Restricted AUTSL material, private runtime/model assets, source filenames, sample identifiers, personal data and frame-level landmarks must not be copied into public Jira, Confluence or Git evidence. Private frame-level artifacts remain outside the repository; public records contain aggregate metrics only.

Implementation and public findings require independent review by Emir before merge. Integration-blocking differences should be escalated with options, including compatibility-layer, fallback, revalidation and migration options. The final decision must not automatically mandate retraining or a full Tasks migration.
