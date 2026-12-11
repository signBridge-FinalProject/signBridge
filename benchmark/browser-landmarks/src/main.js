import { FilesetResolver, HolisticLandmarker } from '@mediapipe/tasks-vision'
import { runBenchmark } from './benchmark.js'
import { looksLikeModelBundle, missingSetup, parseBrowser } from './environment.js'
import { medianFps, runsToMarkdown, TARGET_FPS } from './stats.js'

const MODEL_URL = '/models/holistic_landmarker.task'
const MODEL_SOURCE =
  'https://huggingface.co/litert-community/MediaPipe-HolisticLandmarker/resolve/main/holistic_landmarker.task'
const WASM_URL = '/wasm'
const WARMUP_FRAMES = 30
const REQUESTED_CAMERA = { width: 1280, height: 720, frameRate: 30 }
const LANDMARKER_OPTIONS = {
  runningMode: 'VIDEO',
  minFaceDetectionConfidence: 0.5,
  minPoseDetectionConfidence: 0.5,
  minHandLandmarksConfidence: 0.5,
  outputFaceBlendshapes: false,
  outputPoseSegmentationMasks: false,
}

const $ = (id) => document.getElementById(id)
const els = {
  run: $('run'), stop: $('stop'), status: $('status'), error: $('error'), video: $('video'),
  results: $('results'), env: $('env'), copyJson: $('copy-json'), downloadJson: $('download-json'), copyMd: $('copy-md'),
  delegate: $('delegate'), duration: $('duration'),
}

const state = { runs: [], model: null, vision: null, landmarker: null, landmarkerDelegate: null, abort: null, environment: null }

function setStatus(text) { els.status.textContent = text }
function setError(text) { els.error.textContent = text || '' }

function readSetup() {
  const value = (id) => $(id).value.trim()
  return {
    laptop: value('laptop'), chip: value('chip'), ramGb: value('ram'), os: value('os'),
    lighting: value('lighting'), power: value('power'), notes: value('notes'),
  }
}

function gpuRenderer() {
  try {
    const gl = document.createElement('canvas').getContext('webgl2') || document.createElement('canvas').getContext('webgl')
    if (!gl) return null
    const info = gl.getExtension('WEBGL_debug_renderer_info')
    return info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)
  } catch {
    return null
  }
}

async function detectEnvironment() {
  let highEntropy = null
  if (navigator.userAgentData?.getHighEntropyValues) {
    highEntropy = await navigator.userAgentData
      .getHighEntropyValues(['architecture', 'platformVersion', 'fullVersionList'])
      .catch(() => null)
  }
  const browser = parseBrowser(navigator.userAgent)
  return {
    browser,
    userAgent: navigator.userAgent,
    clientHints: highEntropy
      ? { platform: navigator.userAgentData.platform, architecture: highEntropy.architecture, platformVersion: highEntropy.platformVersion, brands: highEntropy.fullVersionList }
      : null,
    hardwareConcurrency: navigator.hardwareConcurrency ?? null,
    deviceMemoryGbCapped: navigator.deviceMemory ?? null,
    screen: { width: screen.width, height: screen.height, devicePixelRatio: window.devicePixelRatio },
    gpuRenderer: gpuRenderer(),
    secureContext: window.isSecureContext,
    videoFrameCallbackSupported: typeof HTMLVideoElement.prototype.requestVideoFrameCallback === 'function',
  }
}

