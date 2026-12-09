import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createBrowserSpeechEngine, selectTurkishLocalVoice } from './browserSpeech.js'
import { MESSAGES, errorMessage } from './messages.js'
import { createSpeechSession, prepareSpeechText } from './speechSession.js'

// These tests use mocks. They check logic only and are NOT evidence of audible playback.

function fakeWindow(voices) {
  const listeners = new Set()
  const spoken = []
  const synth = {
    voices,
    cancelCalls: 0,
    getVoices() { return this.voices },
    speak(utterance) { spoken.push(utterance) },
    cancel() { this.cancelCalls++ },
    addEventListener(name, fn) { if (name === 'voiceschanged') listeners.add(fn) },
    removeEventListener(name, fn) { if (name === 'voiceschanged') listeners.delete(fn) },
  }
  class Utterance { constructor(text) { this.text = text } }
  return { win: { speechSynthesis: synth, SpeechSynthesisUtterance: Utterance }, synth, spoken, listeners }
}

const trLocal = { name: 'A', lang: 'tr-TR', localService: true }
const trRemote = { name: 'B', lang: 'tr-TR', localService: false }
const enLocal = { name: 'C', lang: 'en-US', localService: true }

test('selects only a local Turkish voice', () => {
  assert.equal(selectTurkishLocalVoice([enLocal, trRemote]), null)
  assert.equal(selectTurkishLocalVoice([trRemote, enLocal, trLocal]), trLocal)
  assert.equal(selectTurkishLocalVoice([{ lang: 'tr', localService: true }]).lang, 'tr')
  assert.equal(selectTurkishLocalVoice([{ lang: 'tru-XX', localService: true }]), null)
  assert.equal(selectTurkishLocalVoice([]), null)
})

test('speaks with the explicit local Turkish voice and ignores others', () => {
  const { win, spoken } = fakeWindow([enLocal, trRemote, trLocal])
  createBrowserSpeechEngine(win).speak('Merhaba', {})
  assert.equal(spoken.length, 1)
  assert.equal(spoken[0].voice, trLocal)
  assert.equal(spoken[0].lang, 'tr-TR')
})

test('no local Turkish voice: no speech, no fallback, error reported', () => {
  const { win, spoken } = fakeWindow([enLocal, trRemote])
  const engine = createBrowserSpeechEngine(win)
  assert.equal(engine.getAvailability(), 'no-voice')
  const errors = []
  engine.speak('Merhaba', { onError: (c) => errors.push(c) })
  assert.deepEqual(errors, ['no-voice'])
  assert.equal(spoken.length, 0)
})

test('unsupported browser and empty voice list', () => {
  const engine = createBrowserSpeechEngine({})
  assert.equal(engine.getAvailability(), 'unsupported')
  const errors = []
  engine.speak('x', { onError: (c) => errors.push(c) })
  assert.deepEqual(errors, ['unsupported'])
  assert.equal(createBrowserSpeechEngine(fakeWindow([]).win).getAvailability(), 'unknown')
})

test('voiceschanged listener is added and removed', () => {
  const { win, listeners } = fakeWindow([])
  const engine = createBrowserSpeechEngine(win)
  const off = engine.subscribe(() => {})
  assert.equal(listeners.size, 1)
  off()
  assert.equal(listeners.size, 0)
})

test('cancel ignores late events of the cancelled utterance', () => {
  const { win, synth, spoken } = fakeWindow([trLocal])
  const engine = createBrowserSpeechEngine(win)
  const events = []
  engine.speak('Merhaba', { onStart: () => events.push('start'), onEnd: () => events.push('end'), onError: (c) => events.push(c) })
  const utterance = spoken[0]
  engine.cancel()
  assert.equal(synth.cancelCalls, 1)
  assert.equal(utterance.onstart, null)
  utterance.onend?.()
  assert.deepEqual(events, [])
})

test('canceled error from the browser is reported as a cancel, not a failure; real errors are failures', () => {
  const { win, spoken } = fakeWindow([trLocal])
  const engine = createBrowserSpeechEngine(win)
  const events = []
  const handlers = { onEnd: () => events.push('end'), onError: (c) => events.push(c), onCancel: () => events.push('cancel') }
  engine.speak('a', handlers)
  spoken[0].onerror({ error: 'canceled' })
  engine.speak('b', handlers)
  spoken[1].onerror({ error: 'synthesis-failed' })
  assert.deepEqual(events, ['cancel', 'playback'])
})

