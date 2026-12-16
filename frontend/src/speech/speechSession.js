// SB-59, SB-71: one confirmed-speech session for the conversation screen. It stores and logs no text.
// The screen passes the confirmed sentence to confirm(); typing or editing never reaches this module.

// The only processing applied to the sentence: leading and trailing whitespace is removed.
// The wording is never translated, corrected or rewritten.
export function prepareSpeechText(text) {
  return typeof text === 'string' ? text.trim() : ''
}

export const IDLE = { phase: 'idle', error: null }

export function createSpeechSession(engine, onChange = () => {}) {
  let state = IDLE
  let token = 0 // bumped on every cancel, so late events of an old speech are ignored
  let handle = null
  let current = '' // the sentence of the request in progress
  let disposed = false

  function set(next) {
    if (disposed) return
    state = next
    onChange(state)
  }

  // Returns true only if a new speech was started by this call.
  function confirm(text) {
    if (disposed) return false
    const sentence = prepareSpeechText(text)
    if (!sentence) return false
    const busy = state.phase === 'preparing' || state.phase === 'speaking'
    if (busy && sentence === current) return false // double activation
    if (busy) cancel() // a newer confirmation replaces the older request
    current = sentence
    const mine = ++token
    set({ phase: 'preparing', error: null })
    handle = engine.speak(sentence, {
      onStart: () => mine === token && set({ phase: 'speaking', error: null }),
      onEnd: () => mine === token && set({ phase: 'done', error: null }),
      onError: (code) => mine === token && set({ phase: 'error', error: code }),
      // The browser ended the speech early. It is not "done"; the session is usable again.
      onCancel: () => mine === token && set(IDLE),
    })
    return true
  }

  // Stops this session's speech (if any) and returns to idle.
  function cancel() {
    token++
    handle?.cancel()
    handle = null
    engine.cancel()
    set(IDLE)
  }

  function dispose() {
    if (disposed) return
    token++
    handle?.cancel()
    engine.cancel()
    disposed = true
  }

  return { confirm, cancel, dispose, getState: () => state }
}
