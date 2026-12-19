import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { HEALTH_MESSAGES, MESSAGES, errorMessage } from './messages.js'
import { PROVISIONAL_TIMEOUT_MS, createPiperSpeechEngine, piperConfig } from './piperSpeech.js'
import { createSpeechSession, prepareSpeechText } from './speechSession.js'

// These tests use mocks for fetch, audio and timers. They check logic only and are NOT evidence
// of a working Piper service or of audible playback.

const tick = () => new Promise((resolve) => setImmediate(resolve))

function deferred() {
  let resolve, reject
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}

// A fake service, player and clock around the real engine and the real session.
function harness({ play = () => Promise.resolve() } = {}) {
  const requests = []
  const audios = []
  const timers = new Map()
  const urls = { created: 0, revoked: [] }
  let timerId = 0
  let ids = 0
  const engine = createPiperSpeechEngine({
    fetch(url, init = {}) {
      const answer = deferred()
      // Deliberately ignores the abort signal: late answers must be dropped by the engine itself.
      requests.push({ url, init, body: init.body && JSON.parse(init.body), answer })
      return answer.promise
    },
    createAudio(src) {
      const audio = { src, ended: false, plays: 0, pauses: 0, play() { this.plays++; return play() }, pause() { this.pauses++ } }
      audios.push(audio)
      return audio
    },
    urls: {
      createObjectURL: () => `blob:${++urls.created}`,
      revokeObjectURL: (url) => urls.revoked.push(url),
    },
    timers: {
      set(fn, ms) { timers.set(++timerId, { fn, ms }); return timerId },
      clear(id) { timers.delete(id) },
    },
    newRequestId: () => `request-${++ids}`,
  })
  const states = []
  const session = createSpeechSession(engine, (s) => states.push(s))
  return { engine, session, states, requests, audios, timers, urls }
}

function wav(requestId, { type = 'audio/wav', blob = () => Promise.resolve('WAV') } = {}) {
  return { ok: true, status: 200, headers: new Headers({ 'Content-Type': type, 'X-Request-Id': requestId }), blob }
}

function failure(code, requestId) {
  return { ok: false, headers: new Headers(), json: () => Promise.resolve({ error: { code, message: 'x', requestId } }) }
}

// Confirms a sentence and lets the fake service answer with audio.
async function play(h, text = 'Merhaba') {
  h.session.confirm(text)
  const request = h.requests.at(-1)
  request.answer.resolve(wav(request.body.requestId))
  await tick()
  return h.audios.at(-1)
}

test('nothing is sent before confirmation; empty text never sends', () => {
  const h = harness()
  for (const value of ['', '   ', '\n\t ', undefined, null]) assert.equal(h.session.confirm(value), false)
  assert.equal(h.requests.length, 0)
  assert.equal(h.audios.length, 0)
})

test('confirmation sends the final text, trimmed only, as the contract defines', () => {
  const h = harness()
  const text = '  Çocuğum İĞNEDEN korkuyor.  Şimdi ne yapalım?  '
  h.session.confirm(text)
  const [{ url, init, body }] = h.requests
  assert.equal(url, 'http://127.0.0.1:8001/v1/speech')
  assert.equal(init.method, 'POST')
  assert.equal(init.headers['Content-Type'], 'application/json; charset=utf-8')
  assert.equal(init.credentials, 'omit')
  assert.deepEqual(body, { requestId: 'request-1', text: text.trim() })
  assert.equal(prepareSpeechText('  ı İ ş  '), 'ı İ ş')
  assert.equal(h.session.getState().phase, 'preparing')
})

test('the default request id satisfies the contract', () => {
  let body
  createPiperSpeechEngine({ fetch: (url, init) => { body = JSON.parse(init.body); return new Promise(() => {}) }, timers: { set() {}, clear() {} } }).speak('a')
  assert.match(body.requestId, /^[A-Za-z0-9-]{8,64}$/)
})

test('WAV is played; playing, ended and cleanup', async () => {
  const h = harness()
  const audio = await play(h)
  assert.equal(audio.plays, 1)
  assert.equal(h.timers.size, 1) // still covers preparation
  audio.onplaying()
  assert.equal(h.session.getState().phase, 'speaking')
  assert.equal(h.timers.size, 0) // the timeout never cuts off audible speech
  audio.ended = true
  audio.onended()
  assert.equal(h.session.getState().phase, 'done')
  assert.deepEqual(h.urls.revoked, ['blob:1'])
})

