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
