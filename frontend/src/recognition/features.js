const STEPS = 16
const WIDTH = 98
const LEFT = 12
const RIGHT = 54
const LEFT_PRESENT = 96
const RIGHT_PRESENT = 97

// Tasks returns separate lists per group. Never infer presence from coordinate values.
function finiteCoordinate(value) {
  return Number.isFinite(value) && Number.isFinite(Math.fround(value))
}

function validateGroup(frame, key, count) {
  const lists = frame?.[key]
  if (!Array.isArray(lists) || lists.length > 1) throw new TypeError(`Invalid ${key} list`)
  if (!lists.length) return
  const points = lists[0]
  if (!Array.isArray(points) || (points.length !== count && !(key === 'faceLandmarks' && points.length === 478))) {
    throw new TypeError(`Invalid ${key} size`)
  }
  for (const point of points) {
    if (!finiteCoordinate(point?.x) || !finiteCoordinate(point?.y) ||
        (point.z !== undefined && !finiteCoordinate(point.z)) ||
        (point.visibility !== undefined && !finiteCoordinate(point.visibility))) {
      throw new TypeError(`Invalid ${key} coordinates`)
    }
  }
}

function median(values) {
  values.sort((a, b) => a - b)
  const mid = Math.floor(values.length / 2)
  return values.length % 2 ? values[mid] : Math.fround((values[mid - 1] + values[mid]) / 2)
}

function shoulderTransform(frames) {
  const xs = [], ys = [], widths = []
  for (const { poseLandmarks } of frames) {
    const pose = poseLandmarks[0]
    if (!pose) continue
    const a = pose[11], b = pose[12]
    // Match the float32 inputs and intermediate rounding of the training baseline.
    const ax = Math.fround(a.x), ay = Math.fround(a.y)
    const bx = Math.fround(b.x), by = Math.fround(b.y)
    xs.push(Math.fround((ax + bx) / 2))
    ys.push(Math.fround((ay + by) / 2))
    const dx = Math.fround(ax - bx), dy = Math.fround(ay - by)
    const squared = Math.fround(Math.fround(dx * dx) + Math.fround(dy * dy))
    widths.push(Math.fround(Math.sqrt(squared)))
  }
  if (!widths.length) return { x: 0.5, y: 0.5, scale: 1 }
  const width = median(widths)
  return { x: median(xs), y: median(ys), scale: width < 1e-6 || !Number.isFinite(width) ? 1 : width }
}

function normalise(frame, centre) {
  const row = new Float32Array(WIDTH)
  function write(points, offset) {
    for (const { x, y } of points) {
      row[offset++] = Math.fround(Math.fround(x) - centre.x) / centre.scale
      row[offset++] = Math.fround(Math.fround(y) - centre.y) / centre.scale
    }
  }
  const pose = frame.poseLandmarks[0]
  const left = frame.leftHandLandmarks[0]
  const right = frame.rightHandLandmarks[0]
  if (pose) write(pose.slice(11, 17), 0)
  if (left) write(left, LEFT)
  if (right) write(right, RIGHT)
  row[LEFT_PRESENT] = left ? 1 : 0
  row[RIGHT_PRESENT] = right ? 1 : 0
  return row
}

function fillHandGaps(rows, offset, flag) {
  let previous = -1
  for (let i = 0; i < rows.length; i++) {
    if (!rows[i][flag]) continue
    const gap = i - previous - 1
    if (previous >= 0 && gap > 0 && gap <= 5) {
      for (let k = 1; k <= gap; k++) {
        const w = k / (gap + 1)
        const row = rows[previous + k]
        for (let j = offset; j < offset + 42; j++) {
          row[j] = (1 - w) * rows[previous][j] + w * rows[i][j]
        }
        row[flag] = 1
      }
    }
    previous = i
  }
}

// Match train_baseline.resample, including fractional hand presence.
function resample(rows) {
  const result = new Float32Array(STEPS * WIDTH)
  for (let step = 0; step < STEPS; step++) {
    const position = step === STEPS - 1 ? rows.length - 1 : step * ((rows.length - 1) / (STEPS - 1))
    const lo = Math.floor(position)
    const hi = Math.min(lo + 1, rows.length - 1)
    const w = position - lo
    for (let j = 0; j < WIDTH; j++) {
      result[step * WIDTH + j] = (1 - w) * rows[lo][j] + w * rows[hi][j]
    }
  }
  return result
}

/** Convert one chronological clip of HolisticLandmarker results to SB-72 model input. */
export function extractFeatures(frames) {
  if (!Array.isArray(frames) || !frames.length) throw new TypeError('Expected a non-empty clip')
  for (const frame of frames) {
    validateGroup(frame, 'poseLandmarks', 33)
    // SB-72 §8: validate supplied values even when the model ignores them.
    if (frame.faceLandmarks !== undefined) validateGroup(frame, 'faceLandmarks', 468)
    validateGroup(frame, 'leftHandLandmarks', 21)
    validateGroup(frame, 'rightHandLandmarks', 21)
  }
  const centre = shoulderTransform(frames)
  const rows = frames.map(frame => normalise(frame, centre))
  fillHandGaps(rows, LEFT, LEFT_PRESENT)
  fillHandGaps(rows, RIGHT, RIGHT_PRESENT)
  const features = resample(rows)
  if (!features.every(Number.isFinite)) throw new RangeError('Non-finite clip features')
  return features
}
