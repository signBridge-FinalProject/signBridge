import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import { createSignToVoiceSession } from '../signToVoiceSession.js'
import { createCaptureSession, hasEnoughRecognitionInput, MIN_FRAMES } from './captureSession.js'
import { extractFeatures } from './features.js'
import { test } from 'node:test'
import {
  CLASS_IDS,
  CLASS_LABELS,
  FEATURE_COUNT,
  loadModelFile,
  MODEL_SHA256,
  predict,
  validateModel,
} from './inference.js'

function fixtureModel() {
  const coef = CLASS_IDS.map(() => Array(FEATURE_COUNT).fill(0))
  coef[0][0] = 1
  coef[1][1] = 1
  coef[2][2] = 1
  return {
    schema: 'signbridge-lr-runtime/1',
    model_version: 'sb64-all365-v1',
    classes: [...CLASS_IDS],
    labels: [...CLASS_LABELS],
    feature_count: FEATURE_COUNT,
    scaler_mean: Array(FEATURE_COUNT).fill(0),
    scaler_scale: Array(FEATURE_COUNT).fill(1),
    coef,
    intercept: [0, 0, 0],
  }
}

test('captured features produce a single editable transfer per pilot prediction', () => {
  const flow = createSignToVoiceSession()
  const capture = createCaptureSession({ extractFeatures, isUsable: hasEnoughRecognitionInput }, () => {})
  const points = n => [Array.from({ length: n }, () => ({ x: 0, y: 0 }))]
  const frame = { poseLandmarks: points(33), leftHandLandmarks: points(21), rightHandLandmarks: [] }
  frame.poseLandmarks[0][12].x = 1
  const model = fixtureModel()
  for (const [index, word] of ['Doktor', 'Hastane', 'Yardım'].entries()) {
    capture.start()
    for (let i = 0; i < MIN_FRAMES; i++) capture.pushFrame(frame, i * 60)
    model.coef[index][96] = 10 // Synthetic weight on the left-hand presence flag.
    const result = predict(model, capture.finish().features)
    model.coef[index][96] = 0
    assert.equal(flow.accept(result), true)
    const original = flow.getState()
    assert.equal(original.recognized, word)
    assert.equal(flow.accept(result), false)
    assert.deepEqual(flow.getState(), original)
    flow.invalidate()
  }
})

test('validates the handed-over model contract and parameter dimensions', () => {
  assert.equal(validateModel(fixtureModel()).feature_count, FEATURE_COUNT)
})

test('rejects wrong class order, dimensions, non-finite values and non-positive scales', () => {
  const wrongOrder = fixtureModel()
  wrongOrder.classes.reverse()
  assert.throws(() => validateModel(wrongOrder), /class order/)

  const wrongDimensions = fixtureModel()
  wrongDimensions.coef[0].pop()
  assert.throws(() => validateModel(wrongDimensions), /parameters/)

  const nonFinite = fixtureModel()
  nonFinite.scaler_mean[3] = Infinity
  assert.throws(() => validateModel(nonFinite), /parameters/)

  const zeroScale = fixtureModel()
  zeroScale.scaler_scale[4] = 0
  assert.throws(() => validateModel(zeroScale), /parameters/)
})

test('computes standardized logits, stable softmax scores, and the documented class', () => {
  const model = fixtureModel()
  model.scaler_mean[0] = 1
  model.scaler_scale[0] = 2
  const features = new Float32Array(FEATURE_COUNT)
  features[0] = 5
  const result = predict(model, features)

  assert.equal(result.classId, 52)
  assert.equal(result.label, 'DOKTOR')
  assert.equal(result.logits[0], 2)
  assert.ok(Math.abs(result.scores.reduce((sum, score) => sum + score, 0) - 1) < 1e-15)
})

test('rejects blank, wrong-length and non-finite feature vectors', () => {
  const model = fixtureModel()
  assert.throws(() => predict(model, []), /Expected 1568/)
  assert.throws(() => predict(model, new Float32Array(FEATURE_COUNT - 1)), /Expected 1568/)
  const invalid = new Float64Array(FEATURE_COUNT)
  invalid[0] = NaN
  assert.throws(() => predict(model, invalid), /Expected 1568/)
})

test('matches all private SB-83 parity vectors when SB74_HANDOVER_DIR is provided', {
  skip: !process.env.SB74_HANDOVER_DIR,
}, async (t) => {
  const handoverDir = process.env.SB74_HANDOVER_DIR
  const modelPath = join(handoverDir, 'runtime-model-sb64-all365-v1.json')
  const vectorsPath = join(handoverDir, 'parity-vectors-sb64-all365-v1.json')
  const modelBytes = await readFile(modelPath)
  const vectorBytes = await readFile(vectorsPath)
  assert.equal(createHash('sha256').update(modelBytes).digest('hex'), MODEL_SHA256)
  assert.equal(createHash('sha256').update(vectorBytes).digest('hex'), 'f0ac2b92ba7c52ab5cdec74c4d90c86a773af303abd38632b72dd0ff0128343f')

  const model = await loadModelFile(new Blob([modelBytes]))
  const vectors = JSON.parse(vectorBytes)
  assert.equal(vectors.schema, 'signbridge-lr-parity/1')
  assert.equal(vectors.model_version, model.model_version)
  assert.equal(vectors.runtime_model_sha256, MODEL_SHA256)

  let maxScaledDelta = 0
  let maxLogitDelta = 0
  let maxScoreDelta = 0
  let exactClasses = 0
  for (const vector of vectors.cases) {
    const result = predict(model, vector.features)
    for (let index = 0; index < FEATURE_COUNT; index++) {
      const delta = Math.abs(result.scaled[index] - vector.scaled[index])
      maxScaledDelta = Math.max(maxScaledDelta, delta)
      assert.ok(delta <= 1e-9, `${vector.case}: scaled[${index}]`)
    }
    for (let index = 0; index < CLASS_IDS.length; index++) {
      const logitDelta = Math.abs(result.logits[index] - vector.logits[index])
      const scoreDelta = Math.abs(result.scores[index] - vector.scores[index])
      maxLogitDelta = Math.max(maxLogitDelta, logitDelta)
      maxScoreDelta = Math.max(maxScoreDelta, scoreDelta)
      assert.ok(logitDelta <= 1e-9, `${vector.case}: logits[${index}]`)
      assert.ok(scoreDelta <= 1e-9, `${vector.case}: scores[${index}]`)
    }
    assert.equal(result.classId, vector.predicted_class, `${vector.case}: predicted class`)
    if (vector.source === 'fabricated') assert.ok(CLASS_IDS.includes(result.classId), `${vector.case}: closed-set class`)
    exactClasses++
  }
  t.diagnostic(`SB-83 aggregate parity: ${exactClasses}/${vectors.cases.length} classes exact; max absolute deltas scaled=${maxScaledDelta}, logits=${maxLogitDelta}, scores=${maxScoreDelta}`)
})

test('loads only the checksummed runtime model JSON', async () => {
  const blob = new Blob([JSON.stringify(fixtureModel())])
  const digest = Uint8Array.from(Buffer.from(MODEL_SHA256, 'hex')).buffer
  const validCrypto = { subtle: { digest: async () => digest } }
  const loaded = await loadModelFile(blob, validCrypto)
  assert.equal(loaded.model_version, 'sb64-all365-v1')

  const invalidCrypto = { subtle: { digest: async () => new Uint8Array(32).buffer } }
  await assert.rejects(loadModelFile(blob, invalidCrypto), /checksum/)
})
