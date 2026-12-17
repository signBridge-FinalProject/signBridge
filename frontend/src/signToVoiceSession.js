export function createSignToVoiceSession(onChange = () => {}) {
  let recognized = null
  let generation = 0

  function set(next) {
    recognized = next
    onChange({ recognized, generation })
  }

  function accept(word) {
    if (typeof word !== 'string' || !word.trim()) return false
    generation++
    set(word.trim())
    return true
  }

  function invalidate() {
    generation++
    set(null)
  }

  return {
    accept,
    invalidate,
    getState: () => ({ recognized, generation }),
  }
}
