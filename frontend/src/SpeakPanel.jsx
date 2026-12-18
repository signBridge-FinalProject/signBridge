import { useEffect, useRef, useState } from 'react'
import { HEALTH_MESSAGES, errorMessage } from './speech/messages'
import { createPiperSpeechEngine, piperConfig } from './speech/piperSpeech'
import { IDLE, createSpeechSession, prepareSpeechText } from './speech/speechSession'

// SB-59: type a Turkish sentence, review it, edit it, then confirm to hear it once.
// SB-71: the confirmed sentence is spoken by the local Piper service.
// Typing, editing and reviewing never speak or send the text.

export function SpeakPanel({ initialText = '' }) {
  const [step, setStep] = useState('edit') // 'edit' | 'review'
  const [text, setText] = useState(initialText)
  const [reviewed, setReviewed] = useState('')
  const [speech, setSpeech] = useState(IDLE)
  const [health, setHealth] = useState(null)
  const [engine, setEngine] = useState(null)
  const [session, setSession] = useState(null)
  const field = useRef(null)
  const reviewHeading = useRef(null)
  const moved = useRef(Boolean(initialText))

  useEffect(() => {
    const piper = createPiperSpeechEngine(piperConfig(import.meta.env))
    const next = createSpeechSession(piper, setSpeech)
    // Also stop when the page is hidden for navigation or the back/forward cache.
    const stop = () => next.cancel()
    window.addEventListener('pagehide', stop)
    setEngine(piper)
    setSession(next)
    return () => {
      window.removeEventListener('pagehide', stop)
      next.dispose() // leaving the screen cancels this feature's speech
    }
  }, [])

  // Asks only whether the service is ready; no text is sent before confirmation.
  useEffect(() => {
    setHealth(null)
    if (step !== 'review' || !engine) return
    const controller = new AbortController()
    engine.checkHealth(controller.signal).then((status) => {
      if (!controller.signal.aborted) setHealth(status)
    })
    return () => controller.abort()
  }, [step, engine])

  useEffect(() => {
    if (!moved.current) return
    ;(step === 'review' ? reviewHeading : field).current?.focus()
  }, [step])

  const canReview = prepareSpeechText(text) !== ''
  const busy = speech.phase === 'preparing' || speech.phase === 'speaking'

  function review() {
    if (!canReview) return
    moved.current = true
    setReviewed(prepareSpeechText(text))
    setStep('review')
  }

  function edit() {
    session?.cancel()
    moved.current = true
    setStep('edit')
  }

  const statusText = {
    preparing: 'Seslendirme hazırlanıyor…',
    speaking: 'Seslendiriliyor.',
    done: 'Seslendirme tamamlandı. İsterseniz yeniden onaylayarak tekrar dinleyebilirsiniz.',
  }[speech.phase]
  const errorText = speech.phase === 'error' ? errorMessage(speech.error) : null
  // Hidden once a speech attempt has its own, newer result.
  const healthText = speech.phase === 'idle' && Object.hasOwn(HEALTH_MESSAGES, health) ? HEALTH_MESSAGES[health] : null

  return (
    <section aria-labelledby="yaz" className="speak-section">
      <h2 id="yaz" className="step-heading">{initialText ? 'Metni kontrol edin' : 'Cümle yazın ve seslendirin'}</h2>
      <p className="lead">Türkçe metni gerekirse düzenleyip inceleyin. Yalnızca “Onayla ve seslendir” düğmesine bastığınızda seslendirilir.</p>

      {step === 'edit' ? (
        <form onSubmit={(event) => { event.preventDefault(); review() }}>
          <label htmlFor="cumle" className="field-label">Türkçe cümle</label>
          <textarea id="cumle" ref={field} className="field" rows={3} lang="tr" value={text} onChange={(event) => setText(event.target.value)} />
          <div className="actions">
            <button type="submit" className="button primary" disabled={!canReview}>İncele</button>
          </div>
          {!canReview && <p className="status-line">Boş metin seslendirilmez. Önce bir cümle yazın.</p>}
        </form>
      ) : (
        <div>
          <h3 id="inceleme" ref={reviewHeading} tabIndex={-1} className="review-heading">Seslendirilecek cümle</h3>
          <p className="sentence" lang="tr">{reviewed}</p>
          {healthText && <p className="status-line" role="status">{healthText}</p>}
          <div className="actions">
            <button type="button" className="button primary" disabled={busy} onClick={() => session?.confirm(reviewed)}>Onayla ve seslendir</button>
            {busy && <button type="button" className="button" onClick={() => session?.cancel()}>Durdur</button>}
            <button type="button" className="button" onClick={edit}>Düzenle</button>
          </div>
        </div>
      )}

      <div role="status" aria-live="polite" className="status-line">{statusText}</div>
      {errorText && <p role="alert" className="status-line error-text">{errorText}</p>}
    </section>
  )
}
