// SB-59: the only module that touches the browser's Web Speech API (speechSynthesis).
// It speaks with a Turkish voice that runs on the device (localService === true) and never
// falls back to a remote voice or to a voice for another language. It stores and logs nothing.
//
// Engine contract (so another engine can replace this one later without touching the UI):
//   getAvailability() -> 'unsupported' | 'unknown' | 'no-voice' | 'available'
//   subscribe(listener) -> unsubscribe        (listener runs when the voice list changes)
//   speak(text, { onStart, onEnd, onError, onCancel }) -> { cancel() }
//   cancel()
// onError receives 'unsupported', 'no-voice' or 'playback'.
// onCancel runs when the browser itself ends the speech early ('canceled' or 'interrupted').
// It is not a success and not a failure. It does not run for cancel() calls made by this engine.

const TURKISH_TAG = /^tr([-_]|$)/i

export function isTurkishLocalVoice(voice) {
  return Boolean(voice) && voice.localService === true && TURKISH_TAG.test(voice.lang || '')
}

// Picks the first on-device Turkish voice. Prefers tr-TR, then the browser's own order.
export function selectTurkishLocalVoice(voices) {
  const candidates = Array.from(voices || []).filter(isTurkishLocalVoice)
  return candidates.find((voice) => /^tr[-_]TR$/i.test(voice.lang)) || candidates[0] || null
}

export function createBrowserSpeechEngine(win = globalThis) {
  const supported = Boolean(win && win.speechSynthesis && typeof win.SpeechSynthesisUtterance === 'function')
  const synth = supported ? win.speechSynthesis : null
  let active = null // the utterance and handlers of the speech this engine started

  function localVoice() {
    return selectTurkishLocalVoice(synth.getVoices())
  }

  function getAvailability() {
    if (!supported) return 'unsupported'
    if (localVoice()) return 'available'
    // Some browsers fill the list late; an empty list is not yet proof that no voice exists.
    return synth.getVoices().length === 0 ? 'unknown' : 'no-voice'
  }

  function subscribe(listener) {
    if (!supported || typeof synth.addEventListener !== 'function') return () => {}
    synth.addEventListener('voiceschanged', listener)
    return () => synth.removeEventListener('voiceschanged', listener)
  }

  function release(entry) {
    entry.utterance.onstart = null
    entry.utterance.onend = null
    entry.utterance.onerror = null
    if (active === entry) active = null
  }

  function cancel() {
    const entry = active
    if (!entry) return
    release(entry) // late events from the cancelled speech are ignored
    synth.cancel()
  }

  function speak(text, { onStart, onEnd, onError, onCancel } = {}) {
    const fail = (code) => {
      onError?.(code)
      return { cancel() {} }
    }
    if (!supported) return fail('unsupported')
    const voice = localVoice()
    if (!voice) return fail('no-voice')

    cancel()
    const utterance = new win.SpeechSynthesisUtterance(text)
    utterance.voice = voice
    utterance.lang = voice.lang
    const entry = { utterance }
    active = entry
    utterance.onstart = () => active === entry && onStart?.()
    utterance.onend = () => {
      if (active !== entry) return
      release(entry)
      onEnd?.()
    }
    utterance.onerror = (event) => {
      if (active !== entry) return
      release(entry)
      // The browser cancelled the speech: neither a failure nor a completed speech.
      if (event && (event.error === 'canceled' || event.error === 'interrupted')) {
        onCancel?.()
        return
      }
      onError?.('playback')
    }
    try {
      synth.speak(utterance)
    } catch {
      release(entry)
      return fail('playback')
    }
    return { cancel: () => active === entry && cancel() }
  }

  return { getAvailability, subscribe, speak, cancel }
}
