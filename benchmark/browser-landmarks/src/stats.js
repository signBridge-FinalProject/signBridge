// Pure helpers for the SB-57 benchmark. No browser APIs, so they run under node --test.

export const TARGET_FPS = 15

/** Nearest-rank percentile of an ascending-sorted array. Returns null for an empty array. */
export function percentile(sorted, p) {
  if (sorted.length === 0) return null
  const rank = Math.ceil((p / 100) * sorted.length)
  return sorted[Math.min(sorted.length, Math.max(1, rank)) - 1]
}

function round(value, digits) {
  if (value === null || value === undefined || Number.isNaN(value)) return null
  const factor = 10 ** digits
  return Math.round(value * factor) / factor
}

/**
 * Builds the summary of one measurement run.
 *
 * Processing FPS is the number of frames whose landmark processing completed
 * divided by the elapsed measurement time (SB-57 AC-3). It does not use the
 * camera's nominal frame rate.
 */
export function summarizeRun({ frames, elapsedMs, processingMs, cameraFrames = null }) {
  const sorted = [...processingMs].sort((a, b) => a - b)
  const mean = sorted.length ? sorted.reduce((sum, v) => sum + v, 0) / sorted.length : null
  const fps = elapsedMs > 0 ? (frames / elapsedMs) * 1000 : 0
  return {
    processedFrames: frames,
    elapsedSeconds: round(elapsedMs / 1000, 3),
    processingFps: round(fps, 2),
    meetsTarget: fps >= TARGET_FPS,
    targetFps: TARGET_FPS,
    cameraFrames,
    cameraFps: cameraFrames !== null && elapsedMs > 0 ? round((cameraFrames / elapsedMs) * 1000, 2) : null,
    skippedCameraFrames: cameraFrames !== null ? Math.max(0, cameraFrames - frames) : null,
    perFrameMs: {
      mean: round(mean, 2),
      median: round(percentile(sorted, 50), 2),
      p95: round(percentile(sorted, 95), 2),
      max: round(sorted.length ? sorted[sorted.length - 1] : null, 2),
    },
  }
}

/** Median of several run FPS values, for the reported result of repeated runs. */
export function medianFps(runs) {
  const values = runs.map((run) => run.summary.processingFps).sort((a, b) => a - b)
  if (values.length === 0) return null
  const mid = Math.floor(values.length / 2)
  return values.length % 2 ? values[mid] : round((values[mid - 1] + values[mid]) / 2, 2)
}

/** Markdown table of all runs, for pasting into the benchmark record. */
export function runsToMarkdown(runs) {
  const rows = runs.map((run, i) => {
    const s = run.summary
    const verdict = s.meetsTarget ? 'met' : 'not met'
    const camera = s.cameraFps === null ? 'n/a' : s.cameraFps
    return `| ${i + 1} | ${run.delegate} | ${s.processedFrames} | ${s.elapsedSeconds} | ${s.processingFps} | ${camera} | ${s.perFrameMs.median} | ${s.perFrameMs.p95} | ${verdict} |`
  })
  return [
    '| Run | Delegate | Frames processed | Duration (s) | Processing FPS | Camera FPS | Median ms/frame | p95 ms/frame | ≥15 FPS |',
    '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |',
    ...rows,
  ].join('\n')
}