function hex(buffer) {
  return [...new Uint8Array(buffer)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

async function loadModelBytes() {
  if (state.model) return state.model
  const response = await fetch(MODEL_URL)
  const buffer = await response.arrayBuffer()
  // A .task bundle is a ZIP archive. The dev server answers a missing file with the HTML page.
  if (!response.ok || !looksLikeModelBundle(new Uint8Array(buffer, 0, Math.min(16, buffer.byteLength)))) {
    throw new Error('Model file not found. Run "npm run fetch-model" in benchmark/browser-landmarks and reload this page.')
  }
  const sha256 = hex(await crypto.subtle.digest('SHA-256', buffer))
  state.model = { bytes: new Uint8Array(buffer), size: buffer.byteLength, sha256 }
  return state.model
}

async function getLandmarker(delegate) {
  if (state.landmarker && state.landmarkerDelegate === delegate) return state.landmarker
  state.landmarker?.close()
  state.landmarker = null
  const model = await loadModelBytes()
  state.vision ??= await FilesetResolver.forVisionTasks(WASM_URL)
  state.landmarker = await HolisticLandmarker.createFromOptions(state.vision, {
    baseOptions: { modelAssetBuffer: model.bytes, delegate },
    ...LANDMARKER_OPTIONS,
  })
  state.landmarkerDelegate = delegate
  return state.landmarker
}

function describeError(error) {
  if (error?.name === 'NotAllowedError') return 'Camera permission was denied. Allow the camera for this address in the browser site settings and run again.'
  if (error?.name === 'NotFoundError') return 'No camera was found on this device.'
  if (error?.name === 'NotReadableError') return 'The camera is in use by another application. Close it and run again.'
  return error?.message || String(error)
}

async function startCamera() {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: false,
    video: {
      width: { ideal: REQUESTED_CAMERA.width },
      height: { ideal: REQUESTED_CAMERA.height },
      frameRate: { ideal: REQUESTED_CAMERA.frameRate },
    },
  })
  els.video.srcObject = stream
  await els.video.play()
  if (!els.video.videoWidth) {
    await new Promise((resolve) => els.video.addEventListener('loadeddata', resolve, { once: true }))
  }
  return stream
}

function stopCamera(stream) {
  stream?.getTracks().forEach((track) => track.stop())
  els.video.srcObject = null
}

function setBusy(busy) {
  els.run.disabled = busy
  els.stop.disabled = !busy
  for (const id of ['laptop', 'chip', 'ram', 'os', 'lighting', 'power', 'notes', 'delegate', 'duration']) $(id).disabled = busy
}

function buildReport() {
  const model = state.model
  return {
    schema: 'signbridge-sb57-benchmark/1',
    generatedAt: new Date().toISOString(),
    setup: readSetup(),
    environment: state.environment,
    config: {
      library: '@mediapipe/tasks-vision',
      libraryVersion: __MEDIAPIPE_VERSION__,
      task: 'HolisticLandmarker',
      model: model ? { file: 'holistic_landmarker.task', bytes: model.size, sha256: model.sha256, source: MODEL_SOURCE } : null,
      options: { ...LANDMARKER_OPTIONS, otherOptions: 'library defaults' },
      cameraRequested: REQUESTED_CAMERA,
      warmupFrames: WARMUP_FRAMES,
      targetFps: TARGET_FPS,
      processing: 'Every completed detectForVideo call on a new camera frame; no drawing, no frame copy.',
    },
    runs: state.runs,
    medianProcessingFps: medianFps(state.runs),
  }
}

function cell(text, tag = 'td') {
  const node = document.createElement(tag)
  node.textContent = text
  return node
}

function renderResults() {
  els.results.replaceChildren()
  if (state.runs.length === 0) return
  const table = document.createElement('table')
  const head = document.createElement('tr')
  for (const title of ['Run', 'Delegate', 'Frames', 'Duration (s)', 'Processing FPS', 'Camera FPS', 'Median ms', 'p95 ms', '≥15 FPS', 'Camera (actual)']) head.append(cell(title, 'th'))
  table.append(head)
  state.runs.forEach((run, index) => {
    const s = run.summary
    const row = document.createElement('tr')
    const verdict = cell(s.meetsTarget ? 'met' : 'not met')
    verdict.className = s.meetsTarget ? 'met' : 'unmet'
    const size = run.camera?.settings ? `${run.camera.settings.width}×${run.camera.settings.height} @ ${run.camera.settings.frameRate ?? '?'}` : '?'
    row.append(cell(index + 1), cell(run.delegate), cell(s.processedFrames), cell(s.elapsedSeconds), cell(s.processingFps), cell(s.cameraFps ?? 'n/a'), cell(s.perFrameMs.median), cell(s.perFrameMs.p95), verdict, cell(size))
    table.append(row)
  })
  const median = medianFps(state.runs)
  const summary = document.createElement('p')
  summary.textContent = `Median processing FPS over ${state.runs.length} run(s): ${median}. Target ≥${TARGET_FPS} FPS: ${median >= TARGET_FPS ? 'met' : 'not met'}.`
  summary.className = median >= TARGET_FPS ? 'met' : 'unmet'
  els.results.append(table, summary)
  for (const button of [els.copyJson, els.downloadJson, els.copyMd]) button.disabled = false
}