// Real browser engine and real session together; only the speechSynthesis object is a mock.
for (const reason of ['canceled', 'interrupted']) {
  test(`browser "${reason}" event frees the session without recording done; explicit confirm speaks again`, () => {
    const { win, spoken } = fakeWindow([trLocal])
    const phases = []
    const session = createSpeechSession(createBrowserSpeechEngine(win), (s) => phases.push(s.phase))
    assert.equal(session.confirm('Merhaba'), true)
    spoken[0].onstart()
    assert.equal(session.getState().phase, 'speaking')
    spoken[0].onerror({ error: reason })
    assert.equal(session.getState().phase, 'idle')
    assert.equal(phases.includes('done'), false)
    assert.equal(session.confirm('Merhaba'), true)
    assert.equal(spoken.length, 2)
    spoken[1].onstart()
    assert.equal(session.confirm('Merhaba'), false) // still blocks duplicates
    assert.equal(spoken.length, 2)
  })
}

test('browser cancel while only preparing also frees the session', () => {
  const { win, spoken } = fakeWindow([trLocal])
  const session = createSpeechSession(createBrowserSpeechEngine(win))
  session.confirm('Merhaba')
  assert.equal(session.getState().phase, 'preparing')
  spoken[0].onerror({ error: 'interrupted' })
  assert.equal(session.getState().phase, 'idle')
})

function fakeEngine() {
  const calls = []
  return {
    calls,
    cancelCalls: 0,
    speak(text, cb) { calls.push({ text, cb }); return { cancel() {} } },
    cancel() { this.cancelCalls++ },
  }
}

test('creating a session and changing text never speaks', () => {
  const engine = fakeEngine()
  createSpeechSession(engine)
  assert.equal(engine.calls.length, 0)
})

test('empty and whitespace-only text never speak', () => {
  const engine = fakeEngine()
  const session = createSpeechSession(engine)
  for (const value of ['', '   ', '\n\t ', undefined, null]) assert.equal(session.confirm(value), false)
  assert.equal(engine.calls.length, 0)
  assert.equal(session.getState().phase, 'idle')
})

test('confirmation speaks the latest text, trimmed only', () => {
  const engine = fakeEngine()
  const session = createSpeechSession(engine)
  session.confirm('  Merhaba   dünya  ')
  assert.equal(engine.calls[0].text, 'Merhaba   dünya')
  assert.equal(prepareSpeechText('  ı İ ş  '), 'ı İ ş')
})

test('rapid repeated confirmation starts one speech only; replay needs a new confirmation', () => {
  const engine = fakeEngine()
  const states = []
  const session = createSpeechSession(engine, (s) => states.push(s.phase))
  assert.equal(session.confirm('Merhaba'), true)
  assert.equal(session.confirm('Merhaba'), false)
  engine.calls[0].cb.onStart()
  assert.equal(session.confirm('Merhaba'), false)
  engine.calls[0].cb.onEnd()
  assert.equal(engine.calls.length, 1)
  assert.deepEqual(states, ['preparing', 'speaking', 'done'])
  assert.equal(session.confirm('Merhaba'), true) // explicit second confirmation
  assert.equal(engine.calls.length, 2)
})

test('error keeps the session usable and reports the code', () => {
  const engine = fakeEngine()
  const session = createSpeechSession(engine)
  session.confirm('Merhaba')
  engine.calls[0].cb.onError('no-voice')
  assert.deepEqual(session.getState(), { phase: 'error', error: 'no-voice' })
  assert.equal(session.confirm('Merhaba'), true)
})

test('cancel resets state and late events of the old speech are ignored', () => {
  const engine = fakeEngine()
  const session = createSpeechSession(engine)
  session.confirm('Eski metin')
  const old = engine.calls[0].cb
  session.cancel()
  assert.equal(engine.cancelCalls >= 1, true)
  old.onStart()
  old.onEnd()
  old.onError('playback')
  assert.equal(session.getState().phase, 'idle')
  assert.equal(engine.calls.length, 1)
})

test('dispose cancels and silences later events', () => {
  const engine = fakeEngine()
  const phases = []
  const session = createSpeechSession(engine, (s) => phases.push(s.phase))
  session.confirm('Merhaba')
  session.dispose()
  engine.calls[0].cb.onEnd()
  assert.equal(engine.cancelCalls, 1)
  assert.deepEqual(phases, ['preparing'])
  assert.equal(session.confirm('Merhaba'), false)
})

test('known error codes keep their messages; an unknown code falls back to the playback message', () => {
  for (const code of ['unsupported', 'no-voice', 'playback']) assert.equal(errorMessage(code), MESSAGES[code])
  for (const code of ['something-new', undefined, null, '', 'toString', '__proto__']) assert.equal(errorMessage(code), MESSAGES.playback)
})
