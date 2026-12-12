import assert from 'node:assert/strict'
import { test } from 'node:test'
import { runBenchmark } from './benchmark.js'
import { medianFps, percentile, runsToMarkdown, summarizeRun, TARGET_FPS } from './stats.js'

// A deterministic camera and landmarker on a fake clock. The camera presents a
// frame every `period` ms. A new frame callback fires at the next presented
// frame after the current time, as requestVideoFrameCallback does.
function simulation({ cameraFps = 30, processingMs = 20, result = {} } = {}) {
  const period = 1000 / cameraFps
  const state = { t: 1000, calls: 0, timestamps: [] }
  const video = {
    currentTime: 0,
    requestVideoFrameCallback(callback) {
      const index = Math.floor(state.t / period) + 1
      state.t = Math.max(state.t, index * period)
      queueMicrotask(() => callback(state.t, { presentedFrames: index }))
    },
  }
  const landmarker = {
    detectForVideo(_video, timestamp) {
      state.calls += 1
      state.timestamps.push(timestamp)
      state.t += typeof processingMs === 'function' ? processingMs(state.calls) : processingMs
      return result
    },
  }
  return { state, video, landmarker, now: () => state.t }
}

test('percentile uses nearest rank and handles an empty list', () => {
  assert.equal(percentile([], 95), null)
  assert.equal(percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 50), 5)
  assert.equal(percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95), 10)
  assert.equal(percentile([7], 95), 7)
})

test('processing FPS is completed frames divided by elapsed time', () => {
  const summary = summarizeRun({ frames: 300, elapsedMs: 20_000, processingMs: [10, 20, 30] })
  assert.equal(summary.processingFps, 15)
  assert.equal(summary.meetsTarget, true)
  assert.equal(summary.targetFps, TARGET_FPS)
  assert.equal(summary.cameraFps, null)
})

test('a run just below the target is reported as not met', () => {
  const summary = summarizeRun({ frames: 299, elapsedMs: 20_000, processingMs: [10] })
  assert.equal(summary.processingFps, 14.95)
  assert.equal(summary.meetsTarget, false)
})

test('zero elapsed time gives 0 FPS instead of a division error', () => {
  const summary = summarizeRun({ frames: 0, elapsedMs: 0, processingMs: [] })
  assert.equal(summary.processingFps, 0)
  assert.equal(summary.meetsTarget, false)
  assert.equal(summary.perFrameMs.median, null)
})

test('a device that keeps up processes every camera frame', async () => {
  const sim = simulation({ cameraFps: 30, processingMs: 20 })
  const run = await runBenchmark({ ...sim, durationMs: 5000, warmupFrames: 10 })
  assert.equal(run.aborted, false)
  assert.ok(Math.abs(run.summary.processingFps - 30) < 0.5, `fps ${run.summary.processingFps}`)
  assert.equal(run.summary.meetsTarget, true)
  assert.equal(run.summary.skippedCameraFrames, 0)
  assert.ok(Math.abs(run.summary.cameraFps - 30) < 0.5)
  assert.equal(run.summary.perFrameMs.median, 20)
})

test('a slow device skips camera frames and misses the target', async () => {
  const sim = simulation({ cameraFps: 30, processingMs: 100 })
  const run = await runBenchmark({ ...sim, durationMs: 5000, warmupFrames: 10 })
  assert.ok(run.summary.processingFps < 11, `fps ${run.summary.processingFps}`)
  assert.equal(run.summary.meetsTarget, false)
  assert.ok(run.summary.skippedCameraFrames > run.summary.processedFrames)
  assert.ok(run.summary.cameraFps > 25)
})

test('warm-up frames are processed but not counted', async () => {
  const sim = simulation({ processingMs: 20 })
  const run = await runBenchmark({ ...sim, durationMs: 1000, warmupFrames: 12 })
  assert.equal(sim.state.calls, 12 + run.summary.processedFrames)
  assert.equal(run.warmupFrames, 12)
})

test('a slow warm-up does not lower the measured FPS', async () => {
  // First 5 frames take 500 ms (model warm-up); the rest take 20 ms.
  const sim = simulation({ processingMs: (call) => (call <= 5 ? 500 : 20) })
  const run = await runBenchmark({ ...sim, durationMs: 4000, warmupFrames: 5 })
  assert.ok(Math.abs(run.summary.processingFps - 30) < 0.5, `fps ${run.summary.processingFps}`)
})

test('timestamps passed to the landmarker are strictly increasing', async () => {
  const sim = simulation({ processingMs: 0 })
  await runBenchmark({ ...sim, durationMs: 300, warmupFrames: 3 })
  for (let i = 1; i < sim.state.timestamps.length; i += 1) {
    assert.ok(sim.state.timestamps[i] > sim.state.timestamps[i - 1])
  }
})

test('landmark group sizes are counted but landmark values are not kept', async () => {
  const hand = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.5, z: 0 }))
  const result = {
    poseLandmarks: [Array.from({ length: 33 }, () => ({ x: 0, y: 0, z: 0 }))],
    faceLandmarks: [Array.from({ length: 478 }, () => ({ x: 0, y: 0, z: 0 }))],
    leftHandLandmarks: [],
    rightHandLandmarks: [hand],
  }
  const sim = simulation({ processingMs: 20, result })
  const run = await runBenchmark({ ...sim, durationMs: 500, warmupFrames: 3 })
  assert.deepEqual(run.landmarkCounts, {
    poseLandmarks: 33,
    faceLandmarks: 478,
    leftHandLandmarks: 0,
    rightHandLandmarks: 21,
  })
  assert.equal(run.framesWithGroup.poseLandmarks, run.summary.processedFrames)
  assert.equal(run.framesWithGroup.leftHandLandmarks, 0)
  assert.equal(JSON.stringify(run).includes('"x"'), false)
})

test('an abort ends the run without throwing', async () => {
  const sim = simulation({ processingMs: 20 })
  const controller = new AbortController()
  const run = await runBenchmark({
    ...sim,
    durationMs: 60_000,
    warmupFrames: 2,
    signal: controller.signal,
    onProgress: ({ phase, frames }) => {
      if (phase === 'measure' && frames >= 5) controller.abort()
    },
  })
  assert.equal(run.aborted, true)
  assert.ok(run.summary.processedFrames >= 5)
})

test('an error from the landmarker rejects the run', async () => {
  const sim = simulation()
  sim.landmarker.detectForVideo = () => {
    throw new Error('inference failed')
  }
  await assert.rejects(runBenchmark({ ...sim, durationMs: 500, warmupFrames: 2 }), /inference failed/)
})

test('the median of repeated runs and the Markdown table', () => {
  const runs = [14.2, 16.8, 15.1].map((fps, i) => ({
    delegate: 'GPU',
    summary: summarizeRun({ frames: fps * 60, elapsedMs: 60_000, processingMs: [10, 20] }),
  }))
  assert.equal(medianFps(runs), 15.1)
  assert.equal(medianFps([]), null)
  const table = runsToMarkdown(runs)
  assert.match(table, /\| 1 \| GPU \| 852 \| 60 \| 14.2 \| n\/a \|/)
  assert.match(table, /not met/)
  assert.match(table, /met \|$/m)
})
