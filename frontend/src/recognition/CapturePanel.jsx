import { useEffect, useRef, useState } from 'react'
import { Camera, FileVideo, Info } from 'lucide-react'
import { createCaptureSession, hasEnoughRecognitionInput } from './captureSession'
import { createLandmarkEngine, getCameraAvailability } from './browserCapture'
import { extractFeatures } from './features'
import { loadModelFile, predict } from './inference'
import { predictionText } from '../signToVoiceSession'

// Capture, feature extraction and three-class inference stay in the browser. The
// model is selected from a private local file and is never uploaded.
const TARGET_FPS = 15

function fpsLabel(fps) {
  if (fps === null) return 'İşleme hızı ölçülüyor…'
  const verdict = fps >= TARGET_FPS ? 'hedefi karşılıyor' : 'hedefin altında'
  return `Bu cihazda işleme hızı: ${fps.toFixed(1)} FPS (hedef ≥${TARGET_FPS} FPS, ${verdict}). SB-57 kıyaslama sonucu değildir.`
}

const RETRY_MESSAGE = {
  too_short: 'Yakalama çok kısa sürdü. Tek bir işareti baştan sona vererek tekrar deneyin.',
  invalid: 'Bu yakalama kullanılamadı (el ve poz birlikte yeterince izlenemedi). Kameraya göre konumunuzu düzeltip tekrar deneyin.',
  extraction_failed: 'İşaret verileri işlenemedi. Lütfen işareti yeniden yakalayın.',
}

// AC-1: every way opening or running the engine can fail gets its own message and a
// way back to "idle" (closeSource), instead of a silent "error" state with no path
// forward.
const OPEN_ERROR_MESSAGE = {
  denied: 'Kamera izni reddedildi. Tarayıcı site ayarlarından izin verip tekrar deneyin.',
  'no-camera': 'Bu cihazda kamera bulunamadı.',
  'camera-busy': 'Kamera başka bir uygulama tarafından kullanılıyor.',
  'invalid-file': 'Bu dosya video olarak açılamadı.',
  unsupported: 'Bu tarayıcı veya bağlam (https olmayan bir adres) kamerayı desteklemiyor.',
  'model-error': 'MediaPipe işaret-izleme modeli yüklenemedi. Kamera modeli için "npm run fetch-model" komutunu çalıştırın.',
  'camera-disconnected': 'Kamera bağlantısı kesildi.',
  error: 'Kamera açılırken beklenmeyen bir hata oluştu.',
}
const OPEN_ERROR_STATES = Object.keys(OPEN_ERROR_MESSAGE)

