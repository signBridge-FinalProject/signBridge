// SB-85: the in-memory state machine for one bounded, single-sign capture.
// This module touches no browser API (no camera, no MediaPipe, no DOM) so it can be
// unit-tested without a browser. The camera/local-video/landmarker wiring that feeds
// it lives in browserCapture.js (SB-85), following the engine/session split already
// used for speech (browserSpeech.js / speechSession.js).
//
// Contract:
// - start() opens a bounded in-memory buffer. Only landmark results are kept, never
//   camera pixels, a recording or a video frame image (AC-4). Nothing is recorded or
//   uploaded; the buffer lives in memory for this capture only and is discarded on
//   finish() or reset().
// - pushFrame() requires a strictly increasing timestamp per capture (AC-6). A frame
//   delivered out of order is a caller bug (the engine's own clock must already be
//   monotonic, as the SB-57 benchmark loop is) and throws rather than silently
//   accepting bad data.
// - The buffer is bounded: reaching maxFrames finishes the capture automatically, so
//   memory cannot grow without bound (AC-6).
// - finish() requests a retry instead of a result when the capture has too few frames,
//   when too little of the clip shows a detected pose or hand, or when feature
//   extraction rejects it as invalid (AC-5). It never guesses a result from
//   insufficient or invalid data.

export const MIN_FRAMES = 8 // about 0.5 s at the 15 FPS SoW target; shorter is unlikely to hold a full sign
export const MAX_FRAMES = 240 // about 16 s at 15 FPS; bounds the in-memory buffer (AC-6)

// AC-5: SB-72's extractFeatures() deliberately zero-fills a frame with no detected
// pose or hand rather than throwing (it must tolerate brief, real gaps mid-sign), so
// an exception from extractFeatures() alone cannot catch a capture where nothing was
// ever detected. hasEnoughDetection() is a separate, capture-level usability check
// applied before extraction, so features.js and its SB-72 fallback stay untouched.
export const MIN_DETECTION_FRACTION = 0.5

function frameHasDetection(frame) {
  return (
    (Array.isArray(frame?.poseLandmarks) && frame.poseLandmarks.length > 0) ||
    (Array.isArray(frame?.leftHandLandmarks) && frame.leftHandLandmarks.length > 0) ||
    (Array.isArray(frame?.rightHandLandmarks) && frame.rightHandLandmarks.length > 0)
  )
}

/**
 * Default usability check (AC-5): true unless at least minFraction of the frames in
 * the capture show a detected pose or hand. An empty capture is never usable.
 */
export function hasEnoughDetection(frames, minFraction = MIN_DETECTION_FRACTION) {
  if (!Array.isArray(frames) || !frames.length) return false
  const detected = frames.filter(frameHasDetection).length
  return detected / frames.length >= minFraction
}

export function hasEnoughRecognitionInput(frames, minFraction = MIN_DETECTION_FRACTION) {
  if (!Array.isArray(frames) || !frames.length) return false
  const usable = frames.filter((frame) => {
    const hasPose = Array.isArray(frame?.poseLandmarks) && frame.poseLandmarks.length > 0
    const hasHand = (Array.isArray(frame?.leftHandLandmarks) && frame.leftHandLandmarks.length > 0) ||
      (Array.isArray(frame?.rightHandLandmarks) && frame.rightHandLandmarks.length > 0)
    return hasPose && hasHand
  }).length
  return usable / frames.length >= minFraction
}

export const IDLE = { phase: 'idle' }

/**
 * @param {object} options
 * @param {(frames: Array<{poseLandmarks: any[], leftHandLandmarks: any[], rightHandLandmarks: any[]}>) => Float32Array} options.extractFeatures
 *   Called once per finished, usable capture. Must throw (any error) for a clip it rejects as invalid;
 *   finish() turns that into a retry request rather than propagating the error.
 * @param {(frames: any[]) => boolean} [options.isUsable] AC-5 capture-level usability check, run
 *   before extractFeatures(). Defaults to hasEnoughDetection(). Return false to request a retry.
 * @param {number} [options.minFrames]
 * @param {number} [options.maxFrames]
 * @param {(state: object) => void} [onChange] Called after every phase change.
 */
export function createCaptureSession(
  { extractFeatures, isUsable = hasEnoughDetection, minFrames = MIN_FRAMES, maxFrames = MAX_FRAMES },
  onChange = () => {},
) {
  if (typeof extractFeatures !== 'function') throw new TypeError('extractFeatures is required')
  if (typeof isUsable !== 'function') throw new TypeError('isUsable must be a function')
  if (!(minFrames > 0) || !(maxFrames >= minFrames)) throw new RangeError('invalid minFrames/maxFrames')

  let state = IDLE
  let buffer = []
  let lastTimestamp = -Infinity
  let startedAt = null
  let disposed = false

  function set(next) {
    if (disposed) return
    state = next
    onChange(state)
  }

  // Begins a new capture. Returns false (no-op) if a capture is already open.
  function start() {
    if (disposed || state.phase === 'capturing') return false
    buffer = []
    lastTimestamp = -Infinity
    startedAt = null
    set({ phase: 'capturing', frameCount: 0 })
    return true
  }

  // Appends one landmark result at timestampMs. Ignored outside 'capturing' (late
  // frames can arrive after finish()/reset(); they must not corrupt the next capture).
  // Throws if timestampMs does not strictly increase: the engine's clock is the one
  // place that guarantees this, so a violation here is a bug to surface, not to hide.
  function pushFrame(result, timestampMs) {
    if (disposed || state.phase !== 'capturing') return
    if (!(typeof timestampMs === 'number') || !Number.isFinite(timestampMs) || timestampMs <= lastTimestamp) {
      throw new RangeError('pushFrame requires a strictly increasing finite timestamp')
    }
    lastTimestamp = timestampMs
    if (startedAt === null) startedAt = timestampMs
    buffer.push(result)
    set({ phase: 'capturing', frameCount: buffer.length })
    if (buffer.length >= maxFrames) finish()
  }

  // Ends the capture. Resolves to a retry request (not an error) for too few frames,
  // a clip with too little detection (AC-5), or one extractFeatures rejects; otherwise
  // to the extracted features.
  function finish() {
    if (disposed || state.phase !== 'capturing') return state
    const frameCount = buffer.length
    const durationMs = frameCount > 0 ? lastTimestamp - startedAt : 0
    if (frameCount < minFrames) {
      buffer = []
      set({ phase: 'retry', reason: 'too_short', frameCount })
      return state
    }
    if (!isUsable(buffer)) {
      buffer = []
      set({ phase: 'retry', reason: 'invalid', frameCount })
      return state
    }
    let features
    try {
      features = extractFeatures(buffer)
    } catch {
      buffer = []
      set({ phase: 'retry', reason: 'extraction_failed', frameCount })
      return state
    }
    buffer = []
    set({ phase: 'done', features, frameCount, durationMs })
    return state
  }

  // Abandons the current capture (if any) without producing a result.
  function reset() {
    if (disposed) return
    buffer = []
    set(IDLE)
  }

  function dispose() {
    if (disposed) return
    buffer = []
    disposed = true
  }

  return { start, pushFrame, finish, reset, dispose, getState: () => state }
}
