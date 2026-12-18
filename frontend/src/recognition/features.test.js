import assert from 'node:assert/strict'
import { test } from 'node:test'
import { extractFeatures } from './features.js'

function group(count, x, y) {
  return [Array.from({ length: count }, () => ({ x, y }))]
}

function frame(poseLandmarks = [], leftHandLandmarks = [], rightHandLandmarks = []) {
  return { poseLandmarks, leftHandLandmarks, rightHandLandmarks }
}

test('rejects non-finite fields even outside the feature vector (SB-84 group F)', () => {
  const input = frame(group(33, 0, 0), group(21, 0, 0))
  const expected = extractFeatures([input])
  for (const size of [468, 478]) {
    input.faceLandmarks = group(size, 0, 0)
    assert.deepEqual(extractFeatures([input]), expected)
    input.faceLandmarks[0][5].x = NaN
    assert.throws(() => extractFeatures([input]), /faceLandmarks/)
  }
  delete input.faceLandmarks
  for (const [key, field, value] of [
    ['poseLandmarks', 'z', NaN],
    ['poseLandmarks', 'visibility', Infinity],
    ['leftHandLandmarks', 'z', -Infinity],
  ]) {
    input[key][0][0][field] = value
    assert.throws(() => extractFeatures([input]), new RegExp(key))
    delete input[key][0][0][field]
  }
})

test('one frame repeats the ordered arm, hand and presence values for all 16 steps', () => {
  const pose = group(33, 0, 0)
  pose[0][11] = { x: 1, y: 3 }
  pose[0][12] = { x: 3, y: 3 }
  pose[0][13] = { x: 4, y: 7 }
  const left = group(21, 2, 3)
  left[0][20] = { x: 8, y: 11 }
  const result = extractFeatures([frame(pose, left, group(21, 12, 15))])
  assert.ok(result instanceof Float32Array)
  assert.equal(result.length, 1568)
  const expected = [
    -0.5, 0, 0.5, 0, 1, 2, -1, -1.5, -1, -1.5, -1, -1.5,
    ...Array(40).fill(0), 3, 4, ...Array(21).fill([5, 6]).flat(), 1, 1,
  ]
  for (let i = 0; i < 16; i++) {
    assert.deepEqual([...result.slice(i * 98, (i + 1) * 98)], expected)
  }
})

test('fills five interior missing frames independently, leaving six and edge gaps absent', () => {
  const frames = Array.from({ length: 16 }, () => frame())
  frames[1] = frame([], group(21, 1.5, 2.5), group(21, 4, 4))
  frames[7] = frame([], group(21, 7.5, 14.5))
  frames[8] = frame([], [], group(21, 8, 8))
  const values = extractFeatures(frames)
  for (let i = 0; i < 16; i++) {
    const row = values.subarray(i * 98, (i + 1) * 98)
    const present = i >= 1 && i <= 7
    assert.equal(row[96], Number(present))
    assert.equal(row[12], present ? i : 0)
    assert.equal(row[53], present ? 2 * i : 0)
    assert.equal(row[97], Number(i === 1 || i === 8))
    assert.equal(row[54], i === 1 ? 3.5 : i === 8 ? 7.5 : 0)
  }
})

test('uses clip medians over detected poses only, even for a hand with no pose', () => {
  const poses = [2, 4, 100].map(width => {
    const pose = group(33, 0, 0)
    pose[0][12] = { x: 0, y: width }
    return frame(pose)
  })
  const result = extractFeatures([...poses, frame([], [], group(21, 4, 10))])
  const last = result.slice(-98)
  assert.deepEqual([...last.slice(0, 12)], Array(12).fill(0))
  assert.deepEqual([...last.slice(54, 56)], [1, 2])
  assert.deepEqual([...last.slice(96)], [0, 1])
  assert.equal(result[1], -0.5)
})

test('near-zero shoulder distance retains the centre and uses unit scale', () => {
  const pose = group(33, 0.25, 0.75)
  pose[0][12].x += 1e-7
  const result = extractFeatures([frame(pose, group(21, 0.25, 1))])
  assert.equal(result[13], 0.25)
})

test('linearly resamples coordinates and flags with both endpoints included', () => {
  const result = extractFeatures([frame([], [], group(21, 3.5, 2)), frame()])
  assert.equal(result[54], 3)
  assert.equal(result[5 * 98 + 54], 2)
  assert.equal(result[5 * 98 + 97], Math.fround(2 / 3))
  assert.equal(result.at(-1), 0)
  assert.equal(result.at(-44), 0)
})

test('rejects empty clips, malformed groups and non-finite coordinates', () => {
  assert.throws(() => extractFeatures([]), /clip/i)
  assert.throws(() => extractFeatures([frame(group(32, 0, 0))]), /poseLandmarks/)
  assert.throws(() => extractFeatures([frame([], group(20, 0, 0))]), /leftHandLandmarks/)
  assert.throws(() => extractFeatures([frame([], [], group(21, NaN, 0))]), /rightHandLandmarks/)
  assert.throws(() => extractFeatures([frame(group(33, 0, Infinity))]), /poseLandmarks/)
})
