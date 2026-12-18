import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createSignToVoiceSession } from './signToVoiceSession.js'
import { createSpeechSession } from './speech/speechSession.js'

test('manual text and inconsistent model results cannot populate the original prediction', () => {
  const flow = createSignToVoiceSession()
  for (const input of ['Doktor', null, { classId: 52, label: 'YARDIM' }]) {
    assert.equal(flow.accept(input), false)
  }
  assert.deepEqual(flow.getState(), { recognized: null, generation: 0 })
})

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

  assert.equal(flow.accept({ classId: 52, label: 'DOKTOR' }), true)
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
