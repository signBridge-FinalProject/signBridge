// SB-85: the only module that touches the camera, a local video file, and the
// MediaPipe HolisticLandmarker. captureSession.js owns the buffer and the retry
// logic; this module only ever hands it one landmark result at a time and never
// stores, copies, or sends a camera frame, an image, or a recording anywhere
// (AC-4). The model and WASM runtime are served from this app's own origin
// (public/models, public/wasm — see scripts/fetch-model.mjs and
// scripts/prepare-assets.mjs), the same approach as the SB-57 benchmark, so
// running a capture makes no network request beyond that one-time local load.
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

/**
 * Creates one landmark engine. A fresh engine should be created per screen/session;
 * call dispose() when the screen using it unmounts so the camera and the landmarker
 * are released.
 */
export function createLandmarkEngine({ delegate = 'GPU' } = {}) {
  let landmarker = null
  let stream = null
  let objectUrl = null
  let loopHandle = null
  let videoEl = null

  async function loadLandmarker() {
    if (landmarker) return landmarker
    const response = await fetch(MODEL_URL)
    const buffer = await response.arrayBuffer()
    if (!response.ok || !looksLikeModelBundle(new Uint8Array(buffer, 0, Math.min(16, buffer.byteLength)))) {
      throw new Error('Model file not found. Run "npm run fetch-model" and reload.')
    }
    const vision = await FilesetResolver.forVisionTasks(WASM_URL)
    landmarker = await HolisticLandmarker.createFromOptions(vision, {
      baseOptions: { modelAssetBuffer: new Uint8Array(buffer), delegate },
      ...LANDMARKER_OPTIONS,
    })
    return landmarker
  }

  function closeCamera() {
    stream?.getTracks().forEach((track) => track.stop())
    stream = null
    if (videoEl) videoEl.srcObject = null
  }

  function closeLocalVideo() {
    if (objectUrl) URL.revokeObjectURL(objectUrl)
    objectUrl = null
    if (videoEl) videoEl.src = ''
  }

  function stopLoop() {
    loopHandle?.stop()
    loopHandle = null
  }

  /** Opens the camera into videoEl. Returns { ok: true } or { ok: false, reason }. */
  async function openCamera(el) {
    closeLocalVideo()
    closeCamera()
    videoEl = el
    try {
      stream = await navigator.mediaDevices.getUserMedia({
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
    el.srcObject = stream
    await el.play()
    if (!el.videoWidth) await new Promise((resolve) => el.addEventListener('loadeddata', resolve, { once: true }))
    return { ok: true }
  }

  /** Opens a local video file into videoEl for AC-2 (same extraction path as the camera). */
  async function openLocalVideo(el, file) {
    stopLoop()
    closeCamera()
    if (!(file instanceof Blob) || !/^video\//.test(file.type || '')) {
      return { ok: false, reason: 'invalid-file' }
    }
    videoEl = el
    objectUrl = URL.createObjectURL(file)
    el.srcObject = null
    el.src = objectUrl
    try {
      await el.play()
    } catch {
      closeLocalVideo()
      return { ok: false, reason: 'invalid-file' }
    }
    return { ok: true }
  }

  /**
   * Starts the continuous detect loop on the open video element. Calls onFrame(result,
   * timestampMs) for every processed frame — timestampMs strictly increases, matching
   * the SB-57 benchmark loop's own clock — and onFps(fps) roughly once a second. Returns
   * a stop() function. Only one loop may run per engine; starting a new one stops the
   * previous one first.
   */
  async function run({ onFrame, onFps = () => {} }) {
    stopLoop()
    const active = await loadLandmarker()
    const useCallback = typeof videoEl.requestVideoFrameCallback === 'function'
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

    schedule()
    loopHandle = { stop: () => { stopped = true } }
    return () => stopLoop()
  }

  function dispose() {
    stopLoop()
    closeCamera()
    closeLocalVideo()
    landmarker?.close()
    landmarker = null
  }

  return { openCamera, openLocalVideo, closeCamera, closeLocalVideo, run, stop: stopLoop, dispose }
}
