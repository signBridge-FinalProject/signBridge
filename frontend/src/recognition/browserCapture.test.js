import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createFallbackFrameGate } from './browserCapture.js'

// browserCapture.js as a whole needs a real camera/video element and a real
// HolisticLandmarker, so it is not unit-tested directly (see the module's own doc
// note, and docs/frontend/SB-85_Capture.md section 4/6). createFallbackFrameGate() is
// the one piece of its requestAnimationFrame fallback path that is pure logic — "is
// this tick a new decoded video frame" — so it is extracted and tested here on its
// own (a review finding: without requestVideoFrameCallback, repeated callbacks for one
// un-advanced video frame must count only once).

test('the first tick is always a new frame', () => {
  const gate = createFallbackFrameGate()
  assert.equal(gate.isNewFrame(0), true)
})

test('repeated callbacks for an un-advanced video frame count only once', () => {
  const gate = createFallbackFrameGate()
  assert.equal(gate.isNewFrame(1.2), true)
  assert.equal(gate.isNewFrame(1.2), false)
  assert.equal(gate.isNewFrame(1.2), false)
  assert.equal(gate.isNewFrame(1.2), false)
})

test('a later, different currentTime is accepted as a new frame again', () => {
  const gate = createFallbackFrameGate()
  assert.equal(gate.isNewFrame(1.2), true)
  assert.equal(gate.isNewFrame(1.2), false)
  assert.equal(gate.isNewFrame(1.233), true) // ~1/30s later, a plausible next decoded frame
  assert.equal(gate.isNewFrame(1.233), false)
  assert.equal(gate.isNewFrame(1.266), true)
})

test('a video that never advances (paused, or stalled before the first frame) never counts', () => {
  const gate = createFallbackFrameGate()
  assert.equal(gate.isNewFrame(0), true) // frame 0 itself still counts once
  for (let i = 0; i < 10; i++) assert.equal(gate.isNewFrame(0), false)
})

test('two independent gates do not share state', () => {
  const a = createFallbackFrameGate()
  const b = createFallbackFrameGate()
  assert.equal(a.isNewFrame(5), true)
  assert.equal(b.isNewFrame(5), true) // a fresh gate, so this also counts as new
  assert.equal(a.isNewFrame(5), false)
  assert.equal(b.isNewFrame(5), false)
})
