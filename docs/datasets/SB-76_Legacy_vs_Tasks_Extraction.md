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

Run the comparison only in the private working environments supplied by SB-83:

```powershell
.venv-legacy-fallback\Scripts\python.exe ml\eval\compare_extractors.py `
  --videos PRIVATE_CLIP_1.mp4 PRIVATE_CLIP_2.mp4 `
  --tasks-model PRIVATE_DIR\holistic_landmarker.task `
  --legacy-out PRIVATE_DIR\sb76\legacy `
  --tasks-out PRIVATE_DIR\sb76\tasks `
  --report-out PRIVATE_DIR\sb76\report `
  --model PRIVATE_DIR\runtime-model-sb64-all365-v1.json `
  --anonymise
```

A matched native 1280×720 clip is supplied separately:

```powershell
.venv-legacy-fallback\Scripts\python.exe ml\eval\compare_extractors.py `
  --videos PRIVATE_CLIP.mp4 `
  --matched-1280x720 PRIVATE_1280X720_CLIP.mp4 `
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
- raw 1662-value absolute differences after Tasks compatibility mapping;
- unchanged SB-72 1568-value `clip_features` absolute differences;
- optional SB-64 LR scores, predicted classes, and prediction agreement;
- mean, median, p95, maximum and count for coordinate/feature differences;
- environment, git revision, Tasks model SHA-256 and model size;
- native 1280×720 status. A clip at another resolution is explicitly reported as `not_matched_1280x720` and is not mislabeled as an aspect-ratio match.

## Measurement Status

Initial findings: pending local permitted clips and private model assets.

Final findings: pending paired execution on 17 December 2026.

No retraining or migration recommendation is made until measurements are recorded and independently reviewed.

## Privacy and Review

Restricted AUTSL material, private runtime/model assets, source filenames, sample identifiers, personal data and frame-level landmarks must not be copied into public Jira, Confluence or Git evidence. Private frame-level artifacts remain outside the repository; public records contain aggregate metrics only.

Implementation and public findings require independent review by Emir before merge. Integration-blocking differences should be escalated with options, including compatibility-layer, fallback, revalidation and migration options. The final decision must not automatically mandate retraining or a full Tasks migration.
