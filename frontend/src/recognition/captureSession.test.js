import assert from 'node:assert/strict'
import { test } from 'node:test'
import { extractFeatures as extractClip } from './features.js'
import { createCaptureSession, hasEnoughDetection, hasEnoughRecognitionInput, MIN_FRAMES, MAX_FRAMES } from './captureSession.js'

// By default this frame carries a detected pose, like a real capture of a person
// signing (frameHasDetection()/hasEnoughDetection() look at presence, not content).
// Pass { detected: false } for AC-5 tests of an empty/off-camera clip.
function frame(i = 0, { detected = true } = {}) {
  return {
    poseLandmarks: detected ? [[]] : [],
    leftHandLandmarks: [],
    rightHandLandmarks: [],
    i,
  }
}

function stubExtractor(result = new Float32Array(4)) {
  const calls = []
  const fn = (frames) => { calls.push(frames); return result }
  fn.calls = calls
  return fn
}

test('a capture with enough frames finishes with the extracted features', () => {
  const changes = []
  const extractFeatures = stubExtractor()
  const session = createCaptureSession({ extractFeatures, minFrames: 3, maxFrames: 10 }, (s) => changes.push(s))
  assert.equal(session.start(), true)
  session.pushFrame(frame(0), 10)
  session.pushFrame(frame(1), 20)
  session.pushFrame(frame(2), 30)
  const state = session.finish()
  assert.equal(state.phase, 'done')
  assert.equal(state.frameCount, 3)
  assert.equal(state.durationMs, 20)
  assert.equal(state.features.length, 4)
  assert.equal(extractFeatures.calls.length, 1)
  assert.equal(extractFeatures.calls[0].length, 3)
  assert.equal(changes.at(-1).phase, 'done')
})

test('finishing with fewer than minFrames requests a retry and does not call extractFeatures', () => {
  const extractFeatures = stubExtractor()
  const session = createCaptureSession({ extractFeatures, minFrames: 5 }, () => {})
  session.start()
  session.pushFrame(frame(), 1)
  session.pushFrame(frame(), 2)
  const state = session.finish()
  assert.equal(state.phase, 'retry')
  assert.equal(state.reason, 'too_short')
  assert.equal(state.frameCount, 2)
  assert.equal(extractFeatures.calls.length, 0)
})

test('invalid face data requests a processing retry and the next valid clip succeeds', () => {
  const group = n => [Array.from({ length: n }, () => ({ x: 0, y: 0 }))]
  const input = { ...frame(), poseLandmarks: group(33), leftHandLandmarks: group(21), faceLandmarks: group(478) }
  const session = createCaptureSession({ extractFeatures: extractClip, minFrames: 1 }, () => {})
  input.faceLandmarks[0][0].x = NaN
  session.start()
  session.pushFrame(input, 1)
  const state = session.finish()
  assert.equal(state.phase, 'retry')
  assert.equal(state.reason, 'extraction_failed')
  input.faceLandmarks[0][0].x = 0
  session.start()
  session.pushFrame(input, 2)
  assert.equal(session.finish().phase, 'done')
})

test('a retry clears the buffer so the next capture starts empty', () => {
  const calls = []
  const extractFeatures = (frames) => { calls.push(frames.length); return new Float32Array(1) }
  const session = createCaptureSession({ extractFeatures, minFrames: 2 }, () => {})
  session.start()
  session.pushFrame(frame(), 1) // too short on its own
  session.finish()
  session.start()
  session.pushFrame(frame(), 1)
  session.pushFrame(frame(), 2)
  session.finish()
  assert.deepEqual(calls, [2]) // only the second, valid capture reached the extractor
})

test('pushFrame requires a strictly increasing timestamp', () => {
  const session = createCaptureSession({ extractFeatures: stubExtractor() }, () => {})
  session.start()
  session.pushFrame(frame(), 10)
  assert.throws(() => session.pushFrame(frame(), 10), RangeError)
  assert.throws(() => session.pushFrame(frame(), 9), RangeError)
  assert.throws(() => session.pushFrame(frame(), NaN), RangeError)
})

test('pushFrame is ignored outside a capture (idle, retry, or done)', () => {
  const extractFeatures = stubExtractor()
  const session = createCaptureSession({ extractFeatures, minFrames: 1 }, () => {})
  assert.doesNotThrow(() => session.pushFrame(frame(), 1)) // idle: ignored
  assert.equal(session.getState().phase, 'idle')
  session.start()
  session.pushFrame(frame(), 1)
  session.finish() // -> done
  assert.doesNotThrow(() => session.pushFrame(frame(), 2)) // a late frame after finish
  assert.equal(session.getState().phase, 'done') // state is unaffected
})

test('start() is a no-op while already capturing, so an open buffer is never silently replaced', () => {
  const extractFeatures = stubExtractor()
  const session = createCaptureSession({ extractFeatures, minFrames: 1 }, () => {})
  session.start()
  session.pushFrame(frame(), 1)
  assert.equal(session.start(), false)
  const state = session.finish()
  assert.equal(state.frameCount, 1) // the frame pushed before the second start() call survived
})

