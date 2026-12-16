// SB-85: the only module that touches the camera, a local video file, and the
// MediaPipe HolisticLandmarker. captureSession.js owns the buffer and the retry
// logic; this module only ever hands it one landmark result at a time and never
// stores, copies, or sends a camera frame, an image, or a recording anywhere
// (AC-4). The model and WASM runtime are served from this app's own origin
// (public/models, public/wasm — see scripts/fetch-model.mjs and
// scripts/prepare-assets.mjs), the same approach as the SB-57 benchmark, so this
// module makes no network request of its own beyond that one-time local load.
//
// AC-4 note: @mediapipe/tasks-vision (the library itself, not this module) sends
// its own usage/performance telemetry to a Google endpoint roughly once a minute
// while a HolisticLandmarker is open, per its package Privacy Notice. No camera
// image, landmark, or feature vector is included in that call — see
// docs/frontend/SB-85_Capture.md section 4 for how to verify this and the policy
// decision on it.
//
// Mirroring: this module never mirrors, flips, or swaps the landmark coordinates
// it reports (SB-72 section 6 — the feature contract assumes unmirrored MediaPipe
// semantics). A video element may be mirrored for display with CSS only
// (`transform: scaleX(-1)`); that is a presentation choice made by the caller and
// is kept out of this module so it can never leak into the reported landmarks.

import { FilesetResolver, HolisticLandmarker } from '@mediapipe/tasks-vision'

const MODEL_URL = '/models/holistic_landmarker.task'
const WASM_URL = '/wasm'
const LANDMARKER_OPTIONS = {
  runningMode: 'VIDEO',
  minFaceDetectionConfidence: 0.5,
  minPoseDetectionConfidence: 0.5,
  minHandLandmarksConfidence: 0.5,
  outputFaceBlendshapes: false,
  outputPoseSegmentationMasks: false,
}
const REQUESTED_CAMERA = { width: 1280, height: 720, frameRate: 30 }
const FPS_WINDOW_MS = 1000 // how often onFps reports, and the rolling window it averages over

/** A .task bundle is a ZIP archive that can start with a short prefix before "PK\x03\x04". */
function looksLikeModelBundle(bytes) {
  const limit = Math.min(bytes.length, 16) - 3
  for (let i = 0; i < limit; i++) {
    if (bytes[i] === 0x50 && bytes[i + 1] === 0x4b && bytes[i + 2] === 0x03 && bytes[i + 3] === 0x04) return true
  }
  return false
}

/** 'unsupported' | 'prompt' | 'granted' | 'denied' | 'unknown' (Permissions API not available). */
export async function getCameraAvailability(nav = navigator) {
  if (!nav?.mediaDevices?.getUserMedia) return 'unsupported'
  if (!nav.permissions?.query) return 'unknown'
  try {
    const status = await nav.permissions.query({ name: 'camera' })
    return status.state // 'granted' | 'denied' | 'prompt'
  } catch {
    return 'unknown' // some browsers do not support the 'camera' permission name
  }
}

function describeOpenError(error) {
  if (error?.name === 'NotAllowedError') return 'denied'
  if (error?.name === 'NotFoundError') return 'no-camera'
  if (error?.name === 'NotReadableError') return 'camera-busy'
  return 'error'
}

function stopTracks(stream) {
  stream?.getTracks().forEach((track) => track.stop())
}

/**
 * Without `requestVideoFrameCallback`, `requestAnimationFrame` can fire more often
 * than the video actually presents a new decoded picture (for example a 30 FPS clip
 * under a 60+ Hz display). Processing the same picture twice would inflate the
 * reported FPS and could let a clip shorter than `MIN_FRAMES` pass the minimum on
 * duplicate samples alone (a review finding). This gate is a best-effort signal, not
 * a guarantee every call maps to a distinct decoded frame — `videoElement.currentTime`
 * is not specified to be quantised to decode boundaries — but it is the same
 * approach used before `requestVideoFrameCallback` existed, and is only used when
 * that API (which IS exact) is unavailable. Exported so the gating decision itself
 * is unit-testable without a real video element (AC-3, AC-5).
 */
