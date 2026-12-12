import assert from 'node:assert/strict'
import { test } from 'node:test'
import { looksLikeModelBundle, missingSetup, parseBrowser } from './environment.js'

test('parseBrowser separates Chrome, Edge, Firefox and Safari', () => {
  const chrome = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36'
  const edge = `${chrome} Edg/158.0.1.2`
  const firefox = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:140.0) Gecko/20100101 Firefox/140.0'
  const safari = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.0 Safari/605.1.15'
  assert.deepEqual(parseBrowser(chrome), { name: 'Chrome', version: '158.0.0.0' })
  assert.deepEqual(parseBrowser(edge), { name: 'Edge', version: '158.0.1.2' })
  assert.deepEqual(parseBrowser(firefox), { name: 'Firefox', version: '140.0' })
  assert.deepEqual(parseBrowser(safari), { name: 'Safari', version: '19.0' })
  assert.deepEqual(parseBrowser(''), { name: null, version: null })
})

test('missingSetup lists the required fields that are empty or blank', () => {
  assert.deepEqual(missingSetup({}), [
    'Laptop model',
    'Chip / CPU',
    'Operating system and version',
    'Lighting',
    'Power',
  ])
  assert.deepEqual(
    missingSetup({ laptop: 'x', chip: ' ', os: 'macOS', lighting: 'Dim room', power: 'Plugged in' }),
    ['Chip / CPU'],
  )
  assert.deepEqual(
    missingSetup({ laptop: 'x', chip: 'y', os: 'z', lighting: 'a', power: 'b', ram: '' }),
    [],
  )
})

test('looksLikeModelBundle accepts a ZIP header with or without a prefix and rejects an HTML page', () => {
  const zip = [0x50, 0x4b, 0x03, 0x04, 0, 0, 0, 0]
  assert.equal(looksLikeModelBundle(new Uint8Array(zip)), true)
  // the real holistic_landmarker.task starts with four zero bytes before the ZIP header
  assert.equal(looksLikeModelBundle(new Uint8Array([0, 0, 0, 0, ...zip])), true)
  assert.equal(looksLikeModelBundle(new TextEncoder().encode('<!doctype html><html></html>')), false)
  assert.equal(looksLikeModelBundle(new Uint8Array([0x50, 0x4b])), false)
  assert.equal(looksLikeModelBundle(new Uint8Array([])), false)
})