test('reaching maxFrames finishes the capture automatically, bounding the buffer', () => {
  const extractFeatures = stubExtractor()
  const session = createCaptureSession({ extractFeatures, minFrames: 1, maxFrames: 3 }, () => {})
  session.start()
  session.pushFrame(frame(), 1)
  session.pushFrame(frame(), 2)
  session.pushFrame(frame(), 3) // hits maxFrames
  assert.equal(session.getState().phase, 'done')
  assert.equal(session.getState().frameCount, 3)
  assert.equal(session.getState().phase, 'done')
})

test('reset() discards an open capture without producing a result', () => {
  const extractFeatures = stubExtractor()
  const session = createCaptureSession({ extractFeatures, minFrames: 1 }, () => {})
  session.start()
  session.pushFrame(frame(), 1)
  session.reset()
  assert.equal(session.getState().phase, 'idle')
  assert.equal(extractFeatures.calls?.length ?? 0, 0)
  assert.equal(session.start(), true) // ready for a fresh capture
})

test('dispose() stops further state changes', () => {
  const changes = []
  const session = createCaptureSession({ extractFeatures: stubExtractor() }, (s) => changes.push(s))
  session.start()
  session.dispose()
  const before = changes.length
  session.pushFrame(frame(), 1)
  session.finish()
  session.reset()
  assert.equal(changes.length, before)
})

test('default bounds are sane: min is positive and max is not smaller than min', () => {
  assert.ok(MIN_FRAMES > 0)
  assert.ok(MAX_FRAMES >= MIN_FRAMES)
})

test('constructing without an extractFeatures function fails fast', () => {
  assert.throws(() => createCaptureSession({}), TypeError)
})

test('an invalid minFrames/maxFrames combination fails fast', () => {
  assert.throws(() => createCaptureSession({ extractFeatures: stubExtractor(), minFrames: 0 }), RangeError)
  assert.throws(() => createCaptureSession({ extractFeatures: stubExtractor(), minFrames: 10, maxFrames: 5 }), RangeError)
})

test('an isUsable that is not a function fails fast', () => {
  assert.throws(() => createCaptureSession({ extractFeatures: stubExtractor(), isUsable: 'nope' }), TypeError)
})

// AC-5: features.js intentionally does not throw for missing pose/hand detections
// (SB-72's own fallback), so the session-level usability check is what must catch a
// clip where nothing was ever detected, before extractFeatures() is even called.
test('a capture with no detected pose or hand requests a retry and never reaches extractFeatures (AC-5)', () => {
  const extractFeatures = stubExtractor()
  const session = createCaptureSession({ extractFeatures, minFrames: 3 }, () => {})
  session.start()
  session.pushFrame(frame(0, { detected: false }), 10)
  session.pushFrame(frame(1, { detected: false }), 20)
  session.pushFrame(frame(2, { detected: false }), 30)
  const state = session.finish()
  assert.equal(state.phase, 'retry')
  assert.equal(state.reason, 'invalid')
  assert.equal(extractFeatures.calls.length, 0)
})

test('a capture where at least half the frames show detection is still usable (AC-5)', () => {
  const extractFeatures = stubExtractor()
  const session = createCaptureSession({ extractFeatures, minFrames: 2 }, () => {})
  session.start()
  session.pushFrame(frame(0, { detected: true }), 10)
  session.pushFrame(frame(1, { detected: false }), 20)
  const state = session.finish()
  assert.equal(state.phase, 'done')
  assert.equal(extractFeatures.calls.length, 1)
})

test('hasEnoughDetection is false for an empty clip and for one below the default fraction', () => {
  assert.equal(hasEnoughDetection([]), false)
  assert.equal(hasEnoughDetection([frame(0, { detected: false }), frame(1, { detected: false }), frame(2, { detected: true })]), false)
  assert.equal(hasEnoughDetection([frame(0, { detected: true }), frame(1, { detected: false })]), true)
})

test('recognition requires pose and at least one hand in enough frames', () => {
  const both = (detected = true) => ({
    poseLandmarks: detected ? [[]] : [],
    leftHandLandmarks: detected ? [[]] : [],
    rightHandLandmarks: [],
  })
  const poseOnly = { poseLandmarks: [[]], leftHandLandmarks: [], rightHandLandmarks: [] }
  const handOnly = { poseLandmarks: [], leftHandLandmarks: [[]], rightHandLandmarks: [] }

  assert.equal(hasEnoughRecognitionInput([]), false)
  assert.equal(hasEnoughRecognitionInput([poseOnly, poseOnly]), false)
  assert.equal(hasEnoughRecognitionInput([handOnly, handOnly]), false)
  assert.equal(hasEnoughRecognitionInput([both(), both(), both(false), both(false)]), true)
  assert.equal(hasEnoughRecognitionInput([both(), both(false), both(false), both(false)]), false)
})

test('a custom isUsable overrides the default detection check', () => {
  const extractFeatures = stubExtractor()
  const calls = []
  const isUsable = (frames) => { calls.push(frames.length); return false }
  const session = createCaptureSession({ extractFeatures, isUsable, minFrames: 1 }, () => {})
  session.start()
  session.pushFrame(frame(0, { detected: true }), 10)
  const state = session.finish()
  assert.equal(state.phase, 'retry')
  assert.equal(state.reason, 'invalid')
  assert.deepEqual(calls, [1])
  assert.equal(extractFeatures.calls.length, 0)
})
