import { useEffect, useRef, useState } from 'react'
import { createBrowserSpeechEngine } from './speech/browserSpeech'
import { IDLE, createSpeechSession, prepareSpeechText } from './speech/speechSession'

// SB-59: type a Turkish sentence, review it, edit it, then confirm to hear it once.
// Typing and editing never speak. The text lives only in this component's state.

const NO_VOICE = 'Bu cihazda kullanılabilir yerel Türkçe ses bulunamadı.'
const MESSAGES = {
  unsupported: 'Bu tarayıcı sesli okumayı desteklemiyor. Yazdığınız metin korundu.',
  'no-voice': `${NO_VOICE} Yazdığınız metin korundu.`,
  playback: 'Seslendirme sırasında bir sorun oluştu. Yazdığınız metin korundu; isterseniz yeniden deneyebilirsiniz.',
}

export function SpeakPanel() {
  const [step, setStep] = useState('edit') // 'edit' | 'review'
  const [text, setText] = useState('')
  const [reviewed, setReviewed] = useState('')
  const [speech, setSpeech] = useState(IDLE)
  const [availability, setAvailability] = useState('unknown')
  const [session, setSession] = useState(null)
  const field = useRef(null)
  const reviewHeading = useRef(null)
  const moved = useRef(false)

  useEffect(() => {
    const engine = createBrowserSpeechEngine()
    const next = createSpeechSession(engine, setSpeech)
    const refresh = () => setAvailability(engine.getAvailability())
    refresh()
    const unsubscribe = engine.subscribe(refresh)
    setSession(next)
    return () => {
      unsubscribe()
      next.dispose() // leaving the screen cancels this feature's speech
    }
  }, [])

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
  const errorText = speech.phase === 'error' ? MESSAGES[speech.error] : null
  const unavailableText = availability === 'unsupported' ? MESSAGES.unsupported : availability === 'no-voice' ? NO_VOICE : null

  return (
    <section aria-labelledby="yaz" className="speak-section">
      <h2 id="yaz" className="step-heading">Cümle yazın ve seslendirin</h2>
      <p className="lead">Türkçe cümlenizi yazın, kontrol edin, gerekirse düzenleyin. Yalnızca “Onayla ve seslendir” düğmesine bastığınızda seslendirilir.</p>
      {unavailableText && step === 'edit' && <p className="status-line">{unavailableText}</p>}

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
