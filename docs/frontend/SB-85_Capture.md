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
`requestAnimationFrame` fallback path, and keyboard access to "Video seç". Real-device
verification (camera permission states, local-video replay, the AC-5 no-detection
retry, the AC-1 model-load-failure/recovery path, the AC-4 network-panel check, and
keyboard access) was then run on a MacBook Air (Apple M4) in Chrome and is recorded in
sections 5 and 6 below; a handful of optional states (no-camera, camera-busy,
mid-capture camera disconnect, and the source-switch race itself) were not
reproduced, for the reasons given there.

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

SB-57 recorded a median of 18.56 FPS on one MacBook Air (Apple M4) in a dedicated
benchmark page with no UI around the detect loop. This issue's number comes from the
capture panel itself — inside the real application, with React, routing, and
`extractFeatures()` also running. The two numbers are not the same measurement.

- **Tester/date:** Barış Hansu, 16 December 2026.
- **Tested revision:** commit `56f8b69` (the device checks below predate the
  `loopHandle`-ownership fix in a later commit — see section 6's note on that).
- **Device/OS/browser:** MacBook Air (Apple M4), Chrome Version 159.0.8154.59,
  `npm run build` + `npm run preview` (production build, not `npm run dev`).
- **Delegate (GPU/CPU):** not explicitly read out from the `HolisticLandmarker`
  options/logs on this run; MediaPipe's default on this platform/browser is GPU.
  Noted as a gap, not assumed.
- **Measured FPS:** several independent capture sessions (camera and local-video)
  over this session ranged from **16.6 to 23.7 FPS** (individual readings: 16.6,
  18.1, 17.7, 19.1, 18.4, 22.6, 23.7, plus 29.4 FPS on one short local-video clip).
  All readings are at or above the target.
- **Target comparison:** ≥15 FPS target — **met** on every reading taken; the lowest
  observed (16.6 FPS) still clears the target with margin.

## 6. Device verification (AC-1, AC-2, AC-4) — done, with noted gaps

Run on a MacBook Air (Apple M4), Chrome Version 159.0.8154.59, by Barış Hansu on 16
December 2026, against commit `56f8b69` of the production build (`npm run build` +
`npm run preview`):

- **Note on the `loopHandle`-ownership fix (`YasminMlgr`'s re-review).** A later
  commit fixes a bug `YasminMlgr` found by exercising `run()` against a stubbed
  browser/MediaPipe boundary: the stop callback `run()` returns used to call the
  *shared* `stopLoop()` unconditionally, so a stale callback invoked after a newer
  loop had already taken over (the same stale-vs-current ownership question as the
  stream/object-URL fixes above, just for the detect loop itself) stopped that newer
  loop instead of doing nothing. The fix captures the call's own `loopHandle` and
  checks identity before calling `stopLoop()` — same pattern as
  `releaseStaleCamera()`/`releaseStaleVideo()`. No dedicated regression test is
  committed for it: reproducing it needs the same kind of DOM/MediaPipe stub
  harness `YasminMlgr`/`emirersan2135` have each built informally for their own
  reviews, which does not exist in this repo (this module's own real detect-loop
  behaviour is reviewed by code reasoning and real-device use, not a committed unit
  test, for the same reason `run()` as a whole is — see the note at the end of
  section 4). Flagged honestly as a gap rather than claimed as tested; happy to
  build a committed stub harness if the team wants one, time permitting before
  SB-77.
- **Camera path.** Permission granted: camera opens and streams normally. Permission
  denied: camera closed/did not open, with the expected message. "Kamerayı kapat"
  confirmed to actually turn the camera off (not just hide the UI). No-camera,
  camera-busy, and camera-disconnected-mid-capture were **not** tried — they need a
  second physical camera or deliberately disconnecting one mid-session, which was not
  available/attempted this round; left open for a later pass if one of these states
  matters for the demo.
- **Local-video path.** A short local clip loaded paused at frame 0 (did not
  autoplay), played only after pressing "Başla", and "Tekrar dene" correctly replayed
  it from the start rather than finishing instantly. A completed local-video capture
  (106 frames, ~3.7 s, 29.4 FPS) produced a result; its feature-vector shape was not
  independently re-diffed against a camera capture's shape beyond what
  `captureSession.test.js`/`features.js`'s own tests already check.
- **Start/Finish bounds.** The AC-5 no-detection case was confirmed directly: pointing
  the camera away from a person produced "Bu yakalama kullanılamadı (el veya poz
  izlenemedi). Kameraya göre konumunuzu düzeltip tekrar deneyin." — the
  `hasEnoughDetection` retry path. A normal single-sign capture and the `MAX_FRAMES`
  auto-finish (240 frames) were also observed completing normally. A capture
  deliberately held under `MIN_FRAMES` was not separately isolated this round (the
  state machine's `too_short` path is already covered by `captureSession.test.js`).
- **Cancellation (source-switch race).** Not reproduced manually — as expected, since
  camera permission was already granted for the rest of the session, there was no
  permission prompt or other pause to switch source against. The fix is covered by
  code reasoning (section 4) and is not separately device-verified; flagged
  explicitly rather than claimed as tested.
- **Model-load failure.** Renaming `public/models/holistic_landmarker.task` to
  `.task.bak`, **rebuilding** (`npm run build` — serving via `vite preview` means the
  already-built `dist/` copy has to be refreshed, not just the `public/` source) and
  clearing the service worker/site data showed the expected "Tanıma modeli
  yüklenemedi…" message with a working "Tekrar dene". Restoring the file and
  rebuilding again, "Tekrar dene" recovered normal camera operation (confirmed at
  17.7 FPS).
- **No network.** With DevTools Network open for a session of over 60 seconds, the
  only non-origin request was a `POST` to `https://odml.pa.googleapis.com/v1/log`
  (confirmed via its request headers: `:authority: odml.pa.googleapis.com`, `:path:
  /v1/log`), the `@mediapipe/tasks-vision` telemetry call already documented above.
  It carries `Content-Length: 0` — no camera image, landmark, or feature data. No
  other external request was observed.
- **Aspect ratio:** SB-76 is still in progress; once it reports a finding, add it
  here (or state explicitly that 1280×720 (ideal) is unaffected).
- **Keyboard.** "Video seç" is reachable by Tab (confirmed arriving in sequence after
  "Kamera"/"Yerel video"), shows a visible focus ring, and Enter opens the file
  picker — confirmed on the demo browser (Chrome on the MacBook Air above).
- **Fallback frame gate.** Not explicitly checked which path
  (`requestVideoFrameCallback` vs. the `requestAnimationFrame` fallback) Chrome on
  this device actually exercised; left open, as it does not block this PR (both
  paths are covered — the exact path needs no gating, and the fallback's gating is
  unit-tested).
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
| AC-1 Camera permission, open/close, denied/missing-camera | Done — granted/denied and "Kamerayı kapat" verified on a real device (section 6); no-camera/camera-busy/disconnected-mid-capture and the source-switch race not reproduced (optional, section 6) |
| AC-2 Local video through the same extraction path | Done — pause-until-Start, reliable replay, and a completed capture verified on a real device (section 6) |
| AC-3 Measured demo-computer FPS vs ≥15 FPS target, distinct from SB-57 | Done — 16.6–23.7 FPS measured on a MacBook Air (Apple M4)/Chrome, meets the ≥15 FPS target on every reading (section 5) |
| AC-4 No recording/upload by default; network behaviour verified | Done — `@mediapipe/tasks-vision`'s periodic telemetry call to `odml.pa.googleapis.com/v1/log` confirmed as the only non-origin request, zero-length body, no camera/landmark data (section 4, section 6) |
| AC-5 Start/Finish for one isolated sign, bounds, retry, usability check | Done — `captureSession.js`, unit-tested (section 3), including the `hasEnoughDetection` check added after review |
| AC-6 Increasing timestamps, bounded buffers, reset, camera cleanup, async cancellation; SB-72/SB-76 mirroring | Done for timestamps/buffers/cleanup/cancellation, including the panel-level source-switch race and stale-cleanup-ownership fixes from `EgeErdem35`'s review (sections 3–4); no mirroring applied, per SB-72 section 6; aspect-ratio finding pending SB-76 (section 6) |
| AC-7 Confluence and Jira links | Pending |
