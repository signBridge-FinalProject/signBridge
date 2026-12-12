# SB-57 — Browser Landmark Processing Benchmark

- **Jira:** [SB-57](https://el-dili.atlassian.net/browse/SB-57)
- **Related:** SB-15 (MediaPipe feasibility), SB-50 (landmark extraction pipeline), SB-61 (landmark overlay), SoW D10 and criterion 7
- **Status:** The benchmark tool is built and tested. The device measurement was recorded on 11 Dec 2026 (section 7): median **18.56** processing FPS over three 60 s runs on one MacBook Air (Apple M4) with the GPU delegate. The ≥15 FPS target is met on this laptop. Independent approval and merge are pending (AC-6).

## 1. Scope

SoW criterion 7 asks for a benchmark of browser landmark processing: camera permission, on-device landmark extraction, and a result compared with the ≥15 FPS laptop target. SB-50 and SB-61 measured and checked landmarks offline on video files. This issue adds the missing browser measurement on a laptop camera. It does not measure phones, classification time or end-to-end latency, and it does not train or evaluate sign recognition.

## 2. What is measured

| Quantity | Definition |
| --- | --- |
| **Processing FPS** (the reported result) | Camera frames for which `detectForVideo` completed, divided by the elapsed measurement time. Elapsed time runs from the end of the last warm-up frame to the end of the last measured frame. |
| Camera FPS | Frames the browser presented from the camera during the same period (`requestVideoFrameCallback` `presentedFrames`). Shown for context; it is not the result. |
| Skipped camera frames | Camera FPS frames minus processed frames. A slow device skips frames because the next frame is requested only after the previous one is done. |
| Per-frame time | Mean, median, p95 and maximum duration of one `detectForVideo` call. |
| Landmark group sizes | Number of pose, face and hand landmarks in the first measured frame that has a face, and the number of frames in which each group was present. Only counts are kept. |

The first 30 processed frames are a warm-up (model and GPU start-up) and are not counted. The default measurement is 60 seconds and 30 or 120 seconds can be chosen. The result of a device is the **median of three runs**; every run is kept in the result file. A run during which the tab was hidden is flagged and must be repeated.

A run below 15 FPS is a valid result. Per SB-57 AC-4 it closes the benchmark with the product target recorded as unmet.

## 3. Configuration

| Item | Value |
| --- | --- |
| Library | `@mediapipe/tasks-vision` 1.3.0 (exact version in `package.json`; the installed version is also written to every result) |
| Task | `HolisticLandmarker`, running mode `VIDEO` |
| Model | `holistic_landmarker.task`, float16, from the [MediaPipe Holistic Landmarker model card](https://huggingface.co/litert-community/MediaPipe-HolisticLandmarker). Not committed. The page records its size and SHA-256. |
| Delegate | `GPU` (WebGL) or `CPU` (WASM), chosen on the page and recorded per run. There is no silent fallback: if the chosen delegate fails to start, an error is shown. |
| Options set | `minFaceDetectionConfidence` 0.5, `minPoseDetectionConfidence` 0.5, `minHandLandmarksConfidence` 0.5, `outputFaceBlendshapes` false, `outputPoseSegmentationMasks` false. All other options use the library defaults. |
| Camera request | `getUserMedia`, 1280×720 and 30 FPS as ideal values, no audio. The settings the browser actually granted are recorded. |
| Work per frame | One `detectForVideo` call only. Nothing is drawn, copied or saved. |

**Landmark layout.** SB-50 extracts with the legacy Python Holistic solution (`legacy_holistic_543`: 33 pose, 468 face, 2×21 hand landmarks). The browser Holistic Landmarker task returns a 478-point face (553 landmarks in total), as flagged in SB-50 section 5 and in the SB-18 feedback item D-7. This benchmark does **not** decide that question. It measures the browser task as it exists, so the result describes the browser Holistic Landmarker configuration above. If the team later selects another layout or model (for example a lighter pose-and-hands configuration), the benchmark has to be repeated for it.

## 4. Privacy

- Frames are processed in the page on the device. The page makes no request that contains frame data and sends no results anywhere; the model and WASM runtime come from the local server.
- Frames are not drawn to a canvas, copied, recorded or saved. Landmark values are counted and dropped. The result file contains setup text, environment details and timings only.
- The camera is stopped when a run ends or fails. The camera device label is recorded in the result file (for example "FaceTime HD Camera"); remove it before publishing a result if that is not wanted.

## 5. Run it

Use Node.js 22.12 or newer and Chrome (or another browser with `requestVideoFrameCallback`). From the repository root:

```sh
cd benchmark/browser-landmarks
npm ci
npm run fetch-model     # downloads holistic_landmarker.task into public/models (not committed)
npm run dev             # http://127.0.0.1:5174
```

Open <http://127.0.0.1:5174/>, fill in the required test setup (laptop model, chip, OS and version, lighting, power), choose the delegate and press **Allow camera and start benchmark**. Allow the camera when the browser asks. Keep the tab in front, stay in view of the camera and move your hands as you would when signing for the whole run. When all runs are done use **Download results (JSON)** and **Copy table (Markdown)**.

Recommended protocol for one device: plugged in, nothing else heavy running, one warm-up page load, then three runs of 60 s with the same delegate, and optionally three more with the other delegate. Report phone results separately (SoW criterion 7); this issue covers the laptop only.

`npm test` runs the unit tests and `npm run build` makes a production bundle. If the model download fails, download the file from the model card and place it at `benchmark/browser-landmarks/public/models/holistic_landmarker.task`.

## 6. Verification of the tool

The first three checks below were made without the real model, because the model host is not reachable from the build environment. They show that the measurement logic and the browser loop work. **They say nothing about MediaPipe speed.** The real-model measurement is section 7.

- `npm test` in `benchmark/browser-landmarks`: 15 tests passed (16 after the model-header fix below). A fake clock and a fake camera cover: FPS as completed frames over elapsed time; a device that keeps up (no skipped frames); a slow device (frames skipped, target not met); warm-up frames excluded, including a slow warm-up that must not lower the result; strictly increasing timestamps; landmark counts without storing landmark values; abort; an inference error; the median of three runs and the Markdown table; the required-fields check and browser-name parsing.
- A headless Chrome run with a fake camera and a stub landmarker (fixed 5 ms and 120 ms per frame) through the real `requestVideoFrameCallback` loop: the 5 ms stub processed every camera frame (19.97 FPS of 19.97 camera FPS, 0 skipped); the 120 ms stub gave 8.3 FPS with 35 camera frames skipped. The page also showed the required-fields message and the "model file not found" message, and served the WASM file with the correct MIME type.
- `npm run build` passed.
- **Found with the real model (11 Dec 2026).** The first attempt on the real laptop showed "Model file not found" although the file had been downloaded. The real `holistic_landmarker.task` starts with four zero bytes before the ZIP header, and the check looked for `PK` in the first two bytes. The stub-based checks could not show this. The check now searches the ZIP header `PK\x03\x04` in the first 16 bytes (`looksLikeModelBundle`, with a unit test for a prefixed header, a plain header, an HTML page and too-short input). `npm test` then passed 16 tests and `npm run build` passed. That attempt measured nothing.

## 7. Device results

**Measured on 11 Dec 2026**: three runs of 60 s with the GPU delegate on one laptop. The figures below are copied from the JSON report that the page generated. The report is not committed because it contains the camera device identifier.

| Field | Value |
| --- | --- |
| Tester and date | Barış Hansu, 11 Dec 2026, runs started 19:57, 19:58 and 19:59 UTC (about 22:57 to 23:00 local time). The page was operated by the AI assistant Claude in the tester's Chrome; the tester sat in front of the camera. |
| Laptop model, chip, RAM | MacBook Air 13-inch (2025), Apple M4 (10 logical cores), 16 GB |
| Operating system and version | macOS 26.6.2 (25G83) |
| Browser and version | Google Chrome 158.0.8127.109, GPU renderer `ANGLE (Apple, ANGLE Metal Renderer: Apple M4)` |
| MediaPipe version and model SHA-256 | `@mediapipe/tasks-vision` 1.3.0; `holistic_landmarker.task`, 13,683,609 bytes, SHA-256 `e2dab61191e2dcd0a15f943d8e3ed1dce13c82dfa597b9dd39f562975a50c3f8` |
| Landmark configuration | HolisticLandmarker, running mode `VIDEO`, confidences 0.5, no blendshapes, no segmentation masks (section 3) |
| Camera (granted resolution and rate) | Built-in "MacBook Air Camera", 1280×720 at 30 FPS |
| Lighting and power | Dim room (only a desk lamp on), plugged in |
| Measurement duration and warm-up | 60 s per run, 30 warm-up frames not counted, GPU (WebGL) delegate in all three runs, tab visible in all three runs |

| Run | Delegate | Frames processed | Duration (s) | Processing FPS | Camera FPS | Median ms/frame | p95 ms/frame | ≥15 FPS |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | GPU | 1109 | 60.037 | 18.47 | 29.98 | 52.7 | 70.0 | met |
| 2 | GPU | 1123 | 60.031 | 18.71 | 30.00 | 52.2 | 69.7 | met |
| 3 | GPU | 1114 | 60.020 | 18.56 | 30.01 | 51.6 | 70.5 | met |

**Median processing FPS over the three runs: 18.56.**

**Result against the SoW target (≥15 FPS):** met on this laptop (all three runs 18.47 to 18.71 FPS). Processing, not the camera, is the limit: the camera delivered about 30 FPS and 678 to 691 of about 1800 camera frames per run were not processed. The slowest single frame was 73.7 ms.

Notes on the runs:

- Landmarks were returned in most processed frames of every run: pose in all of them, face in 92% to 98%, each hand in 93% to 98% (from `framesWithGroup` in the report). The tester was asked to sit in front of the camera and move his hands; the movement was not otherwise controlled or counted.
- The CPU (WASM) delegate was not measured.
- Other applications that were open were not recorded.

## 8. Known limitations

- One laptop and one browser per result. Nothing here applies to other laptops, browsers or phones. The result is from a 2025 MacBook Air with an Apple M4 chip on power; it is not claimed to represent a mid-range laptop of the SoW.
- The three runs were made back to back in one session with one lighting condition (dim room, desk lamp). Other lighting, a different distance to the camera and a different amount of hand movement can change the result, because the work per frame depends on what is detected.
- The layout decision D-7 is not decided here: the browser task returns 553 landmarks (478-point face) and SB-50 uses `legacy_holistic_543`. The speed figure applies to the browser task.
- The camera frame rate and the browser's scheduling limit the result. A laptop that processes faster than the camera delivers frames reports the camera rate, not its maximum speed. Camera FPS is shown next to the result for this reason.
- The benchmark measures landmark processing only. Classification time, drawing, avatar playback and end-to-end latency are not included.
- The mid-range laptop of the SoW is not defined by model in the repository. The result states exactly which laptop was used and does not claim that it is mid-range.
- The model is downloaded from a third-party host when the tool is set up; its SHA-256 is recorded with each result.

## 9. Acceptance criteria

| AC | Status |
| --- | --- |
| AC-1 Repeatable browser benchmark, camera permission, local processing, frames not saved | Done: `benchmark/browser-landmarks`, section 4 and section 5 |
| AC-2 Hardware, browser and MediaPipe versions, landmark configuration, camera resolution, lighting, duration recorded | Done: recorded in section 7 (laptop, chip, OS, browser, MediaPipe version, model SHA-256, landmark configuration, camera 1280×720 at 30 FPS, lighting, power, 60 s runs) |
| AC-3 Processing FPS from completed frames and elapsed time, with frame count and duration | Done: 18.47, 18.71 and 18.56 FPS with frame counts and durations (section 7); median 18.56 |
| AC-4 Comparison with ≥15 FPS and rerun instructions | Done: ≥15 FPS target met on this laptop (section 7); rerun instructions in section 5 |
| AC-5 Branch `SB-57`, key in commits, PR to `main` | Done |
| AC-6 Independent approval, checks, merge | Pending |
| AC-7 Confluence record and Jira links | Confluence summary page and a Jira comment with the PR link, evidence and limitations (merge pending) |
