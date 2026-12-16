import { useEffect, useRef, useState } from 'react'
import { Camera, FileVideo, Info } from 'lucide-react'
import { createCaptureSession } from './captureSession'
import { createLandmarkEngine } from './browserCapture'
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

export function CapturePanel() {
  const videoRef = useRef(null)
  const engineRef = useRef(null)
  const sessionRef = useRef(null)
  const stopLoopRef = useRef(null)
  const [source, setSource] = useState('camera') // 'camera' | 'file'
  const [openState, setOpenState] = useState('idle') // idle | opening | open | reason string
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

  async function openCamera() {
    setOpenState('opening')
    const result = await engineRef.current.openCamera(videoRef.current)
    if (!result.ok) { setOpenState(result.reason); return }
    setOpenState('open')
    stopLoopRef.current = await engineRef.current.run({
      onFrame: (res, ts) => sessionRef.current.pushFrame(res, ts),
      onFps: setFps,
    })
  }

  async function openFile(file) {
    if (!file) return
    setOpenState('opening')
    const result = await engineRef.current.openLocalVideo(videoRef.current, file)
    if (!result.ok) { setOpenState(result.reason); return }
    setOpenState('open')
    stopLoopRef.current = await engineRef.current.run({
      onFrame: (res, ts) => sessionRef.current.pushFrame(res, ts),
      onFps: setFps,
    })
  }

  function chooseSource(next) {
    stopLoopRef.current?.()
    stopLoopRef.current = null
    engineRef.current.closeCamera()
    engineRef.current.closeLocalVideo()
    sessionRef.current.reset()
    setFps(null)
    setOpenState('idle')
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
      {openState === 'denied' && <p className="status" role="alert">Kamera izni reddedildi. Tarayıcı site ayarlarından izin verip tekrar deneyin.</p>}
      {openState === 'no-camera' && <p className="status" role="alert">Bu cihazda kamera bulunamadı.</p>}
      {openState === 'camera-busy' && <p className="status" role="alert">Kamera başka bir uygulama tarafından kullanılıyor.</p>}
      {openState === 'invalid-file' && <p className="status" role="alert">Bu dosya video olarak açılamadı.</p>}

      {/* The element itself is never attached to a recorder; it only feeds the live detect loop. */}
      <video ref={videoRef} muted playsInline className="capture-video" style={{ display: ready ? 'block' : 'none' }} />

      {ready && (
        <>
          <p className="status" role="status">{fpsLabel(fps)}</p>
          {capture.phase === 'idle' && (
            <button type="button" className="button primary" onClick={() => sessionRef.current.start()}>Başla</button>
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
        </>
      )}

      <p className="notice" role="note">
        <Info aria-hidden="true" />
        <span>Kamera görüntüsü kaydedilmez veya gönderilmez; yalnızca el ve poz noktaları anlık olarak işlenir.</span>
      </p>
    </div>
  )
}
