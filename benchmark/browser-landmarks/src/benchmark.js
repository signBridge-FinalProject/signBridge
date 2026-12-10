import { summarizeRun } from './stats.js'

const GROUPS = ['poseLandmarks', 'faceLandmarks', 'leftHandLandmarks', 'rightHandLandmarks']

function groupSizes(result) {
  const sizes = {}
  for (const group of GROUPS) {
    sizes[group] = result?.[group]?.[0]?.length ?? 0
  }
  return sizes
}

/**
 * Runs one benchmark pass on a playing camera <video>.
 *
 * - The first `warmupFrames` processed frames are discarded.
 * - Measurement starts when the last warm-up frame has finished and ends after
 *   the first frame that completes at or beyond `durationMs`.
 * - A new camera frame is requested only after processing the previous one, so
 *   a slow device skips camera frames instead of queueing them. The skipped
 *   frames are reported from the browser's presented-frame counter.
 * - Landmark values are only counted, never stored. Camera frames are not
 *   copied, drawn or saved.
 *
 * `landmarker` needs `detectForVideo(video, timestampMs)`. `now` and the
 * scheduling come from the video element, so tests can supply a fake clock.
 */
export function runBenchmark({
  landmarker,
  video,
  durationMs = 60_000,
  warmupFrames = 30,
  now = () => performance.now(),
  onProgress = () => {},
  signal,
}) {
  return new Promise((resolve, reject) => {
    let warmedUp = 0
    let measuring = false
    let startedAt = 0
    let lastDoneAt = 0
    let lastTimestamp = -1
    let startPresented = null
    let endPresented = null
    let sampleSizes = null
    const processingMs = []
    const detected = Object.fromEntries(GROUPS.map((group) => [group, 0]))

    const useCallback = typeof video.requestVideoFrameCallback === 'function'
    let lastVideoTime = -1

    function schedule() {
      if (useCallback) {
        video.requestVideoFrameCallback(onFrame)
      } else {
        requestAnimationFrame(pollFrame)
      }
    }

    function pollFrame() {
      if (video.currentTime !== lastVideoTime) {
        lastVideoTime = video.currentTime
        onFrame(now(), {})
      } else {
        schedule()
      }
    }

    function finish(aborted) {
      const elapsedMs = lastDoneAt - startedAt
      const cameraFrames =
        startPresented !== null && endPresented !== null ? endPresented - startPresented : null
      resolve({
        aborted,
        summary: summarizeRun({ frames: processingMs.length, elapsedMs, processingMs, cameraFrames }),
        landmarkCounts: sampleSizes,
        framesWithGroup: detected,
        warmupFrames,
      })
    }

    function onFrame(_frameTime, metadata) {
      if (signal?.aborted) {
        finish(true)
        return
      }
      const begin = now()
      const timestamp = Math.max(begin, lastTimestamp + 1)
      lastTimestamp = timestamp
      let result
      try {
        result = landmarker.detectForVideo(video, timestamp)
      } catch (error) {
        reject(error)
        return
      }
      const end = now()

      if (!measuring) {
        warmedUp += 1
        if (warmedUp >= warmupFrames) {
          measuring = true
          startedAt = end
          lastDoneAt = end
          startPresented = metadata?.presentedFrames ?? null
        }
        onProgress({ phase: 'warmup', done: warmedUp, total: warmupFrames })
      } else {
        processingMs.push(end - begin)
        lastDoneAt = end
        endPresented = metadata?.presentedFrames ?? null
        const sizes = groupSizes(result)
        for (const group of GROUPS) if (sizes[group] > 0) detected[group] += 1
        if (!sampleSizes || (sampleSizes.faceLandmarks === 0 && sizes.faceLandmarks > 0)) sampleSizes = sizes
        const elapsed = end - startedAt
        onProgress({ phase: 'measure', frames: processingMs.length, elapsedMs: elapsed, durationMs })
        if (elapsed >= durationMs) {
          finish(false)
          return
        }
      }
      schedule()
    }

    schedule()
  })
}