export function CapturePanel({ onPrediction, onCaptureInvalidation }) {
  const videoRef = useRef(null)
  const engineRef = useRef(null)
  const sessionRef = useRef(null)
  const stopLoopRef = useRef(null)
  const modelRef = useRef(null)
  const modelEpochRef = useRef(0)
  // AC-1, AC-6: identifies which open attempt is current. Every action that starts or
  // abandons an open (openCamera/openFile/startLoop/handleStart/closeSource, and
  // unmount) bumps this first; any of those functions that resumes after an `await`
  // checks it before touching React state or the engine again. Without this, a review
  // finding showed that switching source while getCameraAvailability()/openCamera()/
  // the model load was still pending could still open the camera for real after the
  // user had already moved on, and/or overwrite the UI with a stale or misleading
  // state (a "model error" for what was really just an abandoned, stale open).
  const epochRef = useRef(0)
  const [source, setSource] = useState('camera') // 'camera' | 'file'
  const [openState, setOpenState] = useState('idle') // idle | opening | loading-model | open | one of OPEN_ERROR_STATES
  const [capture, setCapture] = useState({ phase: 'idle' })
  const [fps, setFps] = useState(null)
  const [modelState, setModelState] = useState({ phase: 'missing' })
  const [prediction, setPrediction] = useState(null)
  const [predictionError, setPredictionError] = useState(null)

  function updateCapture(next) {
    setCapture(next)
    if (next.phase !== 'done') {
      setPrediction(null)
      setPredictionError(null)
      return
    }
    try {
      const result = predict(modelRef.current, next.features)
      setPrediction(result)
      setPredictionError(null)
    } catch {
      setPrediction(null)
      setPredictionError('Bu yakalama sınıflandırılamadı. Lütfen yeniden deneyin.')
    }
  }

  useEffect(() => {
    engineRef.current = createLandmarkEngine()
    sessionRef.current = createCaptureSession({ extractFeatures, isUsable: hasEnoughRecognitionInput }, updateCapture)
    return () => {
      epochRef.current += 1
      modelEpochRef.current += 1
      stopLoopRef.current?.()
      sessionRef.current?.dispose()
      engineRef.current?.dispose()
    }
  }, [])

  // Starts the detect loop and only flips to "open" (which enables Start) once the
  // model has actually finished loading — never while loading-model is still pending
  // (AC-1), and never if the model fails to load or the open was abandoned meanwhile.
  async function startLoop(myEpoch, { onEnded, onDisconnected } = {}) {
    setOpenState('loading-model')
    let stop
    try {
      stop = await engineRef.current.run({
        onFrame: (res, ts) => sessionRef.current.pushFrame(res, ts),
        onFps: setFps,
        onEnded,
        onDisconnected: () => {
          if (epochRef.current === myEpoch) { setOpenState('camera-disconnected'); onDisconnected?.() }
        },
      })
    } catch {
      // A throw here can be a real model-load failure, or just this open being stale
      // (the engine's own generation check inside run()/loadLandmarker()). Only the
      // former is still relevant if the user has moved on; silently drop the latter.
      if (epochRef.current === myEpoch) setOpenState('model-error')
      return
    }
    if (epochRef.current !== myEpoch) { stop(); return } // abandoned while the model was loading
    stopLoopRef.current = stop
    setOpenState('open')
  }

  async function openCamera() {
    if (!modelRef.current) return
    epochRef.current += 1
    const myEpoch = epochRef.current
    setOpenState('opening')
    const availability = await getCameraAvailability()
    if (epochRef.current !== myEpoch) return // switched source while the availability check was pending
    if (availability === 'unsupported') { setOpenState('unsupported'); return }
    const result = await engineRef.current.openCamera(videoRef.current)
    if (epochRef.current !== myEpoch) {
      if (result.ok) engineRef.current.closeCamera() // opened for real after the user switched away; close it again
      return
    }
    if (!result.ok) { setOpenState(result.reason); return }
    await startLoop(myEpoch)
  }

  async function openFile(file) {
    if (!file || !modelRef.current) return
    epochRef.current += 1
    const myEpoch = epochRef.current
    setOpenState('opening')
    const result = await engineRef.current.openLocalVideo(videoRef.current, file)
    if (epochRef.current !== myEpoch) {
      if (result.ok) engineRef.current.closeLocalVideo()
      return
    }
    if (!result.ok) { setOpenState(result.reason); return }
    await startLoop(myEpoch, {
      onEnded: () => {
        if (sessionRef.current.getState().phase === 'capturing') sessionRef.current.finish()
      },
    })
  }

  // AC-2: for a local video, Start rewinds to frame 0 and plays from there, so a
  // clip that already ran out while the panel was opening can always be replayed.
  async function handleStart() {
    if (!modelRef.current) return
    onCaptureInvalidation?.()
    const myEpoch = epochRef.current
    if (source === 'file') {
      const played = await engineRef.current.playLocalVideo()
      if (epochRef.current !== myEpoch) return
      if (!played.ok) { setOpenState(played.reason); return }
    }
    sessionRef.current.start()
  }

  function closeSource() {
    epochRef.current += 1
    onCaptureInvalidation?.()
    stopLoopRef.current?.()
    stopLoopRef.current = null
    engineRef.current.closeCamera()
    engineRef.current.closeLocalVideo()
    sessionRef.current.reset()
    setFps(null)
    setOpenState('idle')
  }

  function chooseModel(file) {
    if (!file) return
    closeSource()
    const request = ++modelEpochRef.current
    modelRef.current = null
    setModelState({ phase: 'loading' })
    setPrediction(null)
    setPredictionError(null)
    loadModelFile(file).then((model) => {
      if (modelEpochRef.current !== request) return
      modelRef.current = model
      setModelState({ phase: 'ready' })
    }).catch(() => {
      if (modelEpochRef.current !== request) return
      setModelState({ phase: 'error' })
    })
  }

  function chooseSource(next) {
    closeSource()
    setSource(next)
  }

  const ready = openState === 'open'
  const capturing = capture.phase === 'capturing'

  return (
    <div className="panel camera capture-panel">
      <Camera aria-hidden="true" />
      <label className="button file-label">
        {modelState.phase === 'ready' ? 'Modeli değiştir' : 'SB-83 modelini seç'}
        <input type="file" accept="application/json,.json" disabled={capturing}
          onChange={(event) => { chooseModel(event.target.files?.[0]); event.target.value = '' }} />
      </label>
      {modelState.phase === 'loading' && <output className="status">Model doğrulanıyor…</output>}
      {modelState.phase === 'ready' && <output className="status">SB-83 modeli doğrulandı ve bu sayfada yerel olarak hazır.</output>}
      {modelState.phase === 'error' && <p className="status" role="alert">Model yüklenemedi veya doğrulanamadı. SB-83 runtime model JSON dosyasını seçip yeniden deneyin.</p>}
      <div className="actions" role="group" aria-label="Kaynak">
        <button type="button" className={`button${source === 'camera' ? ' primary' : ''}`} disabled={capturing || modelState.phase !== 'ready'}
          onClick={() => chooseSource('camera')}>Kamera</button>
        <button type="button" className={`button${source === 'file' ? ' primary' : ''}`} disabled={capturing || modelState.phase !== 'ready'}
          onClick={() => chooseSource('file')}>Yerel video</button>
      </div>

      {source === 'camera' && openState === 'idle' && (
        <button type="button" className="button primary" disabled={modelState.phase !== 'ready'} onClick={openCamera}>Kamerayı aç</button>
      )}
      {source === 'file' && openState === 'idle' && (
        // `hidden` removes an element from the tab order entirely, so "Video seç" could
        // not be reached or activated by keyboard (a review finding). The input stays
        // in the DOM and focusable, only visually hidden (see .file-label in
        // styles.css), with the label showing a focus ring via :focus-within.
        <label className="button primary file-label">
          <FileVideo aria-hidden="true" style={{ marginRight: '.4rem' }} />
          Video seç
          <input type="file" accept="video/*"
            disabled={modelState.phase !== 'ready'}
            onChange={(e) => openFile(e.target.files?.[0])} />
        </label>
      )}
      {openState === 'opening' && <p className="status">Açılıyor…</p>}
      {openState === 'loading-model' && <p className="status">Model yükleniyor…</p>}
      {OPEN_ERROR_STATES.includes(openState) && (
        <>
          <p className="status" role="alert">{OPEN_ERROR_MESSAGE[openState]}</p>
          <button type="button" className="button primary" onClick={closeSource}>Tekrar dene</button>
        </>
      )}

      {source === 'file' && openState !== 'idle' && (
        <strong className="recorded-input" role="status">KAYITLI GİRDİ (RECORDED INPUT)</strong>
      )}
      <video ref={videoRef} muted playsInline disablePictureInPicture={source === 'file'}
        className="capture-video" style={{ display: ready ? 'block' : 'none' }} />

      {ready && (
        <>
          <p className="status" role="status">{fpsLabel(fps)}</p>
          {capture.phase === 'idle' && (
            <button type="button" className="button primary" onClick={handleStart}>Başla</button>
          )}
          {capturing && (
            <>
              <p className="status" role="status">Yakalanıyor… {capture.frameCount} kare</p>
              <button type="button" className="button primary" onClick={() => sessionRef.current.finish()}>Bitti</button>
            </>
          )}
          {capture.phase === 'retry' && (
            <>
              <p className="status" role="alert">{RETRY_MESSAGE[capture.reason] || 'Yakalama tekrarlanmalı.'}</p>
              <button type="button" className="button primary" onClick={() => sessionRef.current.reset()}>Tekrar dene</button>
            </>
          )}
          {capture.phase === 'done' && (
            <>
              <p className="status" role="status">
                Yakalama tamam: {capture.frameCount} kare, {Math.round(capture.durationMs)} ms.
              </p>
              {prediction && (
                <div className="recognition-result" aria-live="polite">
                  <p><strong>Tanınan işaret:</strong> {predictionText(prediction)}</p>
                  <p className="status">Model yalnızca DOKTOR, HASTANE veya YARDIM seçer. Puanlar kalibre edilmiş güven değeri değildir.</p>
                  {onPrediction && <button type="button" className="button primary" onClick={() => onPrediction(prediction)}>Metne aktar</button>}
                </div>
              )}
              {predictionError && <p className="status" role="alert">{predictionError}</p>}
              <button type="button" className="button primary" onClick={() => { onCaptureInvalidation?.(); sessionRef.current.reset() }}>Yeni yakalama</button>
            </>
          )}
          <button type="button" className="button" onClick={closeSource}>
            {source === 'camera' ? 'Kamerayı kapat' : 'Videoyu kapat'}
          </button>
        </>
      )}

      <p className="notice" role="note">
        <Info aria-hidden="true" />
        <span>Kamera görüntüsü kaydedilmez veya gönderilmez. Yüz noktaları cihazınızda kontrol edilir. İşaret tanıma modeli yalnızca el ve poz verilerini kullanır.</span>
      </p>
    </div>
  )
}
