# SB-61 - Hand Landmark Overlay and Frame Alignment Check

**Jira:** [SB-61](https://el-dili.atlassian.net/browse/SB-61)
**Recorded:** 8 December 2026, Türkiye time
**Status:** Tool, tests and this record prepared and run locally on the two SB-50 development clips. Team review, checks and merge pending.

## 1. Purpose and scope

SB-61 adds a command that draws the hand landmarks stored by the SB-50 pipeline ([SB-50_Landmark_Pipeline.md](SB-50_Landmark_Pipeline.md)) back onto the source video. It lets a reviewer see that the `.npz` rows line up with the video frames and that the hand positions look plausible across a sign.

In scope:

- `ml/eval/visualize_landmarks.py`: overlay CLI with a frame-alignment verification mode
- `HAND_CONNECTIONS` (21-point hand skeleton) added to `ml/eval/landmark_layout.py`; existing SB-50 definitions and behaviour are unchanged
- `ml/eval/tests/test_visualize_landmarks.py`: pytest, synthetic video and `.npz` generated inside the test
- `.gitignore` entries for overlay outputs (`*.mp4`, `overlay_out/`, `sb61_out/`)

Out of scope: missing-hand handling beyond "do not draw a hand with mask 0" (missing-state indicators, stale-state tests and the demo walkthrough are tracked in SB-66), pose/face drawing, and integration into the app or the classifier (Sprint 6).

## 2. Requirements

Same environment as SB-50 (`ml/eval/requirements.txt`, unchanged). No new dependency:

| Package | Pinned | Reported at runtime |
|---|---|---|
| Python | 3.11.4 | 3.11.4 |
| opencv-python | 5.0.0.93 | `cv2.__version__` = 5.1.0 |
| numpy | 2.4.6 | 2.4.6 |
| pytest (tests only, `requirements-dev.txt`) | 8.3.4 | 8.3.4 |

mediapipe is **not** imported by this tool; the hand skeleton is a constant in `landmark_layout.py`.

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r ml/eval/requirements-dev.txt
```

## 3. How to run

Inputs are one video and the `.npz` that SB-50 wrote for it. Placeholders:

- `<SB50_DEV_DIR>`: folder with the development videos
- `<SB50_OUT_DIR>`: SB-50 output folder (the `.npz` files are directly in it)
- `<SB61_OUT_DIR>`: overlay output folder, **outside the repository**

Main demo clip (630-02) with the contact sheet frames and the AC-3 alignment check:

```bash
.venv/bin/python ml/eval/visualize_landmarks.py \
    --video <SB50_DEV_DIR>/630-02_cr_0.1.mp4 \
    --landmarks <SB50_OUT_DIR>/630-02_cr_0.1.npz \
    --out <SB61_OUT_DIR> \
    --scale 4 --frames 8 10 13 16 20 26 32 38 --draw both \
    --verify-frames 10 18
```

Robustness run (711-01, default frames):

```bash
.venv/bin/python ml/eval/visualize_landmarks.py \
    --video <SB50_DEV_DIR>/711-01_cr_0.1.mp4 \
    --landmarks <SB50_OUT_DIR>/711-01_cr_0.1.npz \
    --out <SB61_OUT_DIR>
```

### Arguments

| Argument | Meaning |
|---|---|
| `--video` | Source video file. Required (here or in the config) |
| `--landmarks` | SB-50 `.npz` for the same video. Required |
| `--out` | Output folder; a `<video stem>/` subfolder is created. Required |
| `--scale` | Integer upscaling factor, default 4 (the clips are 162x108) |
| `--frames i ...` | Frames saved as PNGs and placed on the contact sheet. Default: 8 evenly spaced frames |
| `--draw` | `landmarks` (points + skeleton), `bbox` (box + label) or `both` (default) |
| `--verify-frames i ...` | Frames for the raw-vs-overlay PNG and the wrist printout (AC-3) |
| `--grid-cols` | Contact sheet columns, default 4 |
| `--allow-frame-mismatch` | Warn instead of failing when frame counts differ; only the overlapping frames are drawn |
| `--config FILE.json` | Optional JSON file with any of the keys `video`, `landmarks`, `out`, `scale`, `frames`, `draw`, `verify_frames`, `grid_cols`, `allow_frame_mismatch` |

Command-line values take precedence over the config file, which takes precedence over the defaults. Relative paths in the config are resolved against the config file's folder. Unknown keys are rejected. No path is hardcoded in the code. Example config (keep it outside the repository if it holds private paths):

```json
{
  "video": "<SB50_DEV_DIR>/630-02_cr_0.1.mp4",
  "landmarks": "<SB50_OUT_DIR>/630-02_cr_0.1.npz",
  "out": "<SB61_OUT_DIR>",
  "frames": [8, 10, 13, 16, 20, 26, 32, 38],
  "verify_frames": [10, 18]
}
```

### Startup checks

| Check | Result |
|---|---|
| `layout_name` is not `legacy_holistic_543` | Error, exit 1 |
| Group offsets: computed from `meta.concat_order` and `meta.groups` (landmarks x fields); mask columns from `meta.mask_order`. Inconsistent `values` / `vector_size` | Error, exit 1 |
| `meta.video` differs from the `--video` file name | Warning |
| Decoded frame count differs from `meta.frame_count` or from the number of keypoint rows | Error, exit 1 (warning with `--allow-frame-mismatch`) |
| `--frames` / `--verify-frames` outside `0..T-1` | Error, exit 1 |
| `--out` inside the repository and not gitignored | Refused, exit 2, nothing written (same guard as SB-50) |
| Video FPS or size differs from meta | Warning (meta FPS is used for the time label; the decoded size for pixel conversion) |

## 4. What is drawn

- **Alignment by index only.** The video is decoded frame by frame and `keypoints[i]` / `mask[i]` are drawn on decoded frame `i`. Timestamps are not used for matching; `t = i / source_fps` is only shown as a label.
- **Pixel conversion.** MediaPipe x, y are normalized to 0-1, so `px = x * width * scale`, `py = y * height * scale`, with width and height of the source video.
- **Per hand** (when its mask is 1): the 21 points, the 21 skeleton connections and a bounding box from the landmark min/max with 3 source pixels of padding. `left_hand` is orange and `right_hand` is blue, each with a text label. MediaPipe's `left_hand` / `right_hand` naming is kept as stored; nothing is mirrored. In these front-facing clips MediaPipe's `right_hand` appears on the image's left side.
- **A hand with mask 0 is never drawn**, so zero-filled hands never appear at (0, 0). The presence decision comes from the mask only, never from the coordinates.
- **Corner label on every frame:** frame index, time in seconds and the hands drawn (`hands: left_hand, right_hand` or `hands: none`).

## 5. Outputs

Written to `<SB61_OUT_DIR>/<video stem>/`:

| File | Content |
|---|---|
| `<stem>_overlay.mp4` | Annotated video, upscaled by `--scale`, at the source FPS (`mp4v`) |
| `<stem>_contact_sheet.png` | Selected frames in a grid, each captioned with its frame number and time |
| `frames/<stem>_frame_NNN.png` | One overlay PNG per selected frame |
| `<stem>_verify_frame_NNN.png` | Per `--verify-frames` frame: upscaled raw frame next to the overlay, with the wrist values for i-1, i, i+1 below |
| `<stem>_verify.json` | The same wrist values: mask, normalized x/y, pixel x/y and upscaled pixel x/y per hand |
| `<stem>_run.json` | Command, checks, warnings, frame counts, frames with each hand drawn, outputs, SB-50 meta (Holistic settings, versions) and runtime versions |

The wrist table is also printed to the console.

## 6. Verification

### Unit tests

```bash
.venv/bin/python -m pytest ml/eval/tests -v
```

The tests generate a 6-frame 160x120 video (a white square that moves every frame) and a matching `.npz` in pytest's temporary folder. They cover:

- `keypoints[i]` is drawn on frame `i`: in each frame PNG the drawn hand sits on that frame's own square and not on the square of frame i-1 or i+1. A deliberately broken copy that drew `keypoints[i-1]` fails this test.
- normalized-to-pixel conversion with and without upscaling, and bounding box padding/clamping
- offsets computed from meta, including a reordered layout with different group sizes; inconsistent sizes rejected
- frame count mismatch detected (fails by default, warns with `--allow-frame-mismatch`), wrong `layout_name` rejected, video name mismatch warned, out-of-range frames rejected
- a hand with mask 0 is not drawn, whether its coordinates are stale or zero-filled
- the full run writes the MP4 (correct frame count and FPS), contact sheet, verify PNG and JSON files

Result on 8 December 2026 (Python 3.11.4, macOS arm64): **44 passed** (24 SB-50 + 20 SB-61). The repository has no linter or formatter configuration, and the only CI workflow is the Jira Done gate, which does not run tests.

### Development run (630-02 and 711-01)

The SB-50 `.npz` files come from the SB-50 development run (SB-50 Section 7: `extract_landmarks.py --videos <sb50_dev folder> <temporary corrupt-file folder> --out <sb50_out folder> --split dev`; Holistic `static_image_mode=false`, `model_complexity=1`, `smooth_landmarks=true`, `refine_face_landmarks=false`; Python 3.11.4, mediapipe 0.10.9, OpenCV 5.1.0, numpy 2.4.6).

| Clip | Size | FPS | Frames (video / meta / rows) | Frames with left_hand / right_hand drawn | Warnings | Exit |
|---|---|---|---|---|---|---|
| `630-02_cr_0.1.mp4` | 162x108 → 648x432 | 25 | 50 / 50 / 50 | 19 (frames 9-27) / 32 (frames 8-39) | 0 | 0 |
| `711-01_cr_0.1.mp4` | 162x108 → 648x432 | 25 | 63 / 63 / 63 | 0 / 8 (frames 21, 29-34, 37) | 0 | 0 |

Both overlay MP4s were read back: 50 and 63 frames, 25 fps, 648x432. On 711-01 (no left hand, intermittent right hand) the tool completed without error; frames without a detected hand show `hands: none`. Missing-hand behaviour on this clip is examined in SB-66.

The 630-02 contact sheet (frames 8, 10, 13, 16, 20, 26, 32, 38) shows the right hand rising from the bottom of the frame, staying high around frames 15-20, and coming back down by frame 38. The left hand appears from frame 9 and is gone after frame 27.

### Frame alignment at two hand positions (AC-3)

`--verify-frames 10 18` on 630-02. Pixel values are in the 162x108 source frame; upscaled (x4) values are in `630-02_cr_0.1_verify.json`.

| Frame | right_hand wrist (mask, norm x/y, px) | left_hand wrist (mask, norm x/y, px) |
|---|---|---|
| 9 | 1, (0.308, 0.820), (49.9, 88.6) | 1, (0.606, 0.923), (98.1, 99.7) |
| **10** | **1, (0.314, 0.730), (50.9, 78.9)** | **1, (0.627, 0.882), (101.6, 95.2)** |
| 11 | 1, (0.327, 0.667), (53.0, 72.1) | 1, (0.618, 0.860), (100.1, 92.9) |
| 17 | 1, (0.377, 0.570), (61.1, 61.6) | 1, (0.578, 0.780), (93.7, 84.3) |
| **18** | **1, (0.378, 0.573), (61.3, 61.9)** | **1, (0.580, 0.780), (94.0, 84.3)** |
| 19 | 1, (0.375, 0.579), (60.8, 62.5) | 1, (0.582, 0.781), (94.3, 84.4) |

At frame 10 the right hand is rising quickly (wrist y 0.820 → 0.730 → 0.667 over frames 9-11, about 7-10 source pixels per frame), so a one-frame shift would put the drawn wrist visibly off the hand. In `630-02_cr_0.1_verify_frame_010.png` the drawn skeleton lies on the hand in the raw frame. At frame 18 the hand is near its highest point (y ≈ 0.57) and the drawing again lies on the hand. The two frames show the hand at clearly different heights (about 17 source pixels apart).

Evidence files (kept outside the repository): `630-02_cr_0.1_contact_sheet.png`, `630-02_cr_0.1_verify_frame_010.png`, `630-02_cr_0.1_verify_frame_018.png`, `630-02_cr_0.1_verify.json`, `630-02_cr_0.1_overlay.mp4`, and `711-01_cr_0.1_contact_sheet.png` / `711-01_cr_0.1_run.json` for the robustness run.

## 7. Known limitations

- **Small source videos.** The clips are 162x108, so outputs are upscaled (default x4, bicubic). Landmark points are drawn at the upscaled resolution; their accuracy is limited by the source resolution.
- **Missing hands.** Only the basic rule is applied here: a hand with mask 0 is not drawn. Missing-state indicators, stale-state tests and the demo walkthrough are tracked in [SB-66](https://el-dili.atlassian.net/browse/SB-66) (711-01 is the clip for that work).
- **Hands only.** Pose and face landmarks are stored in the `.npz` but not drawn.
- **App and classifier integration** of the overlay is reserved for Sprint 6.
- **Whole clip in memory.** All frames are decoded into memory; this is fine for short sign clips but not meant for long recordings.
- **Visual check, not a quality metric.** The overlay shows alignment and plausibility; it does not measure landmark accuracy or recognition performance.
- **Clip terms of use.** Development clips are taken from the publicly accessible Current TİD Dictionary (Güncel TİD Sözlüğü, tidsozluk.aile.gov.tr). They are used locally for non-commercial academic development only, are kept outside the repository and are not redistributed. The site's terms of use have not yet been formally confirmed; this is tracked as a known limitation.

## 8. Data handling

- Videos, `.npz` files, `report.csv`, `run_summary.json` and all generated MP4/PNG/JSON outputs stay outside the repository.
- `.gitignore` now also covers `*.mp4`, `overlay_out/` and `sb61_out/` (in addition to the SB-50 entries `*.npz`, `landmarks_out/`, `data/local/`). PNGs are not ignored globally because the repository tracks documentation figures; overlay PNGs are kept out by writing them to an output folder outside the repository, which the runtime guard enforces.
- Tests generate their video and `.npz` in a temporary folder; no media file is added to the repository.

## 9. Sources

1. [SB-50 landmark pipeline](SB-50_Landmark_Pipeline.md): `.npz` format, meta fields, development clips and run.
2. [MEDIAPIPE_EVAL.md](../MEDIAPIPE_EVAL.md) (SB-15): layout and missing-landmark rule.
3. MediaPipe Hands landmark model: 21 hand landmarks and the standard hand connections (the same edges as `mediapipe.solutions.hands.HAND_CONNECTIONS`).