async function onRun() {
  setError('')
  const setup = readSetup()
  const missing = missingSetup(setup)
  if (missing.length) {
    setError(`Fill in the required fields first: ${missing.join(', ')}.`)
    return
  }
  const delegate = els.delegate.value
  const durationSeconds = Number(els.duration.value)
  let stream = null
  let tabWasHidden = false
  const onVisibility = () => { if (document.hidden) tabWasHidden = true }
  setBusy(true)
  try {
    state.environment ??= await detectEnvironment()
    setStatus(`Loading the model (${delegate})…`)
    const landmarker = await getLandmarker(delegate)
    els.env.textContent = JSON.stringify(buildReport().config, null, 2)
    setStatus('Waiting for camera permission…')
    stream = await startCamera()
    const track = stream.getVideoTracks()[0]
    const camera = { label: track.label, settings: track.getSettings() }
    document.addEventListener('visibilitychange', onVisibility)
    state.abort = new AbortController()
    const startedAt = new Date().toISOString()
    const run = await runBenchmark({
      landmarker,
      video: els.video,
      durationMs: durationSeconds * 1000,
      warmupFrames: WARMUP_FRAMES,
      signal: state.abort.signal,
      onProgress: (p) => {
        setStatus(p.phase === 'warmup'
          ? `Warm-up ${p.done}/${p.total} frames…`
          : `Measuring… ${Math.round(p.elapsedMs / 1000)} / ${durationSeconds} s, ${p.frames} frames`)
      },
    })
    if (run.aborted) {
      setStatus('Stopped. This partial run was not added to the results.')
    } else {
      state.runs.push({ startedAt, delegate, durationSecondsRequested: durationSeconds, camera, tabWasHidden, ...run })
      renderResults()
      setStatus(tabWasHidden ? 'Run finished, but the tab was hidden during the run. Repeat this run with the tab in front.' : 'Run finished.')
    }
    els.env.textContent = JSON.stringify(buildReport().config, null, 2)
  } catch (error) {
    setError(describeError(error))
    setStatus('')
  } finally {
    document.removeEventListener('visibilitychange', onVisibility)
    stopCamera(stream)
    state.abort = null
    setBusy(false)
  }
}

async function copy(text, label) {
  try {
    await navigator.clipboard.writeText(text)
    setStatus(`${label} copied.`)
  } catch {
    setError('Copy failed. Use the download button instead.')
  }
}

els.run.addEventListener('click', onRun)
els.stop.addEventListener('click', () => state.abort?.abort())
els.copyJson.addEventListener('click', () => copy(JSON.stringify(buildReport(), null, 2), 'Results (JSON)'))
els.copyMd.addEventListener('click', () => copy(runsToMarkdown(state.runs), 'Table (Markdown)'))
els.downloadJson.addEventListener('click', () => {
  const blob = new Blob([JSON.stringify(buildReport(), null, 2)], { type: 'application/json' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = `sb57-benchmark-${new Date().toISOString().slice(0, 16).replace(/[-:T]/g, '')}.json`
  link.click()
  URL.revokeObjectURL(link.href)
})

detectEnvironment().then((environment) => {
  state.environment = environment
  els.env.textContent = JSON.stringify({ environment, mediapipe: __MEDIAPIPE_VERSION__ }, null, 2)
})
