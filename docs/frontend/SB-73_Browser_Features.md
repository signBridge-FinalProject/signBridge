# SB-73 browser feature extraction

[SB-73](https://el-dili.atlassian.net/browse/SB-73) implements the
[SB-72 feature contract](../datasets/SB-72_Landmark_Feature_Contract.md).

Call `extractFeatures(frames)` from [features.js](../../frontend/src/recognition/features.js)
once per completed clip. Pass chronological HolisticLandmarker results with
`poseLandmarks`, `leftHandLandmarks` and `rightHandLandmarks`. Each group is
`[]` when absent or a single list of 33 pose or 21 hand points wrapped in
an outer array. The module reads finite x/y coordinates, preserves left and
right labels and excludes face and world landmarks from the feature vector.
SB-77 also validates supplied face coordinates, z and visibility before extraction
([validation results](SB-77_Sign_to_Speech.md)). Empty clips, malformed
groups and invalid coordinates throw before inference.

The returned Float32Array contains 16 consecutive 98-value steps. Pass it
to the classifier before scaling. A valid vector alone does not establish
that the clip contains enough motion or a supported sign.

## Verification on 15 December 2026

Tested the SB-73 working tree based on `ff8d3ec`, features.js Git blob
`f399bce0c7b34f92687097918653cc39c72fd9f2`. Windows x64, Node 24.14.0,
npm 11.9.0, Python 3.12.14 and NumPy 2.3.5. The training environment pins
NumPy 2.4.6. These checks used synthetic data only.

Run from the repository root with frontend dependencies installed and
NumPy available to Python.

```sh
npm --prefix frontend test
npm --prefix frontend run build
python -B frontend/scripts/check-features.py
```

- 24 tests passed, 0 failed, 0 skipped. Six feature tests cover ordering,
  shoulder medians and fallbacks, missing groups, five vs six missing frames,
  edge gaps, fractional presence, single-frame repetition and invalid input.
- Production build passed. A separate Chrome 158 smoke check imported the
  module from Vite. One left hand at (0.75, 0.5) without pose or right hand
  produced 1568 float32 values, first hand x = 0.25 and flags (1, 0).
- The [ordering check](../../frontend/scripts/check-features.py) uses seed 73
  and compares every output position with Python `clip_features` for 1, 2,
  9, 16 and 37 frames. Maximum absolute error was 0 across 7840 values.
  Absolute and relative tolerances of 1e-6 allow small float32 rounding
  differences near zero and at larger magnitudes.

This check covers identical numeric input. Detector comparisons (SB-76),
independent parity checks including model scores (SB-84) and live capture
(SB-85) remain separate.
