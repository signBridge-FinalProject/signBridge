# SB-85 browser capture: camera, local video, and landmark extraction

[SB-85](https://el-dili.atlassian.net/browse/SB-85) implements bounded single-sign
capture and local-video input, feeding the existing
[SB-73 feature extraction](../frontend/SB-73_Browser_Features.md) (itself
[SB-72's contract](../datasets/SB-72_Landmark_Feature_Contract.md)). This issue does
not recognise or classify a sign: it produces one 98×16 feature vector per finished
capture for a later issue (SB-77) to use, and measures the processing speed this
produces on the demo computer.

**Status:** implementation and unit tests done on 16 December 2026. The browser/camera
checks that need a real device and a real camera — permission states, the FPS
measurement itself, and the no-network check — are not done yet (section 5 and
section 6 are recorded as `_pending_`, not estimated).

## 1. Scope

- Opens the device camera or a local video file and feeds the same chronological
  `HolisticLandmarker` result stream to `extractFeatures()` either way (AC-2).
- Buffers landmark results in memory only, between an explicit Start and Finish
  (AC-5). Camera pixels, a recording, or a video frame image are never kept, copied,
  or sent anywhere; only the landmark coordinates MediaPipe returns are read, once
  per frame (AC-4).
- Reports the processing FPS measured on the computer actually running it, against
  the SoW's ≥15 FPS target, clearly separate from the SB-57 benchmark's own number
  (AC-3): SB-57 measured one reference laptop in a dedicated benchmark page; this is
  the same landmark model running inside the application itself, which carries more
  work per frame (feature extraction, React, routing) and may be run on a different
  computer for the demo.
- Does not mirror, flip, or swap landmark coordinates (SB-72 section 6). A video
  element may be mirrored for display with CSS only; that never reaches the reported
  landmarks (SB-72/SB-76 mirroring concern).

## 2. Files

| File | Purpose |
|---|---|
| `frontend/src/recognition/captureSession.js` | Pure in-memory state machine: start, buffer, finish, retry, bounded buffer. No browser API. |
| `frontend/src/recognition/captureSession.test.js` | 13 `node:test` tests on the state machine, with a stub feature extractor. |
| `frontend/src/recognition/browserCapture.js` | Camera/local-video/`HolisticLandmarker` wiring, permission detection, the continuous detect loop and FPS measurement. Mirrors the engine/session split already used for speech (`browserSpeech.js` / `speechSession.js`). |
| `frontend/src/recognition/CapturePanel.jsx` | React panel: source choice (camera/local video), permission and error states, Start/Finish, retry messaging, FPS readout. |
| `frontend/src/screens.jsx` (`CaptureHarness`) | Internal test screen at `/dahili/kayit`, not listed on the home screen. Exercises the panel on its own, ahead of SB-77 wiring it into a real conversation screen. |
| `frontend/scripts/fetch-model.mjs`, `frontend/scripts/prepare-assets.mjs` | Fetch the same MediaPipe model SB-57 uses, and copy the WASM runtime into `public/`, both gitignored (`frontend/.gitignore`). Identical approach to `benchmark/browser-landmarks`, so the model and runtime are served from this app's own origin, not a CDN, at run time. |
| `docs/frontend/SB-85_Capture.md` | This record. |

## 3. Capture state machine (AC-5, AC-6)

`captureSession.js` owns one bounded in-memory buffer of landmark results:

- `start()` opens a fresh buffer. A second `start()` call while already capturing is
  a no-op — an open buffer is never silently replaced.
- `pushFrame(result, timestampMs)` requires a strictly increasing `timestampMs` per
  capture and throws otherwise. The browser engine's own clock already guarantees
  this (as the SB-57 benchmark loop's clock does), so a violation here is a bug to
  surface, not data to repair. A frame delivered outside an open capture (for
  example one more frame arriving just after `finish()`) is ignored rather than
  corrupting the next capture.
- The buffer is bounded: reaching `MAX_FRAMES` (240, about 16 s at the 15 FPS
  target) finishes the capture automatically, so memory cannot grow without limit
  even if Finish is never clicked.
- `finish()` requests a retry — not an error, not a guessed result — when the
  capture has fewer than `MIN_FRAMES` (8, about 0.5 s) frames (`reason: 'too_short'`)
  or when `extractFeatures()` throws for the buffered clip, for example because no
  pose or hand was ever detected (`reason: 'invalid'`). Only a capture that clears
  both checks reaches `features`.
- `reset()` discards an open or just-finished capture without producing a result,
  for the panel's "Tekrar dene" / "Yeni yakalama" actions.

These bounds and the retry/no-recording behaviour are unit-tested with a stub
extractor (no browser needed): 13 tests in `captureSession.test.js` cover a normal
capture, too-short and extractor-rejected clips, out-of-order timestamps, late
frames after finish, a repeated `start()`, the `MAX_FRAMES` auto-finish, `reset()`,
and `dispose()`.

## 4. Browser wiring (AC-1, AC-2, AC-6)

`browserCapture.js` is the only module that touches `getUserMedia`, a local video
file, and `HolisticLandmarker`:

- `getCameraAvailability()` reports `'unsupported'`, `'granted'`, `'denied'`,
  `'prompt'`, or `'unknown'` (browsers without the Permissions API's `'camera'`
  name) ahead of actually opening the camera.
- `openCamera(videoEl)` requests `getUserMedia` at 1280×720/30 FPS (ideal) and maps
  `NotAllowedError` / `NotFoundError` / `NotReadableError` to `denied` /
  `no-camera` / `camera-busy` for the panel to show in Turkish (AC-1).
- `openLocalVideo(videoEl, file)` feeds a local video file through the identical
  `run()` loop and detect call as the camera path (AC-2), rejecting a non-video
  file as `invalid-file`.
- `run({ onFrame, onFps })` is the continuous detect loop: the same strictly
  increasing timestamp construction as the SB-57 benchmark
  (`Math.max(now(), lastTimestamp + 1)`), reporting FPS roughly once a second from
  a rolling one-second window (AC-3), calling `onFrame` once per processed frame.
  A transient per-frame detector error does not end the capture; it is skipped and
  the loop continues.
- `closeCamera()`/`closeLocalVideo()`/`dispose()` stop every camera track, revoke
  the local-video object URL, stop the detect loop, and close the landmarker, so
  nothing keeps running once the panel is left (AC-6). `CapturePanel.jsx` calls
  `dispose()` from a `useEffect` cleanup on unmount.

This module is not unit-tested directly (it needs a real camera and a real
`HolisticLandmarker`, like `browserSpeech.js` is not unit-tested for the same
reason); section 6 records its verification on a real device once done.

## 5. FPS measurement (AC-3) — on the demo computer, not SB-57's number

_pending._ SB-57 recorded a median of 18.56 FPS on one MacBook Air (Apple M4) in a
dedicated benchmark page with no UI around the detect loop. This issue's number
will come from the capture panel itself — inside the real application, with React,
routing, and `extractFeatures()` also running — on whichever computer is used to
test and demo it, which may or may not be the same laptop. The two numbers must
not be presented as the same measurement. This section will record, once measured:
tester and date, laptop/chip/OS/browser, delegate (GPU/CPU), the measured FPS over
a representative session, and the comparison against the ≥15 FPS target.

## 6. Device verification (AC-1, AC-2, AC-4) — pending

_pending._ To be recorded once run on a real device with a real camera:

- Camera path: permission prompt, granted, denied, and (if testable) no-camera and
  camera-busy states, each showing the expected Turkish message.
- Local-video path: a non-camera video file produces the same feature vector shape
  as a camera capture of comparable length.
- Start/Finish: a capture well under `MIN_FRAMES` requests a retry; a normal single
  sign finishes with a feature vector; a capture left running reaches
  `MAX_FRAMES` and finishes on its own.
- No network: the browser's network panel shows no request once the model and WASM
  runtime are loaded from this app's own origin — confirming AC-4 needs this
  explicit check, not only the code's design.
- `npm test` and `npm run build` pass with the real `@mediapipe/tasks-vision`
  package installed (done without the model present; see section 7).

## 7. Checks run so far

- `npm test` in `frontend/`: 37 passed (13 new for `captureSession.js`; the
  existing 24 `features.js`/speech tests are unaffected).
- `npm run build` passed with `@mediapipe/tasks-vision` added as a dependency and
  `public/wasm` populated by `prepare-assets`. The model file itself
  (`public/models/holistic_landmarker.task`) is fetched from a third-party host
  and was not available in this build environment; it is not needed to build, only
  to run the capture panel.

## 8. Known limitations

- The capture panel does not recognise or classify a sign; it only produces a
  feature vector. Model inference is a separate, later issue.
- `MIN_FRAMES` (8) and `MAX_FRAMES` (240) are fixed defaults chosen for a single
  isolated sign at a 15 FPS-ish processing rate; they are not derived from a
  measured sign-duration distribution.
- The FPS figure measured here depends on the computer it is run on; it is not a
  claim about any other device.
- As with SB-57, the model comes from a third-party host and is not committed.

## 9. Acceptance criteria

| AC | Status |
|---|---|
| AC-1 Camera permission, open/close, denied/missing-camera | Implemented (`browserCapture.js`); real-device verification pending (section 6) |
| AC-2 Local video through the same extraction path | Implemented; real-device verification pending (section 6) |
| AC-3 Measured demo-computer FPS vs ≥15 FPS target, distinct from SB-57 | Measurement method implemented; value pending (section 5) |
| AC-4 No recording/upload by default; network behaviour verified | Designed for (frames never stored, model/WASM served locally); explicit network-panel check pending (section 6) |
| AC-5 Start/Finish for one isolated sign, bounds, retry | Done — `captureSession.js`, unit-tested (section 3) |
| AC-6 Increasing timestamps, bounded buffers, reset, camera cleanup; SB-72/SB-76 mirroring | Done for timestamps/buffers/cleanup (sections 3–4); no mirroring applied, per SB-72 section 6 |
| AC-7 Confluence and Jira links | Pending |
