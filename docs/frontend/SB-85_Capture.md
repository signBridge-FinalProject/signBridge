# SB-85 browser capture: camera, local video, and landmark extraction

[SB-85](https://el-dili.atlassian.net/browse/SB-85) implements bounded single-sign
capture and local-video input, feeding the existing
[SB-73 feature extraction](../frontend/SB-73_Browser_Features.md) (itself
[SB-72's contract](../datasets/SB-72_Landmark_Feature_Contract.md)). This issue does
not recognise or classify a sign: it produces one 98×16 feature vector per finished
capture for a later issue (SB-77) to use, and measures the processing speed this
produces on the demo computer.

**Status:** implementation and unit tests done on 16 December 2026, revised the same
day to address `emirersan2135` and `YasminMlgr`'s review of PR #75 (local-video
lifecycle, async disposal/cancellation, an AC-5 usability check, AC-1 error/recovery
states, and the AC-4 telemetry note below), then revised again the same day for
`EgeErdem35`'s follow-up review: a source-switching race that could still open the
camera for real (or show a stale/misleading state) after the user had already
switched source, duplicate processing of one un-advanced video frame in the
`requestAnimationFrame` fallback path, and keyboard access to "Video seç". The
browser/camera checks that need a real device and a real camera — permission states,
the FPS measurement itself, and the no-network check — are not done yet (section 5
and section 6 are recorded as `_pending_`, not estimated).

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
| `frontend/src/recognition/captureSession.js` | Pure in-memory state machine: start, buffer, finish, retry, bounded buffer, AC-5 usability check (`hasEnoughDetection`). No browser API. |
| `frontend/src/recognition/captureSession.test.js` | 18 `node:test` tests on the state machine, with a stub feature extractor. |
| `frontend/src/recognition/browserCapture.js` | Camera/local-video/`HolisticLandmarker` wiring, permission detection, the continuous detect loop and FPS measurement. Mirrors the engine/session split already used for speech (`browserSpeech.js` / `speechSession.js`). |
| `frontend/src/recognition/browserCapture.test.js` | 5 `node:test` tests on `createFallbackFrameGate()`, the one pure piece of this module's detect loop (no browser needed). |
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
  capture has fewer than `MIN_FRAMES` (8, about 0.5 s) frames (`reason: 'too_short'`),
  when it fails the AC-5 usability check below (`reason: 'invalid'`), or when
  `extractFeatures()` itself throws for the buffered clip (`reason: 'invalid'`). Only
  a capture that clears all three reaches `features`.
- **AC-5 usability check.** SB-72's `extractFeatures()` deliberately zero-fills a
  frame with no detected pose or hand rather than throwing — it has to tolerate a
  brief, real gap mid-sign — so an exception from `extractFeatures()` alone cannot
  catch a capture where nothing was ever detected (a review finding: 31 frames with
  empty pose/hand lists finished as "done" with an all-zero feature vector).
  `hasEnoughDetection(frames, minFraction = 0.5)` is a separate, capture-level check
  run before extraction: it rejects a clip where fewer than half the frames show any
  detected pose or hand. It is the default `isUsable` passed to
  `createCaptureSession()`; a caller may override it, but `features.js` and its
  SB-72 fallback are unchanged.
- `reset()` discards an open or just-finished capture without producing a result,
  for the panel's "Tekrar dene" / "Yeni yakalama" actions.

These bounds and the retry/no-recording behaviour are unit-tested with a stub
extractor (no browser needed): 18 tests in `captureSession.test.js` cover a normal
capture, too-short and extractor-rejected clips, the AC-5 usability check (both the
default `hasEnoughDetection` and a custom `isUsable` override), out-of-order
timestamps, late frames after finish, a repeated `start()`, the `MAX_FRAMES`
auto-finish, `reset()`, and `dispose()`.

## 4. Browser wiring (AC-1, AC-2, AC-6)

`browserCapture.js` is the only module that touches `getUserMedia`, a local video
file, and `HolisticLandmarker`:

- `getCameraAvailability()` reports `'unsupported'`, `'granted'`, `'denied'`,
  `'prompt'`, or `'unknown'` (browsers without the Permissions API's `'camera'`
  name) ahead of actually opening the camera. `CapturePanel.jsx` calls it before
  `openCamera()` so an unsupported browser or an insecure (non-HTTPS) context gets
  its own message instead of a generic error (AC-1 — a review finding).
- `openCamera(videoEl)` requests `getUserMedia` at 1280×720/30 FPS (ideal) and maps
  `NotAllowedError` / `NotFoundError` / `NotReadableError` to `denied` /
  `no-camera` / `camera-busy` for the panel to show in Turkish (AC-1).
- `openLocalVideo(videoEl, file)` feeds a local video file through the identical
  `run()` loop and detect call as the camera path (AC-2), rejecting a non-video
  file as `invalid-file`. It loads the file but leaves it **paused at frame 0**
  rather than autoplaying — a review finding showed a short clip could run out
  before Start was even pressed, with no way to replay it. A separate
  `playLocalVideo()` rewinds to 0 and starts playback; `CapturePanel.jsx` calls it
  only when the user presses "Başla" (and again on every subsequent "Başla", so
  "Tekrar dene" always replays reliably).
- `run({ onFrame, onFps, onEnded, onDisconnected })` is the continuous detect loop:
  the same strictly increasing timestamp construction as the SB-57 benchmark
  (`Math.max(now(), lastTimestamp + 1)`), reporting FPS roughly once a second from
  a rolling one-second window (AC-3), calling `onFrame` once per processed frame. A
  transient per-frame detector error does not end the capture; it is skipped and
  the loop continues. `onEnded()` fires once when the open video reaches its end —
  for a local-video capture, the panel treats this as the natural end of the sign
  and calls `finish()` (AC-2). `onDisconnected()` fires once if an open camera
  track ends on its own (device unplugged/revoked mid-capture), which the panel
  surfaces as a `camera-disconnected` message instead of leaving the UI stuck on
  "Yakalanıyor…" (AC-1 — a review finding).
- `closeCamera()`/`closeLocalVideo()`/`dispose()` stop every camera track, revoke
  the local-video object URL, stop the detect loop, and close the landmarker, so
  nothing keeps running once the panel is left (AC-6). `CapturePanel.jsx` calls
  `dispose()` from a `useEffect` cleanup on unmount, and also exposes an explicit
  "Kamerayı kapat" / "Videoyu kapat" button so the camera can be closed without
  leaving the screen (AC-1 — a review finding).
- **Cancellation of in-flight opens (AC-6).** Two independent reviews found the
  same bug: if the screen was left (or the user switched source) while
  `getUserMedia()` or the model load was still pending, the camera stream or
  landmarker could still attach itself once the pending promise resolved, leaving
  the camera running with nothing to stop it. Every async step in `openCamera()`,
  `openLocalVideo()`, `playLocalVideo()`, `loadLandmarker()`, and `run()` now
  re-checks an internal `disposed` flag and "open generation" counter after each
  `await`. `dispose()`, `closeCamera()`, and `closeLocalVideo()` all advance the
  generation; a step that resolves after its generation is stale stops whatever it
  just acquired (camera tracks, the landmarker) and returns without attaching
  anything to the engine.
- **Stale cleanup must release only what it owns (AC-6 — an `EgeErdem35` review
  finding).** The engine-level guard above stops the *stale* resource correctly, but
  its cleanup used to call the shared `closeCamera()`/`closeLocalVideo()`, which
  unconditionally cleared the shared `stream`/`objectUrl`/`el.srcObject`/`el.src`
  fields — if a second, newer open had already raced ahead and attached its own
  stream or file to the same element by the time the stale one's cleanup ran, that
  cleanup would wipe out the newer, still-valid resource rather than its own.
  `openCamera()`'s and `openLocalVideo()`'s stale-cleanup paths now always stop/
  revoke their own acquired resource, but only clear the shared fields when those
  still point at the one they themselves acquired (`releaseStaleCamera()` in
  `browserCapture.js` checks `stream === acquired`; `openLocalVideo()`'s own
  `releaseStaleVideo()` checks `objectUrl === myObjectUrl`).
- **Source-switch race at the panel level (AC-1, AC-6 — an `EgeErdem35` review
  finding).** The engine-level generation guard only protects calls already in
  flight on the *engine*; it cannot stop `CapturePanel.jsx` from issuing a *new*
  engine call after the user has switched away. Concretely: `openCamera()` first
  awaits `getCameraAvailability()`, and while that is pending the source/camera
  buttons are still clickable (only `capturing` disables them), so a user could
  switch to "Yerel video" before that resolves; the panel would then still call
  `engineRef.current.openCamera(...)` for real — an unwanted camera prompt/open
  after the UI had already moved to the file flow — and then overwrite the file
  flow's state with the camera open's result (or, if the model-load step inside
  `startLoop()` was the one still pending, show a "model error" for what was really
  just an abandoned, stale attempt). `CapturePanel.jsx` now keeps its own
  `epochRef` counter: `openCamera()`, `openFile()`, `startLoop()`, `handleStart()`,
  `closeSource()`, and unmount each bump it before starting or abandoning an open,
  and each resumes from an `await` only if the counter still matches what it
  captured at the start — otherwise it returns without touching React state, and
  if the engine call it was waiting on did succeed anyway (so some resource is now
  attached), it immediately closes that resource again.
- **Duplicate frame processing in the `requestAnimationFrame` fallback (AC-3,
  AC-5 — an `EgeErdem35` review finding).** `run()` prefers
  `videoEl.requestVideoFrameCallback`, which the browser guarantees fires exactly
  once per presented decoded frame. Without it (the `requestAnimationFrame`
  fallback), the callback can fire more often than the video actually presents a
  new picture (for example a 30 FPS clip under a 60+ Hz display), processing the
  same frame more than once — inflating the reported FPS, and, for a short clip,
  potentially letting it pass the `MIN_FRAMES` minimum on duplicate samples rather
  than genuinely distinct ones. `createFallbackFrameGate()` tracks
  `videoEl.currentTime` and rejects a tick that has not advanced since the last
  one it accepted; `run()` applies it only on the fallback path (the exact
  `requestVideoFrameCallback` path needs no gating). It is a best-effort signal —
  `currentTime` is not specified to be quantised to decode boundaries — but it is
  the same approach used generally before `requestVideoFrameCallback` existed, and
  the gate itself is unit-tested (`browserCapture.test.js`).
- **Keyboard access to "Video seç" (an `EgeErdem35` review finding).** The file
  input was `hidden`, which removes an element from the accessibility tree and the
  tab order entirely — the label wrapping it is not itself a focusable control, so
  the control could not be reached or activated by keyboard at all. The input is
  now visually hidden instead (clipped to 1×1px, `.file-label` in `styles.css`)
  while staying in the DOM and focusable, with the label showing the standard
  focus ring via `:focus-within` since the input itself has no visible box.

This module is not unit-tested directly beyond `createFallbackFrameGate()` above (it
needs a real camera and a real `HolisticLandmarker`, like `browserSpeech.js` is not
unit-tested for the same reason); section 6 records its verification on a real
device once done.

**AC-4 correction — library telemetry.** The `@mediapipe/tasks-vision` package's own
Privacy Notice states that its Tasks APIs send periodic usage/performance telemetry
to a Google endpoint (`https://odml.pa.googleapis.com/v1/log` in the 1.3.0 bundle),
independent of anything this app's code does. This review finding means the
original claim of "no network request beyond the one-time local load" was too broad:
no camera image, landmark, or feature vector is included in that call, but the call
itself happens. This PR documents it rather than blocking it with a CSP rule, since
`connect-src` is an app-wide policy decision that affects more than this issue
(for example SB-70's local Piper service) and is left for a separate, deliberate
change; section 6 records the network-panel check that confirms no capture data
itself leaves the device.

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

- Camera path: permission prompt, granted, denied, and (if testable) no-camera,
  camera-busy, and camera-disconnected-mid-capture states, each showing the
  expected Turkish message; closing with "Kamerayı kapat" actually turns off the
  camera (browser camera indicator off).
- Local-video path: a short clip (shorter than the time to press Start) captures
  correctly from frame 0 after pressing "Başla", and "Tekrar dene" replays it
  rather than finishing instantly with "too short"; a non-camera video file
  produces the same feature vector shape as a camera capture of comparable length.
- Start/Finish: a capture well under `MIN_FRAMES` requests a retry; a capture
  pointed away from a person for its whole length requests a retry (AC-5,
  `hasEnoughDetection`); a normal single sign finishes with a feature vector; a
  capture left running reaches `MAX_FRAMES` and finishes on its own.
- Cancellation: leaving the screen (or switching source) while the permission
  prompt or the model is still loading does not leave the camera running
  afterwards (browser camera indicator off within a second or two).
- Model-load failure: renaming/removing `public/models/holistic_landmarker.task`
  shows the `model-error` message instead of leaving the FPS line stuck at
  "İşleme hızı ölçülüyor…", and "Tekrar dene" recovers once the file is restored.
- No network: the browser's network panel shows no request carrying camera data
  once the model and WASM runtime are loaded from this app's own origin, over a
  session of at least 60 seconds and again after leaving the screen (the
  `@mediapipe/tasks-vision` telemetry call noted above is flushed on that cadence;
  confirming AC-4 needs this explicit check, not only the code's design).
- Aspect ratio: SB-76 is still in progress; once it reports a finding, add it here
  (or state explicitly that 1280×720 (ideal) is unaffected).
- Keyboard: "Video seç" is reachable by Tab and activatable with Enter/Space, with a
  visible focus ring, on the actual demo browser (fixed per `EgeErdem35`'s review;
  confirm it holds outside the browser used to find the original bug).
- Fallback frame gate: on the demo browser/device, confirm whether
  `requestVideoFrameCallback` is actually used (most current desktop/mobile
  browsers support it) or whether the `requestAnimationFrame` fallback path (and
  therefore `createFallbackFrameGate()`) is the one exercised; if it's the
  fallback, sanity-check the reported FPS/frame count against a known clip length.
- `npm test` and `npm run build` pass with the real `@mediapipe/tasks-vision`
  package installed (done without the model present; see section 7).

## 7. Checks run so far

- `npm test` in `frontend/`: 47 passed (18 for `captureSession.js`; 5 new for
  `browserCapture.js`'s `createFallbackFrameGate()`, added for `EgeErdem35`'s
  frame-counting finding; the existing 24 `features.js`/speech tests are
  unaffected and `features.js` itself was not changed).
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
| AC-4 No recording/upload by default; network behaviour verified | Designed for (frames never stored, model/WASM served locally); `@mediapipe/tasks-vision`'s own periodic telemetry call documented, not blocked (section 4); explicit network-panel check pending (section 6) |
| AC-5 Start/Finish for one isolated sign, bounds, retry, usability check | Done — `captureSession.js`, unit-tested (section 3), including the `hasEnoughDetection` check added after review |
| AC-6 Increasing timestamps, bounded buffers, reset, camera cleanup, async cancellation; SB-72/SB-76 mirroring | Done for timestamps/buffers/cleanup/cancellation, including the panel-level source-switch race and stale-cleanup-ownership fixes from `EgeErdem35`'s review (sections 3–4); no mirroring applied, per SB-72 section 6; aspect-ratio finding pending SB-76 (section 6) |
| AC-7 Confluence and Jira links | Pending |