test('double activation sends one request; a finished sentence can be confirmed again', async () => {
  const h = harness()
  assert.equal(h.session.confirm('Merhaba'), true)
  assert.equal(h.session.confirm('Merhaba'), false)
  assert.equal(h.requests.length, 1)
  h.requests[0].answer.resolve(wav('request-1'))
  await tick()
  h.audios[0].ended = true
  h.audios[0].onended()
  assert.equal(h.session.confirm('Merhaba'), true)
  assert.equal(h.requests.length, 2)
})

test('a newer confirmation aborts the older request; its late audio never plays', async () => {
  const h = harness()
  h.session.confirm('A')
  h.session.confirm('B')
  const [a, b] = h.requests
  assert.equal(a.init.signal.aborted, true)
  assert.equal(b.init.signal.aborted, false)
  b.answer.resolve(wav('request-2'))
  await tick()
  a.answer.resolve(wav('request-1'))
  await tick()
  assert.equal(h.audios.length, 1)
  h.audios[0].onplaying()
  assert.equal(h.session.getState().phase, 'speaking')
})

test('a late failure of the older request does not change the newer one', async () => {
  for (const settle of [(r) => r.reject(new Error('late')), (r) => r.resolve(failure('synthesis_failed', 'request-1'))]) {
    const h = harness()
    h.session.confirm('A')
    h.session.confirm('B')
    settle(h.requests[0].answer)
    await tick()
    assert.equal(h.session.getState().phase, 'preparing')
    assert.equal(h.requests[1].init.signal.aborted, false)
    assert.equal(h.timers.size, 1)
  }
})

test('a new confirmation stops playing audio at once, and old audio events are ignored', async () => {
  const h = harness()
  const first = await play(h, 'A')
  first.onplaying()
  const { onended, onpause, onerror } = first
  h.session.confirm('B')
  assert.equal(first.pauses, 1)
  assert.equal(first.onended, null)
  assert.deepEqual(h.urls.revoked, ['blob:1'])
  onended(); onpause(); onerror() // events that were already queued
  assert.equal(h.session.getState().phase, 'preparing')
  assert.equal(h.requests[1].init.signal.aborted, false)
})

for (const action of ['cancel', 'dispose']) {
  test(`${action} (edit, stop or leaving) during the request: nothing plays later`, async () => {
    const h = harness()
    h.session.confirm('Merhaba')
    h.session[action]()
    assert.equal(h.requests[0].init.signal.aborted, true)
    assert.equal(h.timers.size, 0)
    const count = h.states.length
    h.requests[0].answer.resolve(wav('request-1'))
    await tick()
    assert.equal(h.audios.length, 0)
    assert.equal(h.states.length, count)
  })

  test(`${action} while the audio body is still arriving: nothing plays later`, async () => {
    const h = harness()
    const body = deferred()
    h.session.confirm('Merhaba')
    h.requests[0].answer.resolve(wav('request-1', { blob: () => body.promise }))
    await tick()
    h.session[action]()
    body.resolve('WAV')
    await tick()
    assert.equal(h.audios.length, 0)
    assert.equal(h.urls.created, 0)
  })

  test(`${action} during playback stops the audio and releases its URL`, async () => {
    const h = harness()
    const audio = await play(h)
    audio.onplaying()
    h.session[action]()
    assert.equal(audio.pauses, 1)
    assert.deepEqual(h.urls.revoked, ['blob:1'])
  })
}

test('client timeout: Turkish message, request aborted, late audio dropped', async () => {
  const h = harness()
  h.session.confirm('A')
  const [{ fn, ms }] = h.timers.values()
  assert.equal(ms, PROVISIONAL_TIMEOUT_MS)
  fn()
  assert.deepEqual(h.session.getState(), { phase: 'error', error: 'timeout' })
  assert.equal(h.requests[0].init.signal.aborted, true)
  h.requests[0].answer.resolve(wav('request-1'))
  await tick()
  assert.equal(h.audios.length, 0)
  assert.equal(h.session.confirm('A'), true)
})

test('an obsolete timeout callback leaves the newer request alone', async () => {
  const h = harness()
  h.session.confirm('A')
  const [{ fn: oldTimeout }] = h.timers.values()
  h.session.confirm('B')
  oldTimeout() // fires although it was cleared
  assert.equal(h.session.getState().phase, 'preparing')
  assert.equal(h.requests[1].init.signal.aborted, false)
  assert.equal(h.timers.size, 1)
})

test('contract error codes are reported, including a null request id', async () => {
  const codes = ['service_not_ready', 'model_load_failed', 'synthesis_failed', 'synthesis_timeout', 'text_too_long', 'empty_text', 'origin_not_allowed', 'invalid_request', 'unsupported_media_type', 'superseded']
  for (const code of codes) {
    assert.ok(MESSAGES[code], code)
    for (const id of ['request-1', null]) {
      const h = harness()
      h.session.confirm('a')
      h.requests[0].answer.resolve(failure(code, id))
      await tick()
      assert.deepEqual(h.session.getState(), { phase: 'error', error: code })
      assert.equal(h.audios.length, 0)
      assert.equal(h.timers.size, 0)
    }
  }
})

