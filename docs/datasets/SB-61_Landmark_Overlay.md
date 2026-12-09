# SB-61 - Hand Landmark Overlay and Frame Alignment Check

**Jira:** [SB-61](https://el-dili.atlassian.net/browse/SB-61)
**Recorded:** 8 December 2026, updated 9 December 2026 after review and for SB-66 (Türkiye time)
**Status:** Merged into main through PR #59 after review (output destinations, verification bounds and run isolation, strict configuration). Missing-hand handling and the demo walkthrough are completed in [SB-66_Missing_Hand_Demo.md](SB-66_Missing_Hand_Demo.md).

## 1. Purpose and scope

SB-61 adds a command that draws the hand landmarks stored by the SB-50 pipeline ([SB-50_Landmark_Pipeline.md](SB-50_Landmark_Pipeline.md)) back onto the source video. It lets a reviewer see that the `.npz` rows line up with the video frames and that the hand positions look plausible across a sign.

In scope:

- `ml/eval/visualize_landmarks.py`: overlay CLI with a frame-alignment verification mode
- `HAND_CONNECTIONS` (21-point hand skeleton) added to `ml/eval/landmark_layout.py`; existing SB-50 definitions and behaviour are unchanged
- `ml/eval/tests/test_visualize_landmarks.py`: pytest, synthetic video and `.npz` generated inside the test
- `.gitignore` entries for overlay outputs (`*.mp4`, `overlay_out/`, `sb61_out/`)

Out of scope: missing-hand handling beyond "do not draw a hand with mask 0" (missing-state indicators, stale-state and resume checks and the demo walkthrough are in SB-66: [SB-66_Missing_Hand_Demo.md](SB-66_Missing_Hand_Demo.md)), pose/face drawing, and integration into the app or the classifier (Sprint 6).

## 2. Clip permission basis

1. **Source.** The development clips `630-02_cr_0.1.mp4` and `711-01_cr_0.1.mp4` are taken from the publicly accessible Güncel TİD Sözlüğü (tidsozluk.aile.gov.tr).
2. **Basis.** Per the Software Engineering department head's guidance to the team, using existing, publicly available data for non-commercial academic purposes within the SignBridge-TR senior project requires no additional permission. This covers these development clips.
3. **Scope.** The clips are used only for local development and verification of the SB-50 / SB-61 / SB-66 landmark tooling.
4. **Non-commercial.** SignBridge-TR is an academic project; the clips are never used commercially.
5. **Handling.** The clips and all derived data (`.npz`, MP4, PNG, CSV, JSON) are kept outside the repository and are not redistributed publicly. Verification images and reports derived from the clips are shared with the team only as attachments on the team-restricted Jira issues (SB-61, SB-66).
6. **No new recordings.** No new recordings of people are made for this work.

## 3. Requirements

Same environment as SB-50 (`ml/eval/requirements.txt`, unchanged). No new dependency; only the Python standard library, NumPy and OpenCV are used, with `pathlib` for all path handling (Windows and macOS).

| Package | Pinned | Reported at runtime |
|---|---|---|
| Python | 3.11.4 | 3.11.4 |
| opencv-python | 5.0.0.93 | `cv2.__version__` = 5.1.0 |
| numpy | 2.4.6 | 2.4.6 |
| pytest (tests only, `requirements-dev.txt`) | 8.3.4 | 8.3.4 |

mediapipe is **not** imported by this tool; the hand skeleton is a constant in `landmark_layout.py`. `git` is used, if installed, to detect checkouts and ignored paths (Section 4, output guard).

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r ml/eval/requirements-dev.txt
```

On Windows, use `py -3.11 -m venv .venv` and `.venv\Scripts\python` in place of `.venv/bin/python`.

## 4. How to run

Inputs are one video and the `.npz` that SB-50 wrote for it. Placeholders:

- `<SB50_DEV_DIR>`: folder with the development videos
- `<SB50_OUT_DIR>`: SB-50 output folder (the `.npz` files are directly in it)
- `<SB61_OUT_DIR>`: overlay output root, **outside any git checkout** (or gitignored)

Evidence run on 630-02 with the contact sheet frames and the frame-alignment check:

```bash
.venv/bin/python ml/eval/visualize_landmarks.py \
    --video <SB50_DEV_DIR>/630-02_cr_0.1.mp4 \
    --landmarks <SB50_OUT_DIR>/630-02_cr_0.1.npz \
    --out <SB61_OUT_DIR> \
    --scale 4 --frames 8 10 13 16 20 26 32 38 --draw both \
    --verify-frames 10 18
```

Robustness run on 711-01 (default frames):

```bash
.venv/bin/python ml/eval/visualize_landmarks.py \
    --video <SB50_DEV_DIR>/711-01_cr_0.1.mp4 \
    --landmarks <SB50_OUT_DIR>/711-01_cr_0.1.npz \
    --out <SB61_OUT_DIR>
```

The console prints the wrist table for each verify frame and the path of the new run directory.

### Arguments

| Argument | Meaning |
|---|---|
| `--video` | Source video file. Required (here or in the config) |
| `--landmarks` | SB-50 `.npz` for the same video. Required |
| `--out` | Output root. Each run writes to `<out>/<video stem>/<run id>/`. Required |
| `--scale` | Integer upscaling factor, default 4 (the clips are 162x108) |
| `--frames i ...` | Frames saved as PNGs and placed on the contact sheet. Default: 8 evenly spaced drawn frames |
| `--draw` | `landmarks` (points + skeleton), `bbox` (box + label) or `both` (default) |
| `--verify-frames i ...` | Frames for the raw-vs-overlay PNG and the wrist printout |
| `--grid-cols` | Contact sheet columns, default 4 |
| `--allow-frame-mismatch` | Warn instead of failing when frame counts differ; only the overlapping frames are drawn |
| `--run-id` | Name of the new run directory. Default: UTC timestamp plus a random suffix, e.g. `20261209T170247Z-8f5619`. Must not exist yet |
| `--config FILE.json` | Optional JSON config (below) |

### JSON config (strict)

Command-line values take precedence over the config file, which takes precedence over the defaults. Relative paths in the config are resolved against the config file's folder. No path is hardcoded in the code. Every key is type-checked, and a wrong type or an unknown key stops the run with exit code 1 and a message naming the key:

| Key | Required JSON type |
|---|---|
| `video`, `landmarks`, `out` | non-empty string |
| `scale`, `grid_cols` | positive integer (not a string, decimal or boolean) |
| `frames`, `verify_frames` | non-empty list of non-negative integers |
| `draw` | one of `"landmarks"`, `"bbox"`, `"both"` |
| `allow_frame_mismatch` | JSON boolean `true` or `false`; a quoted `"false"`, `0` or `1` is rejected |
| `run_id` | string of letters, digits, `.`, `_`, `-` |

Example (keep it outside the repository if it holds local paths):

```json
{
  "video": "<SB50_DEV_DIR>/630-02_cr_0.1.mp4",
  "landmarks": "<SB50_OUT_DIR>/630-02_cr_0.1.npz",
  "out": "<SB61_OUT_DIR>",
  "frames": [8, 10, 13, 16, 20, 26, 32, 38],
  "verify_frames": [10, 18],
  "allow_frame_mismatch": false
}
```

### Startup checks and error cases

All checks run before any directory or file is created.

| Check | Result |
|---|---|
| `layout_name` is not `legacy_holistic_543` | Error, exit 1 |
| Group offsets: computed from `meta.concat_order` and `meta.groups` (landmarks x fields); mask columns from `meta.mask_order`. Inconsistent `values` / `vector_size` | Error, exit 1 |
| `meta.video` differs from the `--video` file name | Warning |
| Decoded frame count differs from `meta.frame_count` or from the number of keypoint rows | Error, exit 1 (warning with `--allow-frame-mismatch`) |
| `--frames` / `--verify-frames` outside `0..n_drawn-1`, where `n_drawn` = min(decoded frames, keypoint rows) | Error, exit 1 |
| Clip stem (from the video file name) or `--run-id` not a safe directory name (letters, digits, `.`, `_`, `-`; no `..`, no path separators) | Error, exit 1 |
| Config key of the wrong type, or unknown key | Error, exit 1 |
| Run directory already exists | Error, exit 1; nothing is overwritten or deleted |
| Any planned destination inside a git working tree and not gitignored there | Refused, exit 2, nothing created (output guard below) |
| Video FPS or size differs from meta | Warning (meta FPS is used for the time label; the decoded size for pixel conversion) |

**Output guard.** Before anything is written, the tool lists every destination of the run: `<out>`, `<out>/<stem>`, the run directory, `frames/`, the MP4, the contact sheet, every frame and verify PNG and every JSON file. Each destination is resolved fully: the nearest existing ancestor is resolved by the operating system (symlinks followed), the remaining parts are appended and `..` is removed. For each resolved destination, the enclosing git working tree is found with `git rev-parse --show-toplevel` from the nearest existing folder (or, if git is not available, by looking for a `.git` entry), so any checkout is detected, not only this repository. A destination inside a working tree is allowed only if `git check-ignore` confirms that exact path is ignored. Otherwise the run prints every offending destination and exits with code 2 without creating anything.

## 5. What is drawn

- **Alignment by index only.** The video is decoded frame by frame and `keypoints[i]` / `mask[i]` are drawn on decoded frame `i`. Timestamps are not used for matching; `t = i / source_fps` is only shown as a label.
- **Drawn frames.** `n_drawn = min(decoded frames, keypoint rows)`. Without `--allow-frame-mismatch` the two counts must be equal. Sheet frames, verify frames and the i-1 / i / i+1 neighbourhood are all limited to `0..n_drawn-1`, so no verification output ever refers to a frame that was not drawn.
- **Pixel conversion.** MediaPipe x, y are normalized to 0-1, so `px = x * width * scale`, `py = y * height * scale`, with width and height of the source video.
- **Per hand** (when its mask is 1): the 21 points, the 21 skeleton connections and a bounding box from the landmark min/max with 3 source pixels of padding. `left_hand` is orange and `right_hand` is blue, each with a text label. MediaPipe's `left_hand` / `right_hand` naming is kept as stored; nothing is mirrored. In these front-facing clips MediaPipe's `right_hand` appears on the image's left side.
- **A hand with mask 0 is never drawn**, so zero-filled hands never appear at (0, 0). The presence decision comes from the mask only, never from the coordinates.
- **Label on every frame:** frame index, time in seconds and the hands drawn. Since SB-66 the label sits in a fixed band above the frame (so it never covers a hand; the output is taller than the upscaled video by the band) and shows each hand's state or event, for example `right_hand: restored`, `left_hand: missing`. See [SB-66_Missing_Hand_Demo.md](SB-66_Missing_Hand_Demo.md).

## 6. Outputs

Every run writes into its own new directory `<SB61_OUT_DIR>/<video stem>/<run id>/`; earlier runs are never modified:

| File | Content |
|---|---|
| `<stem>_overlay.mp4` | Annotated video, upscaled by `--scale`, at the source FPS (`mp4v`) |
| `<stem>_contact_sheet.png` | Selected frames in a grid, each captioned with its frame number and time |
| `frames/<stem>_frame_NNN.png` | One overlay PNG per selected frame |
| `<stem>_verify_frame_NNN.png` | Per `--verify-frames` frame: upscaled raw frame next to the overlay, with the wrist values for i-1, i, i+1 below |
| `<stem>_verify.json` | The same wrist values: mask, normalized x/y, pixel x/y and upscaled pixel x/y per hand, plus `run_id` and `n_drawn` |
| `<stem>_run.json` | Run record: command, `run_id`, `run_dir`, `frames_decoded`, `landmark_rows`, `meta_frame_count`, `n_drawn`, warnings, frames with each hand drawn, SB-50 meta (Holistic settings, versions), runtime versions, and `artifacts`: every file produced by this run, relative to the run directory |

Verify files exist only in runs that used `--verify-frames`.

## 7. Verification

### Unit tests

```bash
.venv/bin/python -m pytest ml/eval/tests -v
```

The tests generate a 6-frame 160x120 video (a white square that moves every frame) and a matching `.npz` in pytest's temporary folder; nothing is written inside the real checkout. Git-based tests create their own checkouts with `git init` in the temporary folder and are skipped with a reason if git is not installed; the symlink test is skipped with a reason where directory symlinks cannot be created (for example Windows without the symlink privilege). They cover:

- `keypoints[i]` is drawn on frame `i`: in each frame PNG the drawn hand sits on that frame's own square and not on the square of frame i-1 or i+1 (a deliberately broken copy that drew `keypoints[i-1]` fails this test)
- normalized-to-pixel conversion with and without upscaling, bounding box padding/clamping, offsets computed from meta (including a reordered layout)
- frame count mismatch, wrong `layout_name`, video name mismatch and out-of-range frames; a mask-0 hand is not drawn
- output guard: refused when `<out>/<stem>` is itself a checkout, when it is a symlink into a checkout, and when `--out` is inside a checkout; a gitignored destination inside a checkout is allowed; after each refusal a snapshot of the temporary folder is unchanged; unsafe clip stems and run ids are rejected
- verification bounds: 6 video frames, 7 rows, `--allow-frame-mismatch`, `--verify-frames 5` reports frames 4 and 5 only; `--verify-frames 6` is an error
- run isolation: two runs with the same `--out` produce two run directories, the second run without `--verify-frames` has no verify files, and the first run's files are unchanged; an existing `--run-id` is refused; the run record lists exactly the files on disk
- strict config: quoted `"false"` and other non-booleans rejected for `allow_frame_mismatch`, `false` keeps the override off and `true` turns it on, a wrong type for every other key is rejected; config paths compared with `pathlib`

Result on 9 December 2026 (Python 3.11.4, macOS arm64): `python -m pytest ml/eval/tests -v` **102 passed** (24 SB-50 + 78 SB-61), none skipped. Other suites unchanged: `ml/data` 14 passed, `docs/datasets/SB-48` 11 passed, `backend/db` (`python -m unittest discover -s tests` in `backend/db`) 53 OK. The repository has no linter or formatter configuration, and the only CI workflow is the Jira Done gate, which does not run tests.

### Development run (630-02 and 711-01)

The SB-50 `.npz` files come from the SB-50 development run (SB-50 Section 7: `extract_landmarks.py --videos <sb50_dev folder> <temporary corrupt-file folder> --out <sb50_out folder> --split dev`; Holistic `static_image_mode=false`, `model_complexity=1`, `smooth_landmarks=true`, `refine_face_landmarks=false`; Python 3.11.4, mediapipe 0.10.9, OpenCV 5.1.0, numpy 2.4.6).

| Clip | Size | FPS | Frames decoded / landmark rows / n_drawn | Frames with left_hand / right_hand drawn | Warnings | Exit |
|---|---|---|---|---|---|---|
| `630-02_cr_0.1.mp4` | 162x108 → 648x432 | 25 | 50 / 50 / 50 | 19 (frames 9-27) / 32 (frames 8-39) | 0 | 0 |
| `711-01_cr_0.1.mp4` | 162x108 → 648x432 | 25 | 63 / 63 / 63 | 0 / 8 (frames 21, 29-34, 37) | 0 | 0 |

The 630-02 run record lists 14 artifacts, exactly the files in its run directory. On 711-01 (no left hand, intermittent right hand) the tool completed without error; frames without a detected hand show `hands: none`. Missing-hand behaviour on this clip is examined in [SB-66_Missing_Hand_Demo.md](SB-66_Missing_Hand_Demo.md).

The 630-02 contact sheet (frames 8, 10, 13, 16, 20, 26, 32, 38) shows the right hand rising from the bottom of the frame, staying high around frames 15-20, and coming back down by frame 38. The left hand appears from frame 9 and is gone after frame 27.

### Frame alignment at two hand positions

`--verify-frames 10 18` on 630-02. Pixel values are in the 162x108 source frame; upscaled (x4) values are in `630-02_cr_0.1_verify.json`.

| Frame | right_hand wrist (mask, norm x/y, px) | left_hand wrist (mask, norm x/y, px) |
|---|---|---|
| 9 | 1, (0.308, 0.820), (49.9, 88.6) | 1, (0.606, 0.923), (98.1, 99.7) |
| **10** | **1, (0.314, 0.730), (50.9, 78.9)** | **1, (0.627, 0.882), (101.6, 95.2)** |
| 11 | 1, (0.327, 0.667), (53.0, 72.1) | 1, (0.618, 0.860), (100.1, 92.9) |
| 17 | 1, (0.377, 0.570), (61.1, 61.6) | 1, (0.578, 0.780), (93.7, 84.3) |
| **18** | **1, (0.378, 0.573), (61.3, 61.9)** | **1, (0.580, 0.780), (94.0, 84.3)** |
| 19 | 1, (0.375, 0.579), (60.8, 62.5) | 1, (0.582, 0.781), (94.3, 84.4) |

At frame 10 the right hand is rising quickly (wrist y 0.820 → 0.730 → 0.667 over frames 9-11, about 7-10 source pixels per frame), so a one-frame shift would put the drawn wrist visibly off the hand. In `630-02_cr_0.1_verify_frame_010.png` the drawn skeleton lies on the hand in the raw frame. At frame 18 the hand is near its highest point (y ≈ 0.57) and the drawing again lies on the hand. The two frames show the hand at clearly different heights (about 17 source pixels apart). All six frames have mask 1 for both hands.

Evidence files (kept outside the repository; shared with the team as attachments on the team-restricted SB-61 Jira issue): `630-02_cr_0.1_contact_sheet.png`, `630-02_cr_0.1_verify_frame_010.png`, `630-02_cr_0.1_verify_frame_018.png`, `630-02_cr_0.1_verify.json` and `630-02_cr_0.1_run.json` from one run directory; `711-01_cr_0.1_contact_sheet.png` and `711-01_cr_0.1_run.json` for the robustness run.

## 8. Known limitations

- **Small source videos.** The clips are 162x108, so outputs are upscaled (default x4, bicubic). Landmark points are drawn at the upscaled resolution; their accuracy is limited by the source resolution.
- **Missing hands.** Only the basic rule is applied in SB-61: a hand with mask 0 is not drawn. Missing-state indicators, the no-stale and resume checks and the demo walkthrough are documented in [SB-66_Missing_Hand_Demo.md](SB-66_Missing_Hand_Demo.md) ([SB-66](https://el-dili.atlassian.net/browse/SB-66)).
- **Hands only.** Pose and face landmarks are stored in the `.npz` but not drawn.
- **App and classifier integration** of the overlay is reserved for Sprint 6.
- **Whole clip in memory.** All frames are decoded into memory; this is fine for short sign clips but not meant for long or high-resolution recordings.
- **Visual check, not a quality metric.** The overlay shows alignment and plausibility; it does not measure landmark accuracy or recognition performance.

## 9. Data handling

- Videos, `.npz` files, `report.csv`, `run_summary.json` and all generated MP4/PNG/JSON outputs stay outside the repository (Section 2).
- `.gitignore` covers `*.mp4`, `overlay_out/` and `sb61_out/` (in addition to the SB-50 entries `*.npz`, `landmarks_out/`, `data/local/`). PNGs are not ignored globally because the repository tracks documentation figures; the output guard (Section 4) refuses any destination inside a checkout that is not gitignored.
- Tests generate their video and `.npz` in a temporary folder; no media file is added to the repository.

## 10. Sources

1. [SB-50 landmark pipeline](SB-50_Landmark_Pipeline.md): `.npz` format, meta fields, development clips and run.
2. [MEDIAPIPE_EVAL.md](../MEDIAPIPE_EVAL.md) (SB-15): layout and missing-landmark rule.
3. MediaPipe Hands landmark model: 21 hand landmarks and the standard hand connections (the same edges as `mediapipe.solutions.hands.HAND_CONNECTIONS`).
4. Güncel TİD Sözlüğü, tidsozluk.aile.gov.tr: source of the development clips (Section 2).
