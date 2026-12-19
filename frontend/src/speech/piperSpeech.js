// SB-71: the only module that talks to the local Piper service (contract: docs/SB-68_Piper_TTS_Service_Contract.md).
// It sends one confirmed text per speak() call and plays the returned WAV. There is no browser-speech
// fallback. Text and audio are not stored or logged.
//
// Engine contract:
//   speak(text, { onStart, onEnd, onError, onCancel }) -> { cancel() }
//   cancel()
//   checkHealth(signal) -> Promise<'ready' | 'loading' | 'failed' | 'unreachable'>
// onError receives a contract error code, or 'unreachable', 'timeout', 'bad-response',
// 'playback' or 'playback-blocked'. onCancel runs when the browser itself pauses the audio.
//
// Every request owns its id, abort controller, timer, audio element and object URL. Anything that
// arrives for a request that is no longer the active one is dropped.

export const DEFAULT_PORT = 8001
// PROVISIONAL: the SB-70 proposal, not an agreed value. It must stay longer than the server
// deadline (also provisional). Change it with VITE_TTS_TIMEOUT_MS.
export const PROVISIONAL_TIMEOUT_MS = 15000

// The host is fixed to loopback so that confirmed text cannot be configured to leave the machine.
export function piperConfig(env = {}) {
  const port = Number(env.VITE_TTS_PORT)
  const timeoutMs = Number(env.VITE_TTS_TIMEOUT_MS)
  return {
    baseUrl: `http://127.0.0.1:${Number.isInteger(port) && port > 0 && port <= 65535 ? port : DEFAULT_PORT}`,
    timeoutMs: Number.isInteger(timeoutMs) && timeoutMs > 0 ? timeoutMs : PROVISIONAL_TIMEOUT_MS,
  }
}

export function createPiperSpeechEngine(options = {}) {
  const {
    baseUrl = piperConfig().baseUrl,
    timeoutMs = PROVISIONAL_TIMEOUT_MS,
    fetch = (...args) => globalThis.fetch(...args),
    createAudio = (url) => new globalThis.Audio(url),
    urls = globalThis.URL,
    timers = {
      set: (fn, ms) => globalThis.setTimeout(fn, ms),
      clear: (id) => globalThis.clearTimeout(id),
    },
    newRequestId = () => globalThis.crypto.randomUUID(),
  } = options
  let active = null

  // Ends one request: it stops being current before anything is aborted or stopped.
  function release(entry) {
    if (active === entry) active = null
    timers.clear(entry.timer)
    entry.controller.abort()
    const { audio, url } = entry
    entry.audio = entry.url = null
    if (audio) {
      audio.onplaying = audio.onended = audio.onerror = audio.onpause = null
      audio.pause()
    }
    if (url) urls.revokeObjectURL(url)
  }

  function cancel() {
    if (active) release(active)
  }

  async function run(entry, text, { onStart, onEnd, onError, onCancel }) {
    const current = () => active === entry
    const settle = (callback, value) => {
      if (!current()) return
      release(entry)
      callback?.(value)
    }
    let response
    try {
      response = await fetch(`${baseUrl}/v1/speech`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json; charset=utf-8' },
        body: JSON.stringify({ requestId: entry.id, text }),
        credentials: 'omit',
        cache: 'no-store',
        signal: entry.controller.signal,
      })
    } catch {
      return settle(onError, 'unreachable')
    }
    if (!current()) return

    if (!response.ok) {
      let body = null
      try {
        body = await response.json()
      } catch { /* A response without a JSON body is reported as a bad response. */ }
      const id = body?.error?.requestId
      // A null id is allowed by the contract; another request's id is not.
      const code = id && id !== entry.id ? null : body?.error?.code
      return settle(onError, typeof code === 'string' ? code : 'bad-response')
    }

    const type = response.headers.get('Content-Type') || ''
    if (response.headers.get('X-Request-Id') !== entry.id || !type.startsWith('audio/wav')) {
      return settle(onError, 'bad-response')
    }

    let blob
    try {
      blob = await response.blob()
    } catch {
      return settle(onError, 'unreachable')
    }
    // Rechecked here, after the last await before playback starts.
    if (!current()) return

    try {
      entry.url = urls.createObjectURL(blob)
      const audio = (entry.audio = createAudio(entry.url))
      audio.onplaying = () => {
        if (!current()) return
        timers.clear(entry.timer) // the timeout covers preparation, not listening
        onStart?.()
      }
      audio.onended = () => settle(onEnd)
      audio.onerror = () => settle(onError, 'playback')
      audio.onpause = () => {
        if (!audio.ended) settle(onCancel)
      }
      await audio.play()
    } catch (error) {
      settle(onError, error?.name === 'NotAllowedError' ? 'playback-blocked' : 'playback')
    }
  }

  function speak(text, handlers = {}) {
    cancel()
    const entry = { id: newRequestId(), controller: new AbortController(), timer: null, audio: null, url: null }
    active = entry
    entry.timer = timers.set(() => {
      if (active !== entry) return
      release(entry)
      handlers.onError?.('timeout')
    }, timeoutMs)
    run(entry, text, handlers)
    return { cancel: () => active === entry && release(entry) }
  }

  // Sends no text. Used to warn before confirmation that the service cannot speak yet.
  async function checkHealth(signal) {
    const controller = new AbortController()
    const abort = () => controller.abort()
    const timer = timers.set(abort, timeoutMs)
    signal?.addEventListener('abort', abort, { once: true })
    try {
      if (signal?.aborted) abort()
      const response = await fetch(`${baseUrl}/v1/health`, { credentials: 'omit', cache: 'no-store', signal: controller.signal })
      const status = response.ok ? (await response.json())?.status : null
      return ['ready', 'loading', 'failed'].includes(status) ? status : 'unreachable'
    } catch {
      return 'unreachable'
    } finally {
      timers.clear(timer)
      signal?.removeEventListener('abort', abort)
    }
  }

  return { speak, cancel, checkHealth }
}
