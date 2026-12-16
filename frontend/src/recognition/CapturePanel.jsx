import { useEffect, useRef, useState } from 'react'
import { Camera, FileVideo, Info } from 'lucide-react'
import { createCaptureSession } from './captureSession'
import { createLandmarkEngine, getCameraAvailability } from './browserCapture'
import { extractFeatures } from './features'

// SB-85: bounded single-sign capture, camera or local video, with browser landmark
// extraction. This panel does not recognise or classify a sign — it only produces
// one 98×16 feature vector per finished capture, for SB-77 (or another screen) to
// use later. Nothing captured here is recorded, saved, or sent anywhere (AC-4): the
// video element is read live, frame by frame, and never attached to a recorder.
const TARGET_FPS = 15

function fpsLabel(fps) {
  if (fps === null) return 'İşleme hızı ölçülüyor…'
  const verdict = fps >= TARGET_FPS ? 'hedefi karşılıyor' : 'hedefin altında'
  return `Bu cihazda işleme hızı: ${fps.toFixed(1)} FPS (hedef ≥${TARGET_FPS} FPS, ${verdict}). SB-57 kıyaslama sonucu değildir.`
}

const RETRY_MESSAGE = {
  too_short: 'Yakalama çok kısa sürdü. Tek bir işareti baştan sona vererek tekrar deneyin.',
  invalid: 'Bu yakalama kullanılamadı (el veya poz izlenemedi). Kameraya göre konumunuzu düzeltip tekrar deneyin.',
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
  'model-error': 'Tanıma modeli yüklenemedi. "npm run fetch-model" komutunu çalıştırıp sayfayı yenileyin.',
  'camera-disconnected': 'Kamera bağlantısı kesildi.',
  error: 'Kamera açılırken beklenmeyen bir hata oluştu.',
}
const OPEN_ERROR_STATES = Object.keys(OPEN_ERROR_MESSAGE)

export function CapturePanel() {
  const videoRef = useRef(null)
  const engineRef = useRef(null)
  const sessionRef = useRef(null)
  const stopLoopRef = useRef(null)
  const [source, setSource] = useState('camera') // 'camera' | 'file'
  const [openState, setOpenState] = useState('idle') // idle | opening | loading-model | open | one of OPEN_ERROR_STATES
  const [capture, setCapture] = useState({ phase: 'idle' })
  const [fps, setFps] = useState(null)

  useEffect(() => {
    engineRef.current = createLandmarkEngine()
    sessionRef.current = createCaptureSession({ extractFeatures }, setCapture)
    return () => {
      stopLoopRef.current?.()
      sessionRef.current?.dispose()
      engineRef.current?.dispose()
    }
  }, [])

  // Starts the detect loop and only flips to "open" (which enables Start) once the
  // model has actually finished loading — never while loading-model is still pending
  // (AC-1), and never if the model fails to load or the open was abandoned meanwhile.
  async function startLoop({ onEnded, onDisconnected } = {}) {
    setOpenState('loading-model')
    try {
      stopLoopRef.current = await engineRef.current.run({
        onFrame: (res, ts) => sessionRef.current.pushFrame(res, ts),
        onFps: setFps,
        onEnded,
        onDisconnected: () => { setOpenState('camera-disconnected'); onDisconnected?.() },
      })
    } catch {
      setOpenState('model-error')
      return
    }
    setOpenState('open')
  }

  async function openCamera() {
    setOpenState('opening')
    const availability = await getCameraAvailability()
    if (availability === 'unsupported') { setOpenState('unsupported'); return }
    const result = await engineRef.current.openCamera(videoRef.current)
    if (!result.ok) { setOpenState(result.reason); return }
    await startLoop()
  }

  async function openFile(file) {
    if (!file) return
    setOpenState('opening')
    const result = await engineRef.current.openLocalVideo(videoRef.current, file)
    if (!result.ok) { setOpenState(result.reason); return }
    await startLoop({
      onEnded: () => {
        if (sessionRef.current.getState().phase === 'capturing') sessionRef.current.finish()
      },
    })
  }

  // AC-2: for a local video, Start rewinds to frame 0 and plays from there, so a
  // clip that already ran out while the panel was opening can always be replayed.
  async function handleStart() {
    if (source === 'file') {
      const played = await engineRef.current.playLocalVideo()
      if (!played.ok) { setOpenState(played.reason); return }
    }
    sessionRef.current.start()
  }

  function closeSource() {
    stopLoopRef.current?.()
    stopLoopRef.current = null
    engineRef.current.closeCamera()
    engineRef.current.closeLocalVideo()
    sessionRef.current.reset()
    setFps(null)
    setOpenState('idle')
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
      <div className="actions" role="group" aria-label="Kaynak">
        <button type="button" className={`button${source === 'camera' ? ' primary' : ''}`} disabled={capturing}
          onClick={() => chooseSource('camera')}>Kamera</button>
        <button type="button" className={`button${source === 'file' ? ' primary' : ''}`} disabled={capturing}
          onClick={() => chooseSource('file')}>Yerel video</button>
      </div>

      {source === 'camera' && openState === 'idle' && (
        <button type="button" className="button primary" onClick={openCamera}>Kamerayı aç</button>
      )}
      {source === 'file' && openState === 'idle' && (
        <label className="button primary">
          <FileVideo aria-hidden="true" style={{ marginRight: '.4rem' }} />
          Video seç
          <input type="file" accept="video/*" hidden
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

      {/* The element itself is never attached to a recorder; it only feeds the live detect loop. */}
      <video ref={videoRef} muted playsInline className="capture-video" style={{ display: ready ? 'block' : 'none' }} />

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
                Bu panel işareti tanımaz; yalnızca öznitelik vektörünü üretir.
              </p>
              <button type="button" className="button primary" onClick={() => sessionRef.current.reset()}>Yeni yakalama</button>
            </>
          )}
          <button type="button" className="button" onClick={closeSource}>
            {source === 'camera' ? 'Kamerayı kapat' : 'Videoyu kapat'}
          </button>
        </>
      )}

      <p className="notice" role="note">
        <Info aria-hidden="true" />
        <span>Kamera görüntüsü kaydedilmez veya gönderilmez; yalnızca el ve poz noktaları anlık olarak işlenir.</span>
      </p>
    </div>
  )
}