export function createFallbackFrameGate() {
  let lastVideoTime = -1
  return {
    isNewFrame(videoTime) {
      if (videoTime === lastVideoTime) return false
      lastVideoTime = videoTime
      return true
    },
  }
}

/**
 * Creates one landmark engine. A fresh engine should be created per screen/session;
 * call dispose() when the screen using it unmounts so the camera and the landmarker
 * are released.
 *
 * AC-6: every async step below re-checks `disposed` and the open "generation" after
 * each await. dispose(), closeCamera(), and closeLocalVideo() all advance the
 * generation, so a getUserMedia()/model-load/play() that resolves after the screen
 * was left, or after the user switched source while opening, is recognised as stale
 * and torn down immediately instead of being attached to the engine.
 */
export function createLandmarkEngine({ delegate = 'GPU' } = {}) {
  let landmarker = null
  let stream = null
  let objectUrl = null
  let loopHandle = null
  let videoEl = null
  let disposed = false
  let openGeneration = 0

  function currentGeneration() {
    return openGeneration
  }

  function isStale(myGeneration) {
    return disposed || myGeneration !== openGeneration
  }

  async function loadLandmarker(myGeneration) {
    if (landmarker) return landmarker
    const response = await fetch(MODEL_URL)
    if (isStale(myGeneration)) throw new Error('cancelled')
    const buffer = await response.arrayBuffer()
    if (isStale(myGeneration)) throw new Error('cancelled')
    if (!response.ok || !looksLikeModelBundle(new Uint8Array(buffer, 0, Math.min(16, buffer.byteLength)))) {
      throw new Error('Model file not found. Run "npm run fetch-model" and reload.')
    }
    const vision = await FilesetResolver.forVisionTasks(WASM_URL)
    if (isStale(myGeneration)) throw new Error('cancelled')
    const created = await HolisticLandmarker.createFromOptions(vision, {
      baseOptions: { modelAssetBuffer: new Uint8Array(buffer), delegate },
      ...LANDMARKER_OPTIONS,
    })
    if (isStale(myGeneration)) {
      created.close()
      throw new Error('cancelled')
    }
    landmarker = created
    return landmarker
  }

  function closeCamera() {
    openGeneration += 1
    stopTracks(stream)
    stream = null
    if (videoEl) videoEl.srcObject = null
  }

  function closeLocalVideo() {
    openGeneration += 1
    if (objectUrl) URL.revokeObjectURL(objectUrl)
    objectUrl = null
    if (videoEl) {
      videoEl.pause?.()
      videoEl.src = ''
    }
  }

  function stopLoop() {
    loopHandle?.stop()
    loopHandle = null
  }

  /**
   * Releases `acquired` (a stream this call just obtained) and, only if the shared
   * `stream`/`el.srcObject` still refer to it, clears those too. A stale call must
   * stop its own tracks either way, but must never touch a newer call's stream or
   * video-element state — a review finding: a late cleanup here was clearing
   * `el.srcObject` (and the shared `stream` reference) unconditionally, which could
   * wipe out a newer, still-valid camera stream that a different open already
   * attached to the same element while this one was in flight.
   */
  function releaseStaleCamera(acquired, el) {
    stopTracks(acquired)
    if (stream === acquired) {
      stream = null
      if (el) el.srcObject = null
    }
  }

  /** Opens the camera into videoEl. Returns { ok: true } or { ok: false, reason }. */
  async function openCamera(el) {
    closeLocalVideo()
    closeCamera() // also advances the generation, invalidating any open already in flight
    const myGeneration = currentGeneration()
    videoEl = el
    let acquired
    try {
      acquired = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: {
          width: { ideal: REQUESTED_CAMERA.width },
          height: { ideal: REQUESTED_CAMERA.height },
          frameRate: { ideal: REQUESTED_CAMERA.frameRate },
        },
      })
    } catch (error) {
      return { ok: false, reason: describeOpenError(error) }
    }
    if (isStale(myGeneration)) {
      stopTracks(acquired) // never attached; the screen was left, or a different source was chosen, while permission was pending
      return { ok: false, reason: 'cancelled' }
    }
    stream = acquired
    el.srcObject = stream
    try {
      await el.play()
    } catch (error) {
      releaseStaleCamera(acquired, el)
      return { ok: false, reason: describeOpenError(error) }
    }
    if (isStale(myGeneration)) {
      releaseStaleCamera(acquired, el)
      return { ok: false, reason: 'cancelled' }
    }
    if (!el.videoWidth) await new Promise((resolve) => el.addEventListener('loadeddata', resolve, { once: true }))
    if (isStale(myGeneration)) {
      releaseStaleCamera(acquired, el)
      return { ok: false, reason: 'cancelled' }
    }
    return { ok: true }
  }

  /**
   * Opens a local video file into videoEl for AC-2 (same extraction path as the
   * camera). The video is loaded but left paused at frame 0: playback only starts
   * when playLocalVideo() is called (CapturePanel calls it on "Başla"), so a short
   * clip can never finish before the user has pressed Start.
   */
  async function openLocalVideo(el, file) {
    stopLoop()
    closeCamera()
    closeLocalVideo() // advances the generation again, invalidating any open already in flight
    const myGeneration = currentGeneration()
    if (!(file instanceof Blob) || !/^video\//.test(file.type || '')) {
      return { ok: false, reason: 'invalid-file' }
    }
    videoEl = el
    const myObjectUrl = URL.createObjectURL(file)
    objectUrl = myObjectUrl
    el.srcObject = null
    el.src = myObjectUrl

    // Releases this call's own object URL (always; nobody else can reference it) and,
    // only if the shared `objectUrl`/`el.src` still refer to it, clears those too. A
    // review finding: calling the shared closeLocalVideo() here could revoke a newer
    // call's object URL and reset `el.src` out from under it, if a second file was
    // opened while this one was still waiting on "loadedmetadata".
    function releaseStaleVideo() {
      URL.revokeObjectURL(myObjectUrl)
      if (objectUrl === myObjectUrl) {
        objectUrl = null
        el.pause?.()
        el.src = ''
      }
    }

    try {
      await new Promise((resolve, reject) => {
        function cleanup() {
          el.removeEventListener('loadedmetadata', onLoaded)
          el.removeEventListener('error', onError)
        }
        function onLoaded() { cleanup(); resolve() }
        function onError() { cleanup(); reject(new Error('invalid-file')) }
        el.addEventListener('loadedmetadata', onLoaded, { once: true })
        el.addEventListener('error', onError, { once: true })
      })
    } catch {
      releaseStaleVideo()
      return { ok: false, reason: 'invalid-file' }
    }
    if (isStale(myGeneration)) {
      releaseStaleVideo()
      return { ok: false, reason: 'cancelled' }
    }
    el.pause?.()
    el.currentTime = 0
    return { ok: true }
  }

  /** Rewinds to frame 0 and starts playback of an already-opened local video. */
  async function playLocalVideo() {
    if (!videoEl || !objectUrl) return { ok: false, reason: 'invalid-file' }
    const myGeneration = currentGeneration()
    try {
      videoEl.currentTime = 0
      await videoEl.play()
    } catch {
      return { ok: false, reason: 'invalid-file' }
    }
    if (isStale(myGeneration)) return { ok: false, reason: 'cancelled' }
    return { ok: true }
  }

  /**
   * Starts the continuous detect loop on the open video element. Calls onFrame(result,
   * timestampMs) for every processed frame — timestampMs strictly increases, matching
   * the SB-57 benchmark loop's own clock — and onFps(fps) roughly once a second.
   * onEnded() fires once when the open video (camera or file) ends; this is how a
   * local-video capture finishes itself at end of clip (AC-2). onDisconnected() fires
   * once if an open camera track ends on its own (device unplugged or revoked)
   * (AC-1). Only one loop may run per engine; starting a new one stops the previous
   * one first. Throws if the model fails to load, or if the open was abandoned
   * (dispose()/closeCamera()/closeLocalVideo() called) while the model was loading.
   */
  async function run({ onFrame, onFps = () => {}, onEnded, onDisconnected }) {
    stopLoop()
    const myGeneration = currentGeneration()
    const active = await loadLandmarker(myGeneration) // throws 'cancelled' or a model-load error
    if (isStale(myGeneration)) throw new Error('cancelled')

    const useCallback = typeof videoEl.requestVideoFrameCallback === 'function'
    const fallbackGate = useCallback ? null : createFallbackFrameGate()
    let lastTimestamp = -Infinity
    let stopped = false
    let windowStart = performance.now()
    let windowFrames = 0

    function schedule() {
      if (stopped) return
      if (useCallback) videoEl.requestVideoFrameCallback(onVideoFrame)
      else requestAnimationFrame(() => onVideoFrame(performance.now()))
    }

    function onVideoFrame() {
      if (stopped) return
      // AC-3, AC-5: without requestVideoFrameCallback, reject a tick that is not yet a
      // new decoded picture (a review finding — see createFallbackFrameGate above).
      if (fallbackGate && !fallbackGate.isNewFrame(videoEl.currentTime)) {
        schedule()
        return
      }
      const begin = performance.now()
      const timestamp = Math.max(begin, lastTimestamp + 1)
      lastTimestamp = timestamp
      let result
      try {
        result = active.detectForVideo(videoEl, timestamp)
      } catch {
        schedule() // a transient per-frame detector error should not end the capture
        return
      }
      onFrame(result, timestamp)
      windowFrames += 1
      const elapsed = performance.now() - windowStart
      if (elapsed >= FPS_WINDOW_MS) {
        onFps((windowFrames * 1000) / elapsed)
        windowFrames = 0
        windowStart = performance.now()
      }
      schedule()
    }

    function handleVideoEnded() { onEnded?.() }
    const track = stream?.getVideoTracks?.()[0]
    function handleTrackEnded() { stopLoop(); onDisconnected?.() }

    videoEl.addEventListener('ended', handleVideoEnded)
    track?.addEventListener('ended', handleTrackEnded)

    schedule()
    loopHandle = {
      stop: () => {
        stopped = true
        videoEl?.removeEventListener('ended', handleVideoEnded)
        track?.removeEventListener('ended', handleTrackEnded)
      },
    }
    // A review finding (YasminMlgr): the returned stop callback used to call the
    // shared stopLoop() unconditionally. If the caller held onto a stale callback
    // from an earlier, since-abandoned run() (CapturePanel.jsx's startLoop() does
    // this deliberately — see its own epoch check right after this call resolves)
    // and invoked it *after* a newer run() had already replaced loopHandle with a
    // new loop, calling it stopped that newer loop instead of doing nothing: by
    // then there was nothing of this call's own left to stop (a newer run() always
    // stops the previous loop itself, as the first line of this function does).
    // Capturing this call's own loopHandle and checking identity before calling
    // stopLoop() makes a stale stop callback a no-op once a newer loop has taken
    // over, the same ownership-before-shared-mutation pattern already used by
    // releaseStaleCamera()/releaseStaleVideo() above.
    const myLoopHandle = loopHandle
    return () => {
      if (loopHandle === myLoopHandle) stopLoop()
    }
  }

  function dispose() {
    disposed = true
    openGeneration += 1
    stopLoop()
    closeCamera()
    closeLocalVideo()
    landmarker?.close()
    landmarker = null
  }

  return { openCamera, openLocalVideo, playLocalVideo, closeCamera, closeLocalVideo, run, stop: stopLoop, dispose }
}
