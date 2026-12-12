// Small browser-detection helpers. Pure, so they can be tested without a browser.

/** Returns { name, version } for the common desktop browsers, or null values if unknown. */
export function parseBrowser(userAgent) {
  const patterns = [
    ['Edge', /\bEdg\/([\d.]+)/],
    ['Opera', /\bOPR\/([\d.]+)/],
    ['Firefox', /\bFirefox\/([\d.]+)/],
    ['Chrome', /\bChrome\/([\d.]+)/],
    ['Safari', /\bVersion\/([\d.]+).*\bSafari\//],
  ]
  for (const [name, pattern] of patterns) {
    const match = pattern.exec(userAgent || '')
    if (match) return { name, version: match[1] }
  }
  return { name: null, version: null }
}

/** The first missing required setup field names, in form order. */
export function missingSetup(setup) {
  const required = [
    ['laptop', 'Laptop model'],
    ['chip', 'Chip / CPU'],
    ['os', 'Operating system and version'],
    ['lighting', 'Lighting'],
    ['power', 'Power'],
  ]
  return required.filter(([key]) => !String(setup[key] ?? '').trim()).map(([, label]) => label)
}

/**
 * True if the bytes start like a MediaPipe .task bundle. A bundle is a ZIP archive, but the file
 * can begin with a few bytes before the ZIP header, so the header "PK\x03\x04" is searched for
 * in the first 16 bytes. An HTML page (what the dev server sends for a missing file) has none.
 */
export function looksLikeModelBundle(bytes) {
  const limit = Math.min(bytes.length, 16) - 3
  for (let i = 0; i < limit; i++) {
    if (bytes[i] === 0x50 && bytes[i + 1] === 0x4b && bytes[i + 2] === 0x03 && bytes[i + 3] === 0x04) return true
  }
  return false
}