test('unreachable service and unusable responses never play audio', async () => {
  const cases = [
    [(r) => r.reject(new TypeError('Failed to fetch')), 'unreachable'],
    [(r) => r.resolve(wav('someone-else')), 'bad-response'],
    [(r) => r.resolve(wav('request-1', { type: 'text/html' })), 'bad-response'],
    [(r) => r.resolve(wav('request-1', { blob: () => Promise.reject(new Error('cut')) })), 'unreachable'],
    [(r) => r.resolve(failure('synthesis_failed', 'someone-else')), 'bad-response'],
    [(r) => r.resolve({ ok: false, headers: new Headers(), json: () => Promise.reject(new Error('no body')) }), 'bad-response'],
  ]
  for (const [settle, code] of cases) {
    const h = harness()
    h.session.confirm('a')
    settle(h.requests[0].answer)
    await tick()
    assert.deepEqual(h.session.getState(), { phase: 'error', error: code })
    assert.equal(h.audios.length, 0)
  }
})

test('blocked or broken playback is reported and released', async () => {
  for (const [name, code] of [['NotAllowedError', 'playback-blocked'], ['NotSupportedError', 'playback']]) {
    const h = harness({ play: () => Promise.reject(Object.assign(new Error(), { name })) })
    await play(h)
    assert.deepEqual(h.session.getState(), { phase: 'error', error: code })
    assert.deepEqual(h.urls.revoked, ['blob:1'])
  }
  const h = harness()
  const audio = await play(h)
  audio.onerror()
  assert.deepEqual(h.session.getState(), { phase: 'error', error: 'playback' })
})

test('a pause by the browser frees the session without recording done', async () => {
  const h = harness()
  const audio = await play(h)
  audio.onplaying()
  audio.onpause()
  assert.equal(h.session.getState().phase, 'idle')
  assert.equal(h.states.some((s) => s.phase === 'done'), false)
  assert.equal(h.session.confirm('Merhaba'), true)
})

test('the pause event that precedes a natural end does not cancel it', async () => {
  const h = harness()
  const audio = await play(h)
  audio.onplaying()
  audio.ended = true
  audio.onpause()
  audio.onended()
  assert.equal(h.session.getState().phase, 'done')
})

test('health check sends no text and maps the three states', async () => {
  for (const status of ['ready', 'loading', 'failed']) {
    const h = harness()
    const result = h.engine.checkHealth()
    assert.equal(h.requests[0].url, 'http://127.0.0.1:8001/v1/health')
    assert.equal(h.requests[0].init.body, undefined)
    h.requests[0].answer.resolve({ ok: true, json: () => Promise.resolve({ status }) })
    assert.equal(await result, status)
    assert.equal(h.timers.size, 0)
  }
  const h = harness()
  const result = h.engine.checkHealth()
  h.requests[0].answer.reject(new Error('down'))
  assert.equal(await result, 'unreachable')
  for (const status of ['loading', 'failed', 'unreachable']) assert.ok(HEALTH_MESSAGES[status])
})

test('configuration: loopback only, provisional default, valid overrides', () => {
  const fallback = { baseUrl: 'http://127.0.0.1:8001', timeoutMs: 15000 }
  assert.deepEqual(piperConfig(), fallback)
  assert.deepEqual(piperConfig({ VITE_TTS_PORT: 'evil.example', VITE_TTS_TIMEOUT_MS: '-1' }), fallback)
  assert.deepEqual(piperConfig({ VITE_TTS_PORT: '8010', VITE_TTS_TIMEOUT_MS: '20000' }), { baseUrl: 'http://127.0.0.1:8010', timeoutMs: 20000 })
})

test('every error code has a message; an unknown code is never silent', () => {
  for (const code of Object.keys(MESSAGES)) assert.equal(errorMessage(code), MESSAGES[code])
  for (const code of ['something-new', undefined, null, '', 'toString', '__proto__']) assert.equal(errorMessage(code), MESSAGES.synthesis_failed)
})

test('no browser speech fallback exists in the speech path', () => {
  for (const file of ['piperSpeech.js', 'speechSession.js', 'messages.js', '../SpeakPanel.jsx']) {
    assert.doesNotMatch(readFileSync(new URL(file, import.meta.url), 'utf8'), /speechSynthesis|SpeechSynthesisUtterance/)
  }
})
