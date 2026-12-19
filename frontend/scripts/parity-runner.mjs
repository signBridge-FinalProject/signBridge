// SB-84: JavaScript side of the Python-browser parity check.
//
// Reads one JSON batch from stdin, runs the real app modules on it and writes one JSON
// result to stdout. It only converts the transport format into the HolisticLandmarker
// frame format; every feature, scaling, logit, softmax and capture rule comes from the
// imported app modules. Driven by ml/eval/check_browser_parity.py.
//
// JSON has no NaN or Infinity, so numbers that are not finite arrive as the strings
// "NaN", "Infinity" and "-Infinity" and are turned back into real numbers here.
//
// PARITY_FEATURES_MODULE replaces features.js with another file. Only the pytest
// mutation tests set it; the parity check refuses to run when it is set and confirms
// the path and git blob hash reported below.
import { createHash } from 'node:crypto'
import { readFileSync, realpathSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { createCaptureSession, hasEnoughRecognitionInput } from '../src/recognition/captureSession.js'
import { predict, validateModel } from '../src/recognition/inference.js'

const featuresPath = realpathSync(process.env.PARITY_FEATURES_MODULE ||
  fileURLToPath(new URL('../src/recognition/features.js', import.meta.url)))
const { extractFeatures } = await import(pathToFileURL(featuresPath).href)

// Git blob hash of the file with CRLF normalised to LF, so a Windows checkout with
// core.autocrlf reports the same hash as the committed blob.
function gitBlob(path) {
  const bytes = Buffer.from(readFileSync(path, 'latin1').replaceAll('\r\n', '\n'), 'latin1')
  return createHash('sha1').update(`blob ${bytes.length}\0`).update(bytes).digest('hex')
}

const MARKERS = { NaN, Infinity, '-Infinity': -Infinity }

function decode(value) {
  if (typeof value === 'string' && Object.hasOwn(MARKERS, value)) return MARKERS[value]
  return value
}

// Flat [x, y, (z), (visibility), x, y, ...] -> [{x, y, ...}, ...].
function points(flat, fields) {
  const out = []
  for (let i = 0; i < flat.length; i += fields.length) {
    const point = {}
    fields.forEach((name, k) => { point[name] = decode(flat[i + k]) })
    out.push(point)
  }
  return out
}

function frames(input, extra) {
  const pose = extra ? ['x', 'y', 'z', 'visibility'] : ['x', 'y']
  const hand = extra ? ['x', 'y', 'z'] : ['x', 'y']
  return input.map((f) => {
    const frame = {
      poseLandmarks: f.pose ? [points(f.pose, pose)] : [],
      leftHandLandmarks: f.left ? [points(f.left, hand)] : [],
      rightHandLandmarks: f.right ? [points(f.right, hand)] : [],
    }
    if (f.face) frame.faceLandmarks = [points(f.face, ['x', 'y', 'z'])]
    return frame
  })
}

function failure(error) {
  return { ok: false, error: `${error?.name ?? 'Error'}: ${error?.message ?? String(error)}` }
}

function prediction(model, features, withScaled) {
  const r = predict(model, features)
  const out = { classId: r.classId, predictedIndex: r.predictedIndex, logits: Array.from(r.logits), scores: r.scores }
  if (withScaled) out.scaled = Array.from(r.scaled)
  return out
}

function runFeatures(c, model) {
  let features
  try {
    features = extractFeatures(frames(c.frames, c.extra))
  } catch (error) {
    return failure(error)
  }
  const out = { ok: true, length: features.length, features: Array.from(features) }
  if (model) {
    try {
      out.prediction = prediction(model, features, false)
    } catch (error) {
      out.prediction = failure(error)
    }
  }
  return out
}

function runPredict(c, model) {
  try {
    return { ok: true, ...prediction(model, c.features.map(decode), true) }
  } catch (error) {
    return failure(error)
  }
}

// The capture path CapturePanel.jsx uses: real extractFeatures + hasEnoughRecognitionInput.
function runCapture(c) {
  const input = frames(c.frames, false)
  const session = createCaptureSession({ extractFeatures, isUsable: hasEnoughRecognitionInput })
  session.start()
  input.forEach((frame, i) => session.pushFrame(frame, i * 66))
  const state = session.finish()
  const out = { ok: true, phase: state.phase, reason: state.reason ?? null, frameCount: state.frameCount }
  if (state.phase === 'done') {
    const direct = extractFeatures(input.slice(0, state.frameCount))
    const got = state.features
    out.length = got.length
    out.directEqual = got.length === direct.length && got.every((v, i) => Object.is(v, direct[i]))
  }
  return out
}

function runDecode(c) {
  return {
    ok: true,
    kinds: c.values.map(decode).map((v) => (typeof v !== 'number' ? typeof v
      : Number.isNaN(v) ? 'nan' : v === Infinity ? '+inf' : v === -Infinity ? '-inf' : 'finite')),
  }
}

const OPS = { features: runFeatures, predict: runPredict, capture: runCapture, decode: runDecode }

const batch = JSON.parse(readFileSync(0, 'utf8'))
const model = batch.model ? validateModel(batch.model) : null
const results = batch.cases.map((c) => {
  const op = OPS[c.op]
  if (!op) return { id: c.id, ...failure(new Error(`unknown op ${c.op}`)) }
  return { id: c.id, ...op(c, model) }
})
process.stdout.write(JSON.stringify({
  module: { path: featuresPath, blob: gitBlob(featuresPath) },
  node: process.version,
  results,
}))
