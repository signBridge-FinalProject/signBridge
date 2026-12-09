# SB-66 - Missing Hand Detections and the Playback Demo

**Jira:** [SB-66](https://el-dili.atlassian.net/browse/SB-66)
**Recorded:** 9 December 2026 (Türkiye time)
**Status:** Tool changes, fixture, tests and this record prepared on branch `SB-66`. Run locally on the synthetic fixture and on the two development clips; all checks pass. Teammate reproduction and review pending.

## 1. Purpose and scope

SB-66 completes the SB-61 playback demo ([SB-61_Landmark_Overlay.md](SB-61_Landmark_Overlay.md)). It defines when a hand counts as visible, missing, lost, restored or first detected. It then proves with measured checks that:

- a lost hand leaves no stale drawing
- drawing resumes on the correct frame at that frame's keypoints

The checks run on a shareable synthetic fixture and on the development clips.

In scope:

- `ml/eval/visualize_landmarks.py` (extended):
  - a label band above the frame with each hand's state
  - a per-frame render log
  - no-stale and resume checks
  - `--verify-transitions` and `--expect`
- `ml/eval/hand_states.py` (new): state and event definitions, expected-states files, and `--write-expected` for real clips
- `ml/eval/make_missing_hand_fixture.py` (new): deterministic synthetic fixture (video, SB-50 `.npz`, expected states)
- `ml/eval/tests/test_missing_hand.py` (new): pytest
- `.gitignore`: `sb66_out/` and `*.avi` (the fixture's codec fallback)

SB-50 behaviour is unchanged. All SB-61 behaviour is kept: the output guard, run isolation, `n_drawn` bounds, strict config and the startup checks. The only visible change is that the label moved from the image corner to a band above the frame.

Out of scope: improving MediaPipe detection itself, pose/face drawing, and app or classifier integration (Sprint 6).

## 2. Clip permission basis

The development clips `630-02_cr_0.1.mp4` and `711-01_cr_0.1.mp4` are used on the same basis as in SB-61. See [SB-61_Landmark_Overlay.md, Section 2 "Clip permission basis"](SB-61_Landmark_Overlay.md#2-clip-permission-basis). The clips and every file derived from them (`.npz`, MP4, PNG, CSV, JSON) stay outside the repository. Evidence derived from the clips is shared with the team only as attachments on the team-restricted SB-66 Jira issue.

The synthetic fixture (Section 6) contains no recording of a person and no dataset data. It can be generated and shared freely.

## 3. Definitions

Per hand and per frame, derived only from that frame's SB-50 mask value and the hand's mask history:

| Term | Definition |
|---|---|
| missing | mask = 0 |
| visible | mask = 1 |
| lost (event) | the first missing frame after a visible frame |
| restored (event) | the first visible frame after one or more missing frames that followed an earlier visible frame |
| first_detection (event) | the first visible frame of a hand that was never visible before (not a restore) |

A hand that is never visible has no events. Events are computed over the drawn frames `0..n_drawn-1` only (SB-61).

**Rendering is stateless per frame.** What is drawn on frame `i` (points, skeleton, box, hand tag) depends only on `keypoints[i]` and `mask[i]`. There is no carry-forward, interpolation, smoothing or "last known position" in the drawing path. The event history is used only for the label text and for the checks. The checks read what the renderer reports and never feed anything back into it.

## 4. How the requirements are checked

### Independent per-hand suppression (AC-1)

- Each hand is drawn or skipped on its own mask value; a missing hand never suppresses or alters the other hand.
- A missing hand gets no drawing of any kind: no placeholder box, ghost, last-known marker or arrow.
- **Label band.** Every frame has a fixed band of `BAND_HEIGHT` = 62 pixels above the image, showing:

  ```text
  frame 29  t=1.160s
  left_hand: missing
  right_hand: restored
  ```

  On event frames the hand line shows the event (`lost`, `restored`, `first_detection`), otherwise the state (`visible`, `missing`). Missing and lost are shown in grey, visible states in white. The band uses no hand colours.
- **Why a band.** In the SB-61 corner position, 711-01's right hand reaches x = 0.314 while the corner label ends at x = 0.302, so with the box padding the label would overlap the hand.
- **Size change.** Every overlay image and the MP4 are 62 pixels taller than the upscaled video. For example, a 162x108 clip at x4 becomes 648x494 instead of 648x432.

### No stale drawing and correct resume (AC-2)

The renderer measures what it drew for each hand: it compares the image before and after drawing that hand. From those changed pixels it reports:

- `drawn` (any pixel changed)
- the bounding box of the changed pixels
- the wrist pixel it drew

These values go to the render log. They are not recomputed from the mask; a test makes the renderer skip a hand whose mask is 1 and checks that the log says `drawn=false`.

| Check | How | Pass condition |
|---|---|---|
| No stale pixels | On every frame where a hand is missing and was drawn earlier, the overlay is compared with the upscaled raw frame inside that hand's most recent drawn box (the stale region). The other hand's changed pixels on this frame are excluded; the label band is outside the image, so it needs no exclusion. | `stale_pixels` = 0 on every such frame |
| Nothing drawn while missing | `drawn` on every missing frame | always `false` |
| Resume | On every `restored` and `first_detection` frame `i`: `drawn` is true on frame `i` itself (not `i+1`), and the drawn wrist equals `keypoints[i]` converted to pixels. The last-seen wrist before the gap is recorded for comparison. | drawn on the event frame, wrist equal |
| Visible hands drawn | `drawn` on every visible frame | always `true` |

If any check fails, the tool still writes every output (so the evidence exists), prints `ERROR: missing-hand checks failed ...` and exits with code **3**.

Other exit codes are unchanged from SB-61:

- 0: OK
- 1: input error (including a malformed expected file or one for another clip length)
- 2: refused by the output guard; nothing is created

### Expected vs observed (AC-3)

`--expect FILE.json` compares, per frame and hand, the expected mask, state, event and `drawn` flag with the observed ones. Expected values come from:

- **the fixture:** the hand-written specification in `make_missing_hand_fixture.py`, not computed by the code under test
- **a real clip:** the SB-50 `.npz` mask alone (`hand_states.py --write-expected`)

Observed `drawn` comes from the renderer. Any FAIL gives exit code 3.

The expected file is validated strictly:

- exact keys
- `drawn` must be a JSON boolean
- every frame and hand must be listed once

The tool stops with exit code 1 if the file's frame count differs from `n_drawn` or its `video` differs from `--video`.

## 5. Options and outputs

New options. Both are also accepted in the SB-61 JSON config, with the same strict type checking:

| Option | Config key | JSON type | Meaning |
|---|---|---|---|
| `--verify-transitions` | `verify_transitions` | JSON boolean (`"true"`, `1` rejected) | One PNG per event: frames i-1 and i, raw and overlay, upscaled and labelled. Frames are limited to `0..n_drawn-1`; an event at frame 0 shows frame 0 only |
| `--expect FILE` | `expect` | non-empty string; relative paths resolve against the config file's folder | Expected-vs-observed report; exit 3 on any FAIL |

New files in each run directory `<out>/<stem>/<run id>/`. All of them are planned and checked by the SB-61 output guard before anything is written, and listed in `<stem>_run.json` under `artifacts`:

| File | When | Content |
|---|---|---|
| `<stem>_hand_states.csv` | every run | UTF-8; one row per frame and hand: `frame, time_s, hand, mask, state, event, drawn, bbox_x0, bbox_y0, bbox_x1, bbox_y1, wrist_x, wrist_y, stale_pixels`. Box and wrist are in output pixels of the upscaled frame (band excluded) and empty when nothing was drawn. `stale_pixels` is empty where no check applies (visible, or never drawn before) |
| `<stem>_transitions.json` | every run | every event with its frame, time, previous frame and check result, plus the summary of all checks (`checks.passed`) |
| `transitions/<stem>_<hand>_<event>_<frame>.png` | `--verify-transitions` | one panel per event |
| `<stem>_expected_vs_observed.md` and `.json` | `--expect` | one row per frame and hand with expected, observed and PASS/FAIL, plus the summary line |

`<stem>_run.json` also records:

- `band_height`
- `verify_transitions`
- `expect`
- the number of events
- `checks_passed`
- the expected-vs-observed summary
- `exit_code`

The console ends with summary lines such as:

```text
events: 16 (8 lost, 6 restored, 2 first_detection)
no-stale check: 0 stale pixels in 13 missing-hand frames checked; 0 missing-hand frames drawn
resume check: 8/8 restored/first_detection events drawn on the event frame at that frame's keypoints
expected vs observed: 40 rows, 40 PASS, 0 FAIL
missing_hand_fixture: 40 rows, 0 FAIL, 0 stale pixels, 8/8 resumes on the event frame
```

## 6. The synthetic fixture

`make_missing_hand_fixture.py --out <folder>` writes four files into a new or empty folder:

- `missing_hand_fixture.mp4`: 20 frames, 160x120, 25 fps, `mp4v` as in SB-61
- `missing_hand_fixture.npz`: exact SB-50 layout (`legacy_holistic_543`, all SB-50 meta fields, `mask_order` pose, face, left_hand, right_hand)
- `missing_hand_fixture_expected.json`
- `missing_hand_fixture_record.json`: codec, decoded frame count, versions

How the fixture is built:

- **Video.** Each visible hand is painted as a light hand shape at the stored landmarks; a missing hand is not painted. The frame number is printed in the bottom-right corner.
- **Landmarks.** Missing hands are zeros with mask 0. Pose and face are zeros with mask 0.
- **No randomness.** The `.npz`, the expected file and the decoded frames are identical between runs (tested).
- **Decode check.** After writing, the video is decoded again and must have 20 frames. If `mp4v` cannot be read back on a machine, the generator writes MJPG `.avi` instead and records `"codec": "MJPG"`. On macOS (OpenCV 5.1.0) `mp4v` decodes 20/20.
- **Output guard.** The generator uses the same guard as the overlay (exit 2 inside a checkout) and refuses a folder that is not empty.

After every gap, the hand returns at least 20 source pixels away from where it was last seen, so any carried-forward drawing would show up in the stale check. At frame 14 the left hand lies inside the right hand's last drawn box (frame 12) while the right hand is missing. This tests the "other hand overlaps the stale region" case.

Expected states (centres in source pixels; "-" = missing; labels show the event, or the state on frames without one):

| Frame | left mask | right mask | left_hand expected | right_hand expected | Covers |
|---:|:---:|:---:|---|---|---|
| 0 | 0 | 0 | missing | missing | gap at the very first frames |
| 1 | 0 | 0 | missing | missing | |
| 2 | 1 | 1 | first_detection (120,60) | first_detection (40,60) | both visible |
| 3 | 1 | 1 | visible (118,60) | visible (42,60) | |
| 4 | 0 | 1 | lost | visible (44,60) | left missing while right visible |
| 5 | 0 | 1 | missing | visible (46,60) | |
| 6 | 1 | 1 | restored (95,40) | visible (48,60) | left back 31 px away |
| 7 | 0 | 0 | lost | lost | both missing |
| 8 | 0 | 0 | missing | missing | |
| 9 | 1 | 1 | restored (125,85) | restored (40,30) | both restored, both moved |
| 10 | 1 | 1 | visible (123,85) | visible (42,32) | |
| 11 | 1 | 0 | visible (121,85) | lost | single-frame right gap |
| 12 | 1 | 1 | visible (119,85) | restored (70,80) | |
| 13 | 1 | 0 | visible (100,82) | lost | right missing while left visible |
| 14 | 1 | 0 | visible (72,80) | missing | left inside right's last box |
| 15 | 1 | 0 | visible (100,82) | missing | |
| 16 | 1 | 1 | visible (120,60) | restored (40,85) | |
| 17 | 0 | 1 | lost | visible (42,85) | single-frame left gap |
| 18 | 1 | 1 | restored (95,35) | visible (44,85) | |
| 19 | 0 | 0 | lost | lost | gap at the last frame |

In total, 16 events:

- left_hand: 8 (1 first_detection, 3 restored, 4 lost)
- right_hand: 8 (1 first_detection, 3 restored, 4 lost)

There are 40 rows (20 frames x 2 hands) and 13 missing-hand frames where a stale check applies.

## 7. Demo walkthrough (fixture; no restricted data needed)

Any teammate can follow these steps on their own machine. Placeholder: `<SB66_OUT_DIR>`, a folder **outside any git checkout**, for example `sb66_out` next to (not inside) the repository folder.

**1. Set up** (from the repository root, branch `SB-66` or main after merge):

macOS / Linux:

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r ml/eval/requirements-dev.txt
```

Windows (PowerShell):

```powershell
py -3.11 -m venv .venv
.venv\Scripts\pip install -r ml\eval\requirements-dev.txt
```

**2. Run the tests.** Expected: `154 passed`. The git and symlink tests skip with a reason where those are unavailable.

```bash
.venv/bin/python -m pytest ml/eval/tests -v
```

```powershell
.venv\Scripts\python -m pytest ml\eval\tests -v
```

**3. Generate the fixture.** Expected first line: `fixture: 20 frames (160x120, 25 fps, mp4v), decoded 20/20; 16 expected events`. `MJPG` instead of `mp4v` is acceptable; report it.

```bash
.venv/bin/python ml/eval/make_missing_hand_fixture.py --out <SB66_OUT_DIR>/fixture
```

```powershell
.venv\Scripts\python ml\eval\make_missing_hand_fixture.py --out <SB66_OUT_DIR>\fixture
```

**4. Run the overlay with the transition panels and the expected-states check.** If the fixture used MJPG, use `missing_hand_fixture.avi` as `--video`.

```bash
.venv/bin/python ml/eval/visualize_landmarks.py \
    --video <SB66_OUT_DIR>/fixture/missing_hand_fixture.mp4 \
    --landmarks <SB66_OUT_DIR>/fixture/missing_hand_fixture.npz \
    --expect <SB66_OUT_DIR>/fixture/missing_hand_fixture_expected.json \
    --out <SB66_OUT_DIR>/overlay --verify-transitions
```

```powershell
.venv\Scripts\python ml\eval\visualize_landmarks.py `
    --video <SB66_OUT_DIR>\fixture\missing_hand_fixture.mp4 `
    --landmarks <SB66_OUT_DIR>\fixture\missing_hand_fixture.npz `
    --expect <SB66_OUT_DIR>\fixture\missing_hand_fixture_expected.json `
    --out <SB66_OUT_DIR>\overlay --verify-transitions
```

Expected: exit code 0 and the five summary lines shown in Section 5. The console prints the new run directory `<SB66_OUT_DIR>/overlay/missing_hand_fixture/<run id>/`.

**5. Read the results.**

- **`missing_hand_fixture_expected_vs_observed.md`.** The summary line at the top must read `Summary: 40 rows, 40 PASS, 0 FAIL`. Each table row shows, for one frame and hand:
  - Expected: mask, state or event, drawn/not drawn
  - Observed: the same, as reported by the renderer
  - Result
- **`transitions/`.** 16 panels. Two worth opening:
  - `missing_hand_fixture_right_hand_lost_013.png`: frame 13 overlay has no right-hand drawing; the left hand is still drawn.
  - `missing_hand_fixture_left_hand_restored_018.png`: the left hand is drawn at its new position, not where it was at frame 16.
- **`missing_hand_fixture_hand_states.csv`.** Frame 14, `right_hand`: `drawn=false`, `stale_pixels=0`, although the left hand is drawn inside the right hand's last box.
- **`missing_hand_fixture_transitions.json`.** `checks.passed` is `true`.

## 8. Real-clip demo (optional)

The development clips are shared on request (Section 2). With the SB-50 `.npz` files, first write the expected states from the mask, then run the overlay. `<SB50_DEV_DIR>` and `<SB50_OUT_DIR>` are the SB-50 placeholders. Windows: use `.venv\Scripts\python` and backslashes.

```bash
.venv/bin/python ml/eval/hand_states.py \
    --landmarks <SB50_OUT_DIR>/711-01_cr_0.1.npz \
    --write-expected <SB66_OUT_DIR>/expected/711-01_cr_0.1_expected.json
.venv/bin/python ml/eval/visualize_landmarks.py \
    --video <SB50_DEV_DIR>/711-01_cr_0.1.mp4 \
    --landmarks <SB50_OUT_DIR>/711-01_cr_0.1.npz \
    --expect <SB66_OUT_DIR>/expected/711-01_cr_0.1_expected.json \
    --out <SB66_OUT_DIR>/overlay --verify-transitions
```

Then repeat both commands with `630-02_cr_0.1`. `hand_states.py` uses the same output guard and never overwrites an existing file.

### Results on 9 December 2026

These are the runs from the SB-50 development `.npz` files (SB-61 Section 7), at scale 4. Wrist pixels are in the 648x432 upscaled frame.

**711-01_cr_0.1** (main real-clip demo, 63 frames). left_hand is never detected, so it has no events. right_hand:

| Event | Frame | Expected (SB-50 mask) | Observed | Check |
|---|---:|---|---|---|
| first_detection | 21 | visible, drawn | drawn, wrist (205, 235) = keypoints[21] | PASS |
| lost | 22 | missing, not drawn | not drawn, 0 stale pixels (box from frame 21) | PASS |
| restored | 29 | visible, drawn | drawn, wrist (233, 164) = keypoints[29]; last seen at frame 21 (205, 235) | PASS |
| lost | 35 | missing, not drawn | not drawn, 0 stale pixels (box from frame 34) | PASS |
| restored | 37 | visible, drawn | drawn, wrist (204, 234) = keypoints[37]; last seen at frame 34 (222, 181) | PASS |
| lost | 38 | missing, not drawn | not drawn, 0 stale pixels (box from frame 37) | PASS |

Overall for 711-01:

- 126 rows, 126 PASS, 0 FAIL
- 0 stale pixels in 34 missing-hand frames checked (frames 22-28, 35-36, 38-62)
- 3/3 resumes on the event frame
- exit 0; 21 artifacts in `run.json`

**630-02_cr_0.1** (independence demo, 50 frames):

| Hand | Event | Frame | Expected | Observed | Check |
|---|---|---:|---|---|---|
| right_hand | first_detection | 8 | visible, drawn | drawn, wrist (196, 391) = keypoints[8] | PASS |
| left_hand | first_detection | 9 | visible, drawn | drawn, wrist (392, 399) = keypoints[9] | PASS |
| left_hand | lost | 28 | missing, not drawn | not drawn, 0 stale pixels (box from frame 27); right_hand still visible and drawn on frames 28-39 | PASS |
| right_hand | lost | 40 | missing, not drawn | not drawn, 0 stale pixels (box from frame 39) | PASS |

Overall for 630-02:

- 100 rows, 100 PASS, 0 FAIL
- 0 stale pixels in 32 missing-hand frames checked
- 2/2 resumes on the event frame
- exit 0; 19 artifacts in `run.json`

In `630-02_cr_0.1_left_hand_lost_028.png`, frame 28 shows the right hand drawn as before and no trace of the left hand.

**What the real clips show.** In 711-01 the signer's raised hand is in view during the gap at frames 22-28 (for example frame 28 in `711-01_cr_0.1_right_hand_restored_029.png`), but MediaPipe reports mask 0 there. The overlay correctly shows nothing on those frames, and the label says `right_hand: missing`. SB-66 makes the overlay faithful to the SB-50 mask; it does not judge whether MediaPipe should have detected the hand.

## 9. Verification

### Tests

```bash
.venv/bin/python -m pytest ml/eval/tests -v
```

`ml/eval/tests/test_missing_hand.py` (52 tests including parametrized cases) uses only data generated in pytest's temporary folder. It covers:

- **Events:** event definitions on hand-made masks, including:
  - a hand that is never visible
  - visible from frame 0
  - single-frame gaps
  - first seen at the last frame
  - lost at the last frame

  The event code reproduces the hand-written fixture labels.
- **Independence:** right hand alone vs right hand plus a left hand with mask 0 gives pixel-identical frames, and the right hand is still drawn. Both hands missing leaves the frame byte-identical to the upscaled raw frame.
- **No stale pixels:** no stale pixels in any lost hand's last box, including frame 14 where the other hand overlaps that box (the test confirms the overlap exists). A renderer patched to carry the last position forward fails with exit 3.
- **Resume:** drawing resumes on exactly the restored or first-detection frame at that frame's keypoints, at least 40 output pixels away from the last-seen wrist. A renderer patched to resume one frame late fails with exit 3.
- **Edge gaps:** gaps at frame 0 and at the last frame, single-frame gaps, both hands missing.
- **Render log:** `hand_states.csv` `drawn` comes from the renderer. With the right hand skipped on a mask-1 frame, the CSV says `drawn=false` and the visible-not-drawn check reports it.
- **`--expect`:**
  - PASS on the fixture
  - one FAIL and exit 3 when one expected row is modified
  - exit 1 and nothing created for an expected file of another length
  - strict expected-file validation
- **`--write-expected`:** mask-derived expected file equals the hand-written specification, never overwrites, refused inside a checkout.
- **Transition panels and outputs:**
  - transition panels limited to `0..n_drawn-1` (6 video frames, 7 rows: no event at row 6; an event at frame 0 shows frame 0 only)
  - every file listed in `run.json`
  - all new outputs in the planned-output list
  - the overlay with SB-66 options is refused inside a checkout with nothing created
- **New config keys:** wrong types rejected (`"true"`, `1`, `null`, `[]`, `""`, …); relative `expect` resolved with pathlib.
- **Fixture:**
  - deterministic
  - exact SB-50 layout and meta fields, zeros where mask 0
  - decodes to 20 frames
  - restores at least 20 px away
  - refuses a checkout and a non-empty folder

In `test_visualize_landmarks.py`, two SB-61 tests now allow for the label band (image height + `BAND_HEIGHT`, hand position measured below the band). `test_planned_outputs_cover_every_file` now also covers the SB-66 outputs.

**Mutation check.** The full suite was run against three deliberately broken copies of the renderer:

| Broken copy | Result | Failing SB-66 tests include |
|---|---|---|
| Carries the last position forward through gaps | 21 failed | fixture run, overlap stale check, edge gaps, resume, expect PASS |
| Resumes one frame late | 10 failed | resume on the event frame, fixture run, expect, transition panels |
| Suppresses both hands when one is missing | 20 failed | independence test, fixture run, resume, expect |

Result on 9 December 2026 (Python 3.11.4, macOS arm64, OpenCV 5.1.0, numpy 2.4.6):

- `python -m pytest ml/eval/tests -v`: **154 passed** (24 SB-50 + 78 SB-61 + 52 SB-66), none skipped
- `ml/data`: 14 passed
- `docs/datasets/SB-48`: 11 passed
- `backend/db` (`python -m unittest discover -s tests` in `backend/db`): 53 OK

The repository has no linter or formatter configuration. The only CI workflow is the Jira Done gate, which does not run tests.

### Demo runs

| Run | Frames | Events | Rows / PASS / FAIL | Stale pixels (frames checked) | Resumes on event frame | Exit |
|---|---:|---:|---|---|---|---:|
| fixture | 20 | 16 | 40 / 40 / 0 | 0 (13) | 8/8 | 0 |
| 711-01_cr_0.1 | 63 | 6 | 126 / 126 / 0 | 0 (34) | 3/3 | 0 |
| 630-02_cr_0.1 | 50 | 4 | 100 / 100 / 0 | 0 (32) | 2/2 | 0 |

Evidence is attached to the team-restricted [SB-66](https://el-dili.atlassian.net/browse/SB-66) Jira issue:

- fixture: the expected-vs-observed report, `hand_states.csv`, `transitions.json`, `run.json` and the key transition PNGs
- both real clips: the expected-vs-observed reports, `hand_states.csv` and the key transition PNGs

## 10. Known limitations

- **Mask fidelity, not detection quality.** The overlay follows the SB-50 mask exactly. Frames where MediaPipe misses a hand that is in view (for example in 711-01's gap at frames 22-28) are shown as missing. Improving detection is outside SB-66.
- **Taller outputs.** The label band adds 62 pixels above every overlay frame, MP4 and panel. At `--scale 1` on very small videos the label text can be cut off at the right edge; the default scale of 4 has room for it.
- **Codec.** The fixture uses `mp4v`, verified here on macOS. On a machine whose OpenCV cannot read `mp4v` back, the generator falls back to MJPG `.avi` (recorded in `missing_hand_fixture_record.json`). Windows reproduction is part of the teammate check (Section 11).
- **Whole clip in memory**, as in SB-61; fine for short sign clips.
- **Hands only.** Pose and face are not drawn or checked.
- **App and classifier integration** of the overlay is reserved for Sprint 6.

## 11. Data handling

- Videos, `.npz` files, `report.csv` and all generated MP4/PNG/CSV/JSON outputs stay outside the repository. This includes the generated fixture: only its generator and specification are committed.
- `.gitignore` covers `*.mp4`, `*.avi`, `*.npz`, `overlay_out/`, `sb61_out/` and `sb66_out/`.
- PNG, CSV and JSON are not ignored globally because the repository tracks documentation files of those types. The output guard refuses any destination inside a checkout that is not gitignored.
- Tests generate all media in a temporary folder.

## 12. Reproduction checklist

Run from the repository root (Windows: `.venv\Scripts\python` and backslashes, as in Section 7):

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r ml/eval/requirements-dev.txt
.venv/bin/python -m pytest ml/eval/tests -q
.venv/bin/python ml/eval/make_missing_hand_fixture.py --out <SB66_OUT_DIR>/fixture
.venv/bin/python ml/eval/visualize_landmarks.py \
    --video <SB66_OUT_DIR>/fixture/missing_hand_fixture.mp4 \
    --landmarks <SB66_OUT_DIR>/fixture/missing_hand_fixture.npz \
    --expect <SB66_OUT_DIR>/fixture/missing_hand_fixture_expected.json \
    --out <SB66_OUT_DIR>/overlay --verify-transitions
```

Lines to expect, to post on the PR together with your OS:

```text
154 passed
fixture: 20 frames (160x120, 25 fps, mp4v), decoded 20/20; 16 expected events
expected vs observed: 40 rows, 40 PASS, 0 FAIL
missing_hand_fixture: 40 rows, 0 FAIL, 0 stale pixels, 8/8 resumes on the event frame
```

Where git is not installed or directory symlinks cannot be created (for example Windows without the symlink privilege), pytest reports some tests as skipped with a reason. Then the line reads `N passed, M skipped` with N + M = 154 and no failures. Post that line as it is. The overlay command must exit with code 0 (`echo $?` on macOS/Linux, `echo $LASTEXITCODE` in PowerShell). If the fixture line says `MJPG` instead of `mp4v`, use `missing_hand_fixture.avi` as `--video` and report it.

## 13. Sources

1. [SB-61 landmark overlay](SB-61_Landmark_Overlay.md): overlay tool, output guard, run isolation, clip permission basis (Section 2).
2. [SB-50 landmark pipeline](SB-50_Landmark_Pipeline.md): `.npz` format, presence mask, development clips.
3. [MEDIAPIPE_EVAL.md](../MEDIAPIPE_EVAL.md) (SB-15): missing landmarks are zeros with mask 0, no interpolation.
