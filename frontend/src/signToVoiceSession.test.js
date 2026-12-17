import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createSignToVoiceSession } from './signToVoiceSession.js'
import { createSpeechSession } from './speech/speechSession.js'

test('transfer → pending speech → new capture cancels speech and clears old text', () => {
  const flow = createSignToVoiceSession()
  let cancelCalls = 0
  let engineCancelCalls = 0
  const callbacks = []
  const engine = {
    speak(text, callbacksByEvent) {
      callbacks.push({ text, callbacksByEvent })
      return { cancel: () => { cancelCalls++ } }
    },
    cancel() { engineCancelCalls++ },
  }
  const speech = createSpeechSession(engine)

  assert.equal(flow.accept('Doktor'), true)
  assert.equal(flow.getState().recognized, 'Doktor')
  assert.equal(speech.confirm(flow.getState().recognized), true)
  assert.equal(speech.getState().phase, 'preparing')

  flow.invalidate()
  speech.cancel()

  assert.equal(flow.getState().recognized, null)
  assert.equal(speech.getState().phase, 'idle')
  assert.equal(cancelCalls, 1)
  assert.equal(engineCancelCalls, 1)
  assert.equal(callbacks[0].text, 'Doktor')

  callbacks[0].callbacksByEvent.onEnd()
  assert.equal(speech.getState().phase, 'idle')
})
