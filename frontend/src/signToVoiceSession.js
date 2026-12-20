import { CLASS_IDS, CLASS_LABELS } from './recognition/inference.js'

export function predictionText(result) {
  const index = CLASS_IDS.indexOf(result?.classId)
  if (index < 0 || CLASS_LABELS[index] !== result.label) return null
  return result.label[0] + result.label.slice(1).toLocaleLowerCase('tr')
}

export function createSignToVoiceSession(onChange = () => {}) {
  let recognized = null
  let generation = 0

  function set(next) {
    recognized = next
    onChange({ recognized, generation })
  }

  function accept(result) {
    // A second transfer would remount the editor and discard the user's edits.
    if (recognized !== null) return false
    const word = predictionText(result)
    if (!word) return false
    generation++
    set(word)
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
